"""WhatsApp through Meta's own Cloud API.

You bring a permanent access token and the ID of the phone number (both from
your Meta app); messages go out from your number. Values in ``.env``:

    WHATSAPP_TOKEN=...              # permanent system-user access token
    WHATSAPP_PHONE_NUMBER_ID=...    # the ID of the number, not the number
    WHATSAPP_APP_SECRET=...         # verifies that a webhook really comes from Meta
    WHATSAPP_VERIFY_TOKEN=...       # a word you choose, for Meta's webhook handshake

Two calls send (free text, and an approved template) and one reads the number's
name (a read-only connection check). Which messages may be sent at all is not
decided here: see ``sellbird.whatsapp`` and ``sellbird.consent``.

``WhatsAppProvider`` is the small interface the channel uses, so another
provider (an intermediary, a test double) can stand in for Meta.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timezone
from typing import Protocol

GRAPH = "https://graph.facebook.com"
DEFAULT_VERSION = "v21.0"
TIMEOUT_SECONDS = 15.0


class WhatsAppError(Exception):
    """Meta refused, or could not be reached. The message is safe to show: it never holds the token."""


class WhatsAppProvider(Protocol):
    async def send_text(self, to: str, body: str) -> dict: ...
    async def send_template(self, to: str, name: str, language: str, params: list[str]) -> dict: ...
    async def check(self) -> dict: ...


class MetaCloudClient:
    def __init__(self, token: str, phone_number_id: str, *, version: str = DEFAULT_VERSION, http=None):
        self._token = token
        self.phone_number_id = phone_number_id
        self.version = version
        self._http = http

    @classmethod
    def from_env(cls, env=os.environ, http=None) -> "MetaCloudClient | None":
        if connection_problem(env):
            return None
        return cls(env["WHATSAPP_TOKEN"].strip(), env["WHATSAPP_PHONE_NUMBER_ID"].strip(),
                   version=env.get("WHATSAPP_API_VERSION", "").strip() or DEFAULT_VERSION, http=http)

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        import httpx
        url = f"{GRAPH}/{self.version}/{path}"
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            if self._http is not None:
                response = await self._http.request(method, url, headers=headers, **kwargs)
            else:
                async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                    response = await client.request(method, url, headers=headers, **kwargs)
        except Exception as e:
            raise WhatsAppError(f"WhatsApp could not be reached ({type(e).__name__})")
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code >= 400:
            err = data.get("error") if isinstance(data, dict) else None
            detail = str((err or {}).get("message") or "").strip() if isinstance(err, dict) else ""
            raise WhatsAppError(f"WhatsApp answered {response.status_code}" + (f": {detail[:200]}" if detail else ""))
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _wamid(data: dict) -> str:
        messages = data.get("messages") or []
        return str((messages[0] or {}).get("id") or "") if messages else ""

    async def send_text(self, to: str, body: str) -> dict:
        data = await self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "text",
            "text": {"body": body, "preview_url": False}})
        return {"id": self._wamid(data)}

    async def send_template(self, to: str, name: str, language: str, params: list[str]) -> dict:
        template: dict = {"name": name, "language": {"code": language}}
        if params:
            template["components"] = [{"type": "body",
                                       "parameters": [{"type": "text", "text": str(p)} for p in params]}]
        data = await self._request("POST", f"{self.phone_number_id}/messages", json={
            "messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template", "template": template})
        return {"id": self._wamid(data)}

    async def check(self) -> dict:
        """Read-only: the number's display name and quality. Sends nothing."""
        data = await self._request("GET", self.phone_number_id,
                                   params={"fields": "display_phone_number,verified_name,quality_rating"})
        return {"number": str(data.get("display_phone_number") or ""),
                "name": str(data.get("verified_name") or ""),
                "quality": str(data.get("quality_rating") or "")}


def connection_problem(env=os.environ) -> str:
    """Why WhatsApp can't be used yet, or '' when it is connected."""
    missing = [k for k in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID") if not env.get(k, "").strip()]
    if missing:
        return "not set: " + ", ".join(missing)
    if not env.get("WHATSAPP_PHONE_NUMBER_ID", "").strip().isdigit():
        return "WHATSAPP_PHONE_NUMBER_ID is the numeric ID of the number, not the phone number"
    return ""


def webhook_problem(env=os.environ) -> str:
    missing = [k for k in ("WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN") if not env.get(k, "").strip()]
    return ("not set: " + ", ".join(missing)) if missing else ""


def verify_signature(app_secret: str, raw_body: bytes, header: str) -> bool:
    """Is ``header`` (X-Hub-Signature-256: "sha256=<hex>") Meta's signature of the exact body?"""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256="):].strip())


def parse_webhook(payload: dict) -> dict:
    """Pull what we use out of a webhook body: {"messages": [...], "statuses": [...]}.

    A message is {"id", "from" (E.164 with +), "text", "at" (UTC ISO)}; only text
    messages are kept, anything else is recorded with a short placeholder. A
    status is {"id", "status", "error"} for something we sent."""
    messages, statuses = [], []
    for entry in (payload.get("entry") or []) if isinstance(payload, dict) else []:
        for change in (entry.get("changes") or []):
            value = change.get("value") or {}
            for m in value.get("messages") or []:
                kind = str(m.get("type") or "")
                text = str((m.get("text") or {}).get("body") or "") if kind == "text" else f"[{kind or 'message'}]"
                try:
                    at = datetime.fromtimestamp(int(m.get("timestamp")), tz=timezone.utc).replace(tzinfo=None)
                except (TypeError, ValueError):
                    at = datetime.now(timezone.utc).replace(tzinfo=None)
                number = str(m.get("from") or "")
                messages.append({"id": str(m.get("id") or ""), "from": "+" + number.lstrip("+"),
                                 "text": text, "at": at.isoformat()})
            for st in value.get("statuses") or []:
                errors = st.get("errors") or []
                statuses.append({"id": str(st.get("id") or ""), "status": str(st.get("status") or ""),
                                 "error": str((errors[0] or {}).get("title") or "") if errors else ""})
    return {"messages": messages, "statuses": statuses}
