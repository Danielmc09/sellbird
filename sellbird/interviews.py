"""Validation interviews: avatars, referrals, contacts kept by hand, and the goals.

Sellbird sends email and WhatsApp itself, but most interview contacts happen elsewhere
(a personal WhatsApp, a call, LinkedIn, in person, a referral). This keeps them in one
place: who, through which channel, what came of it. It sends nothing. A contact that
ends in "accepted" is a booked meeting, and one that ends in "declined" stops the
follow-ups, through the same paths the rest of Sellbird uses.
"""

from __future__ import annotations

import aiosqlite

from sellbird.config import AvatarConfig, InterviewsConfig

CHANNELS = ("whatsapp_personal", "call", "linkedin", "in_person", "email_manual", "referral", "other")
OUTCOMES = ("no_reply", "replied", "accepted", "declined")
DEFAULT_AVATARS = ("A1", "A2", "A3", "A4")
# A person is "reached" once one of these exists: a contact you logged or an email Sellbird sent.
_REACHED_SQL = (
    "SELECT DISTINCT prospect_id FROM contact_log "
    "UNION SELECT DISTINCT prospect_id FROM outbox WHERE status = 'sent'")
_MOVED = ("talking", "meeting_booked", "proposal", "won")
_BOOKED = ("meeting_booked", "proposal", "won")


def clean_avatar(value) -> str:
    return str(value or "").strip().upper()[:8]


def avatars_of(config) -> list[AvatarConfig]:
    """The configured avatars, or A1 to A4 with no description when none are set."""
    cfg = getattr(config, "interviews", None) or InterviewsConfig()
    return list(cfg.avatars) or [AvatarConfig(id=a) for a in DEFAULT_AVATARS]


def _split(total: int, n: int) -> list[int]:
    """``total`` shared as evenly as whole numbers allow (30 over 4: 8, 8, 7, 7)."""
    base, extra = divmod(max(0, int(total)), max(1, n))
    return [base + (1 if i < extra else 0) for i in range(n)]


def goals(config) -> list[dict]:
    cfg = getattr(config, "interviews", None) or InterviewsConfig()
    avatars = avatars_of(config)
    interviews, contacts = _split(cfg.interviews_target, len(avatars)), _split(cfg.contacts_target, len(avatars))
    return [{"id": a.id, "name": a.name, "description": a.description,
             "interviews_goal": a.interviews if a.interviews is not None else interviews[i],
             "contacts_goal": a.contacts if a.contacts is not None else contacts[i]}
            for i, a in enumerate(avatars)]


async def progress(state, config) -> dict:
    """Per avatar: people with that label, how many were reached, answered and booked."""
    async with state._connect() as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(f"SELECT id, avatar, stage FROM prospects WHERE avatar != ''") as cur:
            people = [dict(r) for r in await cur.fetchall()]
        async with db.execute(_REACHED_SQL) as cur:
            reached = {r[0] for r in await cur.fetchall()}
        async with db.execute("SELECT DISTINCT prospect_id, outcome FROM contact_log") as cur:
            outcomes: dict[str, set] = {}
            for pid, outcome in await cur.fetchall():
                outcomes.setdefault(pid, set()).add(outcome)
        async with db.execute("SELECT COUNT(*) FROM prospects WHERE avatar = ''") as cur:
            unlabelled = (await cur.fetchone())[0]
    rows = []
    for g in goals(config):
        mine = [p for p in people if p["avatar"] == g["id"]]
        got = lambda p: outcomes.get(p["id"], set())
        rows.append({**g, "people": len(mine),
                     "contacted": sum(p["id"] in reached for p in mine),
                     "replied": sum(p["stage"] in _MOVED or bool(got(p) & {"replied", "accepted"}) for p in mine),
                     "booked": sum(p["stage"] in _BOOKED or "accepted" in got(p) for p in mine),
                     "declined": sum(p["stage"] == "lost" or "declined" in got(p) for p in mine)})
    cfg = getattr(config, "interviews", None) or InterviewsConfig()
    return {"avatars": rows, "unlabelled": unlabelled, "interviews_target": cfg.interviews_target,
            "contacts_target": cfg.contacts_target,
            "show": bool(cfg.enabled or people),
            "totals": {k: sum(r[k] for r in rows) for k in ("contacted", "replied", "booked")}}


async def set_tags(state, prospect_id: str, avatar: str | None = None, referred_by: str | None = None) -> bool:
    """Set the avatar and/or who referred them. None leaves a field as it is."""
    sets, params = [], []
    if avatar is not None:
        sets.append("avatar = ?")
        params.append(clean_avatar(avatar))
    if referred_by is not None:
        sets.append("referred_by = ?")
        params.append(" ".join(str(referred_by).split())[:120])
    if not sets:
        return False
    async with state._connect() as db:
        cur = await db.execute(f"UPDATE prospects SET {', '.join(sets)} WHERE id = ?", (*params, prospect_id))
        await db.commit()
        return cur.rowcount > 0


