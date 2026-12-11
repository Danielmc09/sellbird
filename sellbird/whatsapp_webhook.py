"""The one public door: Meta's WhatsApp webhook.

Its own tiny app, apart from the dashboard (which is private and needs a
token). It answers two things and nothing else:

    GET  /webhooks/whatsapp   Meta's handshake: echoes the challenge when the
                              verify token matches ``WHATSAPP_VERIFY_TOKEN``.
    POST /webhooks/whatsapp   Messages and delivery statuses. Refused unless
                              ``X-Hub-Signature-256`` is Meta's HMAC (app secret)
                              of the exact body. Capped in size.

Run it with ``sellbird whatsapp webhook`` and put your own HTTPS front (a
tunnel or reverse proxy) in front of it; Sellbird does not open ports to the
internet by itself. Nothing is sent from here: it only records what arrived.
"""

from __future__ import annotations

import hmac
import json
import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from sellbird import intake_webhook
from sellbird.integrations.whatsapp import parse_webhook, verify_signature

logger = logging.getLogger("sellbird.whatsapp_webhook")
MAX_BODY = 1_000_000

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(intake_webhook.router)


@app.get("/webhooks/whatsapp")
async def handshake(request: Request):
    q = request.query_params
    expected = os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()
    given = q.get("hub.verify_token", "")
    if q.get("hub.mode") == "subscribe" and expected and hmac.compare_digest(expected, given):
        return PlainTextResponse(q.get("hub.challenge", ""))
    return PlainTextResponse("forbidden", status_code=403)


@app.post("/webhooks/whatsapp")
async def receive(request: Request):
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return JSONResponse({"error": "too large"}, status_code=413)
    secret = os.environ.get("WHATSAPP_APP_SECRET", "").strip()
    if not verify_signature(secret, raw, request.headers.get("x-hub-signature-256", "")):
        return JSONResponse({"error": "bad signature"}, status_code=403)
    try:
        payload = json.loads(raw)
    except ValueError:
        return JSONResponse({"error": "bad json"}, status_code=400)
    from sellbird import whatsapp
    from sellbird.config import load_config
    from sellbird.state import StateManager
    state = StateManager()
    await state.init_db()
    try:
        report = await whatsapp.handle_inbound(state, load_config(), parse_webhook(payload))
    except Exception as e:     # Meta retries on an error; our own bug must not become a loop of 500s
        logger.warning("WhatsApp webhook: could not record a delivery: %s", type(e).__name__)
        return JSONResponse({"ok": False}, status_code=200)
    return {"ok": True, **report}
