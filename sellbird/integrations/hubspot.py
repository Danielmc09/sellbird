"""HubSpot's CRM API, the small part Sellbird needs.

One client, one rule about speed: at most ``per_second`` requests a second (the
free plan allows 8), and a 429 waits and tries again instead of failing. A
contact is always looked up by email first, so syncing the same person twice
updates one contact and never makes a second one.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import time

import httpx

BASE = "https://api.hubapi.com"
CONTACTS = "/crm/v3/objects/contacts"
MAX_RETRIES = 4
WEBHOOK_TOLERANCE_SECONDS = 300


class HubSpotError(Exception):
    """A HubSpot call failed. The message never contains the token."""


def connection_problem(env) -> str:
    if not (env.get("HUBSPOT_TOKEN") or "").strip():
        return "HUBSPOT_TOKEN is not set (a private app token with contacts read and write)."
    return ""


class HubSpotClient:
    def __init__(self, token: str, *, per_second: float = 8.0, client: httpx.AsyncClient | None = None,
                 sleep=asyncio.sleep, clock=time.monotonic):
        self._token = token
        self._gap = 1.0 / max(0.5, min(per_second, 8.0))   # never faster than the free plan allows
        self._client = client
        self._sleep = sleep
        self._clock = clock
        self._lock = asyncio.Lock()
        self._next_at = 0.0
        self.requests = 0

    @classmethod
    def from_env(cls, per_second: float = 8.0) -> "HubSpotClient":
        return cls(os.environ.get("HUBSPOT_TOKEN", "").strip(), per_second=per_second)

    async def _wait_turn(self) -> None:
        async with self._lock:
            now = self._clock()
            wait = self._next_at - now
            if wait > 0:
                await self._sleep(wait)
                now = self._clock()
            self._next_at = max(now, self._next_at) + self._gap

    async def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        for attempt in range(MAX_RETRIES + 1):
            await self._wait_turn()
            self.requests += 1
            try:
                if self._client is not None:
                    r = await self._client.request(method, BASE + path, json=body, headers=headers)
                else:
                    async with httpx.AsyncClient(timeout=15) as c:
                        r = await c.request(method, BASE + path, json=body, headers=headers)
            except httpx.HTTPError as e:
                raise HubSpotError(f"HubSpot could not be reached ({type(e).__name__})") from None
            if r.status_code == 429 and attempt < MAX_RETRIES:
                try:
                    wait = float(r.headers.get("retry-after", "") or 0)
                except ValueError:
                    wait = 0.0
                await self._sleep(max(wait, self._gap * (2 ** attempt)))
                continue
            if r.status_code in (401, 403):
                raise HubSpotError("HubSpot refused the token (check HUBSPOT_TOKEN and its scopes).")
            if r.status_code == 429:
                raise HubSpotError("HubSpot is rate limiting; it will be tried again next cycle.")
            if r.status_code >= 400:
                raise HubSpotError(f"HubSpot answered {r.status_code}.")
            try:
                return r.json() if r.content else {}
            except ValueError:
                return {}
        raise HubSpotError("HubSpot did not answer.")

    async def find_contact(self, email: str, props: list[str]) -> dict | None:
        res = await self._request("POST", CONTACTS + "/search", {
            "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email.lower()}]}],
            "properties": props, "limit": 1})
        found = res.get("results") or []
        return found[0] if found else None

    async def upsert_contact(self, email: str, properties: dict, read: list[str] | None = None) -> tuple[str, str]:
        """Update the contact with this email, or create it. Returns (id, "updated"|"created")."""
        existing = await self.find_contact(email, read or [])
        if existing:
            await self._request("PATCH", f"{CONTACTS}/{existing['id']}", {"properties": properties})
            return str(existing["id"]), "updated"
        made = await self._request("POST", CONTACTS, {"properties": {"email": email.lower(), **properties}})
        return str(made.get("id", "")), "created"

    async def get_property(self, contact_id: str, prop: str) -> str:
        res = await self._request("GET", f"{CONTACTS}/{contact_id}?properties={prop}")
        return str((res.get("properties") or {}).get(prop) or "")

    async def check(self) -> dict:
        await self._request("GET", CONTACTS + "?limit=1")
        return {"ok": True}


def verify_webhook_v3(secret: str, method: str, url: str, body: bytes, timestamp: str, signature: str,
                      now: float | None = None) -> bool:
    """HubSpot's v3 signature: base64 HMAC-SHA256 of method + URL + body + timestamp."""
    if not secret or not signature or not timestamp:
        return False
    try:
        age = abs((now if now is not None else time.time()) - int(timestamp) / 1000.0)
    except ValueError:
        return False
    if age > WEBHOOK_TOLERANCE_SECONDS:
        return False
    source = method.upper().encode() + url.encode() + body + timestamp.encode()
    expected = base64.b64encode(hmac.new(secret.encode(), source, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, signature)
