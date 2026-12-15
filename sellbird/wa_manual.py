"""First contact by WhatsApp, sent by a person.

Meta and Habeas Data don't let Sellbird send a cold WhatsApp on its own, so for a
first contact it only prepares the message and the ``wa.me`` link: a person reads it,
sends it from their own phone, and tells Sellbird they did. Nothing here sends.
"""

from __future__ import annotations

import json
import re
from urllib.parse import quote

from sellbird.config import SellbirdConfig
from sellbird.examples import real

MAX_DRAFT = 700

_GREETING = {"usted": ("le escribo", "Si prefiere que no le escriba más, dígamelo y no vuelvo a hacerlo.", "¿Le cuento en un minuto?"),
             "tu": ("te escribo", "Si prefieres que no te escriba más, dímelo y no vuelvo a hacerlo.", "¿Te cuento en un minuto?"),
             "vos": ("te escribo", "Si preferís que no te escriba más, decímelo y no vuelvo a hacerlo.", "¿Te cuento en un minuto?")}


def digits(number: str) -> str:
    """Only the digits of an international number: what a wa.me link wants."""
    return re.sub(r"\D", "", number or "")


# Sources of people who did not come from a Google Maps search.
HAND_ADDED = {"other", "referral", "import", "form", "manual", "mention"}


def draft(config: SellbirdConfig, first_name: str = "", maps: bool = True) -> str:
    """A short first message: who writes, why, one question, and how to stop it."""
    persona, product = config.persona, config.product
    name = (first_name or "").strip()
    who = persona.name.strip() or persona.company.strip()
    company = persona.company.strip()
    # The template's sample sentence is not a product description: leave it out.
    pitch = real(product.description) or real(product.name)
    if len(pitch) > 160:
        pitch = pitch[:157].rsplit(" ", 1)[0] + "…"
    if pitch and pitch[-1] not in ".!?…":
        pitch += "."
    if str(config.writer.language or "").lower().startswith("es"):
        verb, stop, ask = _GREETING.get((config.writer.formality or "usted").lower(), _GREETING["usted"])
        text = f"Hola{' ' + name if name else ''}, {verb} de parte de {who}{' (' + company + ')' if company and company != who else ''}. "
        found = "Encontré su negocio en Google Maps. " if maps else ""
        text += f"{found}{pitch} " if pitch else found
        text += f"{ask} {stop}"
    else:
        text = f"Hi{' ' + name if name else ''}, this is {who}{' from ' + company if company and company != who else ''}. "
        found = "I found your business on Google Maps. " if maps else ""
        text += f"{found}{pitch} " if pitch else found
        text += "Can I tell you more in a minute? If you'd rather not hear from me, just say so and I won't write again."
    return " ".join(text.split())[:MAX_DRAFT]


def link(number: str, text: str) -> str:
    d = digits(number)
    return f"https://wa.me/{d}?text={quote(text or '', safe='')}" if d else ""


def mask(number: str) -> str:
    """The last four digits only, for the activity log."""
    d = digits(number)
    return "…" + d[-4:] if d else ""


async def prepare(state, config: SellbirdConfig, prospect_id: str) -> dict | None:
    """The WhatsApp number, the draft, the link and whether it is blocked; None for no such person."""
    from sellbird.contacts import phones_for
    record = await state.person_record(prospect_id)
    if record is None:
        return None
    person = record["person"]
    company, observations = {}, []
    if person.get("company_id"):
        found = await state.get_company(person["company_id"])
        if found is not None:
            company = found.model_dump()
            observations = await state.get_observations(company_id=person["company_id"], latest_only=True)
    # A person's own number first; the company's listing or site otherwise.
    own = dict(company, phone=person.get("phone") or company.get("phone") or "")
    _, _, number = phones_for(own, observations)
    if not number:
        _, _, number = phones_for(company, observations) if company else ("", "", "")
    blocked = ""
    if record.get("phone_blocked"):
        blocked = "Pidió no ser contactada por teléfono o WhatsApp." if record["phone_blocked"] == "opted_out" else "Está en tu lista de no contactar."
    elif person.get("status") == "opted_out" or record.get("suppressed"):
        blocked = "Pidió que no le escribieran más."
    # Only people the search found were found on Google Maps; someone added by hand, imported or referred was not.
    maps = (person.get("source") or "") not in HAND_ADDED
    text = draft(config, person.get("first_name") or "", maps)
    product_missing = not real(config.product.description)
    sent = [json.loads(a["details_json"] or "{}") | {"at": a["created_at"]}
            for a in await _manual_rows(state, prospect_id)]
    return {"success": True, "number": number, "draft": text, "link": link(number, text) if number and not blocked else "",
            "blocked": blocked, "sent": sent, "product_missing": product_missing}


async def _manual_rows(state, prospect_id: str) -> list[dict]:
    needle = '%' + json.dumps({"prospect_id": prospect_id})[1:-1] + '%'
    async with state._connect() as db:
        import aiosqlite
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT details_json, created_at FROM actions WHERE action_type = 'whatsapp_manual' "
                "AND details_json LIKE ? ORDER BY created_at DESC LIMIT 20", (needle,)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def record_sent(state, prospect_id: str, number: str) -> None:
    await state.log_action("whatsapp_manual", "user", {"prospect_id": prospect_id, "to": mask(number)})
