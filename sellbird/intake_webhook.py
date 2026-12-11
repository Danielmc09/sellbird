"""Two more doors on the same small webhook app (see ``whatsapp_webhook``).

    POST /webhooks/hubspot      HubSpot's property-change events. Refused unless
                                ``X-HubSpot-Signature-v3`` checks out against
                                ``HUBSPOT_APP_SECRET``. Moving a contact to a stop
                                value by hand stops that person's emails.
    POST /webhooks/email-reply  A reply from any mail tool that can post JSON
                                (``{"email": ..., "text": ...}``), signed with the
                                ``Sellbird-Signature`` header and ``INTAKE_WEBHOOK_SECRET``.

Both verify the signature before reading anything, answer 401 with nothing
written when it is wrong, cap the body, never echo a stack trace, and answer 200
without acting on a payload they do not recognise.
"""

from __future__ import annotations

import json
import logging
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from sellbird import events
from sellbird.integrations.hubspot import verify_webhook_v3

logger = logging.getLogger("sellbird.intake_webhook")
MAX_BODY = 1_000_000
router = APIRouter()


def _deps():
    from sellbird.config import load_config
    from sellbird.state import StateManager
    return StateManager(), load_config()


@router.post("/webhooks/hubspot")
async def hubspot(request: Request):
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return JSONResponse({"error": "too large"}, status_code=413)
    url = os.environ.get("HUBSPOT_WEBHOOK_URL", "").strip() or str(request.url)
    if not verify_webhook_v3(os.environ.get("HUBSPOT_APP_SECRET", "").strip(), request.method, url, raw,
                             request.headers.get("x-hubspot-request-timestamp", ""),
                             request.headers.get("x-hubspot-signature-v3", "")):
        return JSONResponse({"error": "bad signature"}, status_code=401)
    try:
        batch = json.loads(raw)
    except ValueError:
        return JSONResponse({"error": "bad json"}, status_code=400)
    if not isinstance(batch, list):
        return {"ok": True, "handled": 0}
    from sellbird import hubspot_sync
    state, config = _deps()
    await state.init_db()
    handled = 0
    try:
        for ev in batch:
            if not isinstance(ev, dict) or "propertyChange" not in str(ev.get("subscriptionType", "")):
                logger.info("HubSpot webhook: ignored an event of type %s", str(ev.get("subscriptionType", "?"))[:40]
                            if isinstance(ev, dict) else "?")
                continue
            done = await hubspot_sync.on_property_change(
                state, config, str(ev.get("objectId", "")), str(ev.get("propertyName", "")),
                str(ev.get("propertyValue", "")))
            handled += done in ("paused", "resumed")
    except Exception as e:      # HubSpot retries on a 5xx; our own bug must not become a retry storm
        logger.warning("HubSpot webhook: could not process a delivery: %s", type(e).__name__)
        return JSONResponse({"ok": False}, status_code=200)
    return {"ok": True, "handled": handled}


@router.post("/webhooks/email-reply")
async def email_reply(request: Request):
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return JSONResponse({"error": "too large"}, status_code=413)
    secret = os.environ.get("INTAKE_WEBHOOK_SECRET", "").strip()
    if not secret or not events.verify_signature(secret, raw, request.headers.get(events.SIGNATURE_HEADER.lower(), "")):
        return JSONResponse({"error": "bad signature"}, status_code=401)
    try:
        payload = json.loads(raw)
    except ValueError:
        return JSONResponse({"error": "bad json"}, status_code=400)
    email = str((payload or {}).get("email", "")).strip() if isinstance(payload, dict) else ""
    text = str((payload or {}).get("text", "")) if isinstance(payload, dict) else ""
    if not email or not text:
        return {"ok": True, "intent": None}
    from sellbird import intake
    state, _config = _deps()
    await state.init_db()
    try:
        person = await state.get_prospect_by_email(email)
        done = await intake.apply(state, person.id, "email", text[:4000]) if person else None
    except Exception as e:
        logger.warning("Reply intake: could not process a reply: %s", type(e).__name__)
        return JSONResponse({"ok": False}, status_code=200)
    return {"ok": True, "intent": done["intent"] if done else None}