async def record_contact(state, prospect_id: str, channel: str, outcome: str, note: str = "",
                         by: str = "you") -> dict:
    """Log one contact. Returns ``success`` and a plain ``message``; never raises for a bad value."""
    from sellbird.state import _new_id
    if channel not in CHANNELS:
        return {"success": False, "status": 400, "message": "channel must be one of: " + ", ".join(CHANNELS)}
    if outcome not in OUTCOMES:
        return {"success": False, "status": 400, "message": "outcome must be one of: " + ", ".join(OUTCOMES)}
    async with state._connect() as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT status FROM prospects WHERE id = ?", (prospect_id,)) as cur:
            row = await cur.fetchone()
    if row is None:
        return {"success": False, "status": 404, "message": "No such person."}
    if row["status"] == "opted_out" and outcome in ("replied", "accepted"):
        return {"success": False, "status": 409,
                "message": "They opted out, so no reply or meeting is recorded for them."}
    note = " ".join(str(note or "").split())[:500]
    async with state._connect() as db:
        await db.execute("INSERT INTO contact_log (id, prospect_id, channel, outcome, note, recorded_by) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (_new_id(), prospect_id, channel, outcome, note, by))
        await db.commit()
    if outcome == "accepted":
        await state.record_booking(prospect_id, note=note or "Interview accepted", by=by)
    elif outcome == "replied":
        await state.cancel_pending_outbox_for_prospect(prospect_id)
        await state.set_stage(prospect_id, "talking", by=by, reason="replied (" + channel + ")")
    elif outcome == "declined":
        await state.cancel_pending_outbox_for_prospect(prospect_id)
        await state.set_stage(prospect_id, "lost", by=by, reason="declined (" + channel + ")", manual=True)
    await state.log_action("contact_logged", "user", {"prospect_id": prospect_id, "channel": channel, "outcome": outcome})
    return {"success": True, "message": "Noted."}


_FREE_MAIL = frozenset("""gmail.com googlemail.com hotmail.com outlook.com live.com msn.com yahoo.com yahoo.es
icloud.com me.com aol.com proton.me protonmail.com gmx.com yandex.com""".split())


async def _link_company(state, prospect_id: str, name: str, email: str) -> None:
    """Tie a person added by hand to their company so it shows in Empresas: the one that
    owns their email domain, or one with the same name, or a new one. A free mailbox
    (gmail, hotmail...) says nothing about the company, so it is never used as its domain."""
    from sellbird.collectors.people import fold_accents
    from sellbird.models.company import Company
    domain = email.rpartition("@")[2] if "@" in email else ""
    domain = "" if domain in _FREE_MAIL else domain
    company = await state.get_company_by_domain(domain) if domain else None
    if company is None:
        key = " ".join(fold_accents(name).lower().split())
        async with state._connect() as db:
            async with db.execute("SELECT id, name FROM companies WHERE name != ''") as cur:
                rows = await cur.fetchall()
        match = next((r[0] for r in rows if " ".join(fold_accents(r[1]).lower().split()) == key), None)
        company_id = match or await state.add_company(
            Company(name=name, domain=domain, website=f"https://{domain}" if domain else "", source="manual"))
    else:
        company_id = company.id
    async with state._connect() as db:
        await db.execute("UPDATE prospects SET company_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                         (company_id, prospect_id))
        await db.commit()


async def add_contact(state, config, *, name: str = "", company: str = "", phone: str = "", email: str = "",
                      linkedin: str = "", avatar: str = "", referred_by: str = "", note: str = "") -> dict:
    """A person who is not on a list yet: a referral, someone met in person, a group member.
    Needs a name and any way to reach them. Sends nothing and drafts nothing."""
    from sellbird.contacts import default_region
    from sellbird.models.prospect import Prospect
    from sellbird.phones import normalize_phone
    name, company = " ".join(str(name or "").split())[:120], " ".join(str(company or "").split())[:200]
    email, linkedin = str(email or "").strip().lower(), str(linkedin or "").strip()
    number = ""
    if str(phone or "").strip():
        parsed = normalize_phone(str(phone), default_region())
        number = parsed.e164 if parsed and parsed.e164 else ""
        if not number:
            return {"success": False, "status": 400, "message": "No se entendió ese número de teléfono."}
    if not name:
        return {"success": False, "status": 400, "message": "Falta el nombre de la persona."}
    if not (email or number or linkedin):
        return {"success": False, "status": 400, "message": "Falta un correo, un teléfono o una dirección de LinkedIn."}
    existing = await state.get_prospect_by_email(email) if email else None
    pid = existing.id if existing else (await state.prospect_id_for_phone(number) if number else "")
    created = not pid
    if created:
        first, _, last = name.partition(" ")
        source = "referral" if referred_by.strip() else "other"
        pid = await state.add_prospect(Prospect(
            first_name=first, last_name=last.strip(), email=email, email_status="guess", phone=number,
            linkedin_url=linkedin, company=company, source=source, personalization_notes=note[:500]),
            lead_source=source)
    if created and company:
        await _link_company(state, pid, company, email)
    await set_tags(state, pid, avatar=avatar or None, referred_by=referred_by or None)
    await state.log_action("contact_added", "user", {"prospect_id": pid, "new_person": created})
    return {"success": True, "prospect_id": pid, "new_person": created,
            "message": "Agregada." if created else "Ya estaba aquí; se actualizaron las etiquetas."}
