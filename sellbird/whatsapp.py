"""WhatsApp: drafted, approved by a person, checked, then sent through Meta.

    draft (you or your agent)  ->  pending_review
    you approve it             ->  approved
    the gate says yes          ->  sent through your own Meta Cloud API number
    the gate says no           ->  held, with the reason; or it waits for quiet hours

The gate runs at the moment of sending (``sellbird.consent`` plus the 24-hour
rule below), so a STOP that arrives in between still wins. Free text can go
only inside the 24 hours after they wrote to you; outside it, only a template
your team got approved in Meta (``whatsapp.templates``). An agent can draft and
read; only a person approves. Inbound messages arrive by webhook
(``sellbird.whatsapp_webhook``): a stop word opts the number out at once, and a
first message counts as their yes to an answer (``whatsapp.reply_to_inbound``).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from sellbird import consent
from sellbird.integrations.whatsapp import MetaCloudClient, WhatsAppError, connection_problem

logger = logging.getLogger("sellbird.whatsapp")

CHANNEL = "whatsapp"
WINDOW = timedelta(hours=24)
MAX_LENGTH = 1000
# Words that mean "stop" on WhatsApp, on top of consent.STOP_WORDS.
_STOP_ES = ("baja", "parar", "para", "detener", "cancelar", "salir", "desuscribir", "desuscribirme")
_STOP_PHRASE = re.compile(r"\b(?:darme\s+de\s+baja|no\s+me\s+escriban?|no\s+quiero\s+(?:mas|más)\s+mensajes)\b",
                          re.IGNORECASE)


def whatsapp_on(config) -> bool:
    return bool(getattr(getattr(config, "whatsapp", None), "enabled", False))


def is_stop(text: str) -> bool:
    words = re.findall(r"[a-záéíóúñ]+", str(text or "").lower())
    return consent.is_stop(text) or (bool(words) and words[0] in _STOP_ES) or bool(_STOP_PHRASE.search(str(text or "")))


def default_calling_code(config) -> str:
    """The calling code numbers are written in when they carry none: the market's."""
    import phonenumbers
    country = str(getattr(getattr(config, "icp", None), "country_code", "") or "").upper()
    code = phonenumbers.country_code_for_region(country) if country else 0
    return str(code or 1)


def status(config, env=None) -> dict:
    import os
    from sellbird.integrations.whatsapp import webhook_problem
    env = os.environ if env is None else env
    problem = connection_problem(env)
    start, end = consent.quiet_window(config)
    return {
        "enabled": whatsapp_on(config), "connected": not problem, "problem": problem,
        "webhook_problem": webhook_problem(env),
        "number_id_set": bool(env.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()),
        "templates": [t.model_dump() for t in getattr(config.whatsapp, "templates", [])],
        "quiet_hours": {"start": f"{start:%H:%M}", "end": f"{end:%H:%M}"},
    }


async def window_open(state, phone: str, now: datetime | None = None) -> bool:
    """Did this number write to us in the last 24 hours?"""
    last = await state.last_wa_inbound(phone)
    if not last:
        return False
    try:
        at = datetime.fromisoformat(last)
    except ValueError:
        return False
    moment = (now or datetime.now(timezone.utc)).replace(tzinfo=None)
    return moment - at <= WINDOW


def _template(config, name: str):
    return next((t for t in config.whatsapp.templates if t.name == name), None)


async def draft(state, config, *, prospect_id: str = "", phone: str = "", body: str = "",
                template: str = "", params: list[str] | None = None, by: str = "you") -> dict:
    """Queue one message for approval. Refused when it could never be sent."""
    person = await state.get_prospect(prospect_id) if prospect_id else None
    if prospect_id and person is None:
        return {"success": False, "message": "No such person."}
    number = consent.normalise_phone(phone or (person.phone if person else ""), default_calling_code(config))
    if not number:
        return {"success": False, "message": "There is no valid phone number for them."}
    decision = await consent.check(state, config, channel=CHANNEL, phone=number, prospect_id=prospect_id)
    if not decision.allowed and decision.code != consent.QUIET_HOURS:
        return {"success": False, "code": decision.code, "message": "Not drafted: " + decision.reason + "."}
    if template:
        tpl = _template(config, template)
        if tpl is None:
            return {"success": False, "message": f"{template!r} is not one of your approved templates "
                                                 "(whatsapp.templates)."}
        values = [str(p) for p in (params or [])]
        if len(values) != tpl.params:
            return {"success": False, "message": f"That template takes {tpl.params} value(s); got {len(values)}."}
        wa_id = await state.add_wa(prospect_id=prospect_id, phone=number, direction="out", kind="template",
                                   body=tpl.preview or tpl.name, template_name=tpl.name, template_lang=tpl.language,
                                   template_params=json.dumps(values), status="pending_review", drafted_by=by)
    else:
        text = " ".join(str(body or "").split())
        if not text:
            return {"success": False, "message": "The message is empty."}
        if len(text) > MAX_LENGTH:
            return {"success": False, "message": f"The message is {len(text)} characters; keep it under {MAX_LENGTH}."}
        if not await window_open(state, number):
            return {"success": False, "code": "window_closed",
                    "message": "They haven't written in the last 24 hours, so only an approved template can go. "
                               "Draft one with a template name."}
        wa_id = await state.add_wa(prospect_id=prospect_id, phone=number, direction="out", kind="text",
                                   body=text, status="pending_review", drafted_by=by)
    await state.log_action("whatsapp_drafted", "user" if by == "you" else "agent",
                           {"prospect_id": prospect_id, "id": wa_id, "by": by})
    return {"success": True, "id": wa_id, "status": "pending_review",
            "message": "Drafted. It waits for approval in Inbound, Texts."}


