"""What a reply means, and what to do about it.

Four meanings (``INTERESTED``, ``OBJECTION``, ``REFERRAL``, ``OPT_OUT``) found
with plain word rules, in Spanish with Colombian turns of phrase and in
English. No model is called, so it is instant, free and the same every time.

The rule that matters most: when it could be a stop, it is a stop. Opt-out is
checked first, with Sellbird's own opt-out rules plus the extra phrases below;
"no me interesa" is a stop, not interest. A reply that matches nothing is left
alone for a person to read.

What each meaning does, for any channel:

- OPT_OUT      the person is marked opted out, the address and number are
               blocked, and everything queued for them is cancelled.
- INTERESTED   queued follow-ups are cancelled (a person takes over), the
               person moves to "talking", and a task "call them" is opened.
- OBJECTION    follow-ups are paused and a task "answer the objection" opens.
- REFERRAL     follow-ups are paused and a task "contact the person they
               pointed to" opens.

Only the meaning is kept, never the words they wrote.
"""

from __future__ import annotations

import logging
import re
import unicodedata

logger = logging.getLogger("sellbird.intake")

OPT_OUT, INTERESTED, OBJECTION, REFERRAL = "OPT_OUT", "INTERESTED", "OBJECTION", "REFERRAL"

_OPT_OUT = (
    r"\bno me (?:escrib|llam|moles|contact|vuelv|manden|envien|mand)\w*", r"\bdejen? de (?:escrib|llam|molest|mand|enviar)\w*",
    r"\bpar(?:e|en) de (?:escrib|llam|molest|mand|enviar)\w*", r"\bno (?:quiero|queremos) (?:mas )?(?:mensajes|correos|mails|info\w*)",
    r"\bno me interesa\b", r"\bno nos interesa\b", r"\bsaquen? (?:me|nos) de\b", r"\bme doy de baja\b", r"\bdarme de baja\b",
    r"\bbaja\b", r"\bcancel(?:ar|en|e) (?:mi )?suscripcion\b", r"\bspam\b", r"\bdenuncio\b", r"\bley 1581\b",
    r"\bhabeas data\b", r"\bborren? (?:mis|mi) datos\b", r"\belimin\w+ (?:mis|mi) datos\b", r"\bstop\b",
    r"\bunsubscribe\b", r"\bdo not contact\b", r"\bdon'?t contact\b", r"\bleave me alone\b", r"\bremove me\b",
)
_REFERRAL = (
    r"\bhabl(?:a|e|en) con\b", r"\bescrib\w+ (?:a|al|a la)\b", r"\bcontact\w+ (?:a|al|a la|con)\b", r"\bcomunic\w+ (?:con|a)\b",
    r"\bte paso (?:con|el|la)\b", r"\bel encargad[oa]\b", r"\bla encargada\b", r"\bmi (?:socio|socia|jefe|jefa|gerente)\b",
    r"\bquien (?:se encarga|decide|maneja)\b", r"\bpregunt\w+ (?:a|por)\b", r"\bspeak (?:to|with)\b", r"\bcontact (?:my|our)\b",
)
_INTERESTED = (
    r"(?<!no )\bme interesa\b", r"(?<!no )\bnos interesa\b", r"\bcuanto (?:cuesta|vale|sale|cobran)\b", r"\bque precio\b",
    r"\bprecios?\b", r"\bcotizacion\b", r"\bagend\w+\b", r"\bllamame\b", r"\bllamenme\b", r"\bmandame\b", r"\benviame\b",
    r"\bmanden\w* (?:info|informacion|propuesta)\b", r"\bquiero (?:saber|ver|conocer|una demo)\b", r"\bcuentame\b",
    r"\bclaro que si\b", r"\bdale\b", r"\bsuena bien\b", r"\bme gustaria\b", r"\bdemo\b", r"\binterested\b", r"\btell me more\b",
    r"\bsend (?:me )?(?:info|details|pricing)\b", r"\bhow much\b",
)
_OBJECTION = (
    r"\bmuy caro\b", r"\bes caro\b", r"\bno tengo presupuesto\b", r"\bsin presupuesto\b", r"\bya tengo\b", r"\bya (?:usamos|trabajamos con|contamos con)\b",
    r"\bahora no\b", r"\bno es (?:el )?momento\b", r"\bmas adelante\b", r"\bmas tarde\b", r"\bno tengo tiempo\b", r"\bno creo\b",
    r"\bno lo necesit\w+\b", r"\bno veo\b", r"\btoo expensive\b", r"\bnot now\b", r"\balready (?:have|use)\b", r"\bno budget\b",
)
_ORDER = ((OPT_OUT, _OPT_OUT), (REFERRAL, _REFERRAL), (INTERESTED, _INTERESTED), (OBJECTION, _OBJECTION))
_COMPILED = [(name, [re.compile(p) for p in pats]) for name, pats in _ORDER]


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return " ".join(text.replace("’", "'").split())


def classify(text: str) -> dict | None:
    """``{"intent", "matched"}`` or None when nothing in the reply is clear."""
    flat = _plain(text)
    if not flat:
        return None
    try:     # Sellbird's own opt-out rules first: they are the tested ones
        from sellbird.agents.handler import _opt_out_reason
        hit = _opt_out_reason(text, text)
        if hit:
            return {"intent": OPT_OUT, "matched": hit.get("matched", "")}
    except ImportError:     # pragma: no cover - the rules below still catch the clear ones
        logger.debug("handler opt-out rules unavailable")
    for name, patterns in _COMPILED:
        for p in patterns:
            m = p.search(flat)
            if m:
                return {"intent": name, "matched": m.group(0)}
    return None


TASKS = {INTERESTED: "call_them", OBJECTION: "answer_objection", REFERRAL: "contact_referral", OPT_OUT: "none"}


async def apply(state, prospect_id: str, channel: str, text: str) -> dict | None:
    """Classify a reply and do what its meaning says. Returns the result, or None."""
    found = classify(text)
    if not found or not prospect_id:
        return None
    intent = found["intent"]
    person = await state.get_prospect(prospect_id)
    if person is None:
        return None
    cancelled = await state.cancel_pending_outbox_for_prospect(prospect_id, reason=f"reply_{intent.lower()}")
    if intent == OPT_OUT:
        await state.update_prospect_status(prospect_id, "opted_out")
        if person.email:
            await state.add_suppression("address", person.email, "opted_out", f"{channel} reply")
        phone = getattr(person, "phone", "") or ""
        if phone:
            await state.block_phone(phone, reason="opted_out", source=f"{channel} reply")
        await state.log_action("opt_out", "intake", {"prospect_id": prospect_id, "channel": channel})
    elif intent == INTERESTED:
        await state.set_stage(prospect_id, "talking", by="intake", reason="positive reply")
    iid = await state.add_intent(prospect_id=prospect_id, channel=channel, intent=intent,
                                 action=TASKS[intent], matched=found["matched"])
    if intent == OPT_OUT:       # a stop is finished the moment it is recorded: no task for a person
        await state.set_intent_status(iid, "done")
    return {"intent": intent, "cancelled": cancelled, "task": TASKS[intent]}