async def send_approved(state, config, *, client=None, now: datetime | None = None, limit: int = 25) -> dict:
    """Send every approved message the gate allows right now."""
    report = {"sent": 0, "blocked": 0, "waiting": 0, "failed": 0}
    if not whatsapp_on(config):
        return report
    due = await state.get_wa_list(status="approved", limit=limit)
    if not due:
        return report
    client = client or MetaCloudClient.from_env()
    if client is None:
        report["waiting"] = len(due)
        return report
    for item in due:
        decision = await consent.check(state, config, channel=CHANNEL, phone=item["phone"],
                                       prospect_id=item["prospect_id"] or "", now=now)
        if decision.allowed and item["kind"] == "text" and not await window_open(state, item["phone"], now):
            decision = consent.Decision(False, "window_closed",
                                        "the 24-hour window closed, so only a template can go")
        if not decision.allowed:
            if decision.retry:
                report["waiting"] += 1
                await state.update_wa(item["id"], error=decision.reason)
            else:
                report["blocked"] += 1
                await state.update_wa(item["id"], status="blocked", error=decision.reason)
                await state.log_action("whatsapp_blocked", "main", {"id": item["id"], "code": decision.code})
            continue
        if not await state.claim_wa(item["id"]):   # a crash after Meta accepted must not send it twice
            continue
        try:
            if item["kind"] == "template":
                result = await client.send_template(item["phone"], item["template_name"], item["template_lang"],
                                                    json.loads(item["template_params"] or "[]"))
            else:
                result = await client.send_text(item["phone"], item["body"])
        except WhatsAppError as e:
            report["failed"] += 1
            await state.update_wa(item["id"], status="failed", error=str(e)[:300])
            continue
        report["sent"] += 1
        await state.update_wa(item["id"], status="sent", provider_id=result.get("id", ""), error="",
                              sent_at=datetime.now(timezone.utc).replace(tzinfo=None).isoformat())
        await state.log_action("whatsapp_sent", "sender", {"id": item["id"], "prospect_id": item["prospect_id"]})
    return report


async def handle_inbound(state, config, parsed: dict) -> dict:
    """Record what a webhook delivered. A stop word opts the number out and cancels
    what was queued for it; a first message can count as their yes to an answer."""
    report = {"received": 0, "opted_out": 0, "statuses": 0}
    country = default_calling_code(config)
    for m in parsed.get("messages", []):
        number = consent.normalise_phone(m["from"], country)
        if not number or not m["id"] or await state.wa_exists(m["id"]):
            continue
        person_id = await state.prospect_id_for_phone(number)
        await state.add_wa(prospect_id=person_id, phone=number, direction="in", status="received",
                           body=m["text"][:1600], provider_id=m["id"], created_at=m["at"])
        report["received"] += 1
        stopped = is_stop(m["text"])
        if not stopped:      # what else the reply means (interest, objection, referral, or a softer stop)
            from sellbird import intake
            done = await intake.apply(state, person_id, "whatsapp", m["text"])
            stopped = bool(done and done["intent"] == intake.OPT_OUT)
        if stopped:
            await state.block_phone(number, reason="opted_out", source="WhatsApp stop")
            for channel in consent.CHANNELS:
                await state.add_consent(phone=number, channel=channel, status="revoked", prospect_id=person_id,
                                        source="inbound_text", evidence=m["text"][:200], recorded_by="sellbird")
            cancelled = await state.cancel_wa_for(number, "they asked to stop")
            await state.log_action("whatsapp_opt_out", "handler", {"prospect_id": person_id, "cancelled": cancelled})
            report["opted_out"] += 1
        elif getattr(config.whatsapp, "reply_to_inbound", True) \
                and await state.current_consent(number, CHANNEL) is None:
            await state.add_consent(phone=number, channel=CHANNEL, status="granted", prospect_id=person_id,
                                    source="inbound_text", evidence="They wrote first: " + m["text"][:160],
                                    recorded_by="sellbird")
    for st in parsed.get("statuses", []):
        if st["status"] == "failed" and st["id"]:
            row = next((w for w in await state.get_wa_list(limit=500) if w["provider_id"] == st["id"]), None)
            if row:
                await state.update_wa(row["id"], status="failed", error=st["error"] or "WhatsApp could not deliver it")
                report["statuses"] += 1
    return report


async def tick(state, config) -> dict:
    """One cycle: send what is approved and allowed. Inbound arrives by webhook."""
    if not whatsapp_on(config):
        return {}
    return await send_approved(state, config)
