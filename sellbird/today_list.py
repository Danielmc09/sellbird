"""«Hoy te toca»: who to contact today, and by which channel (SPEC 11, cadence by channel).

Read-only and rule-based. It looks at what already happened with each person
(emails sent, replies, contacts you logged) and says what is next:

1. They answered and you have not replied → answer (email).
2. An email went out ``whatsapp_after_days`` ago with no answer and there is a
   mobile number → WhatsApp (you write it yourself, from their page).
3. ``call_after_days`` have passed with no answer → call, at most ``calls_per_day``.
4. Nobody has contacted them yet, there is no verified email, but there is a
   number → first contact by WhatsApp.

A contact you log ("done") or a snooze takes the person off the list. Nothing
is sent from here.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sellbird.contacts import phones_for

OUT = ("lost", "opted_out", "bounced", "not_interested")
DONE_STAGES = ("won", "lost", "meeting_booked", "proposal")
SNOOZE_KEY = "todo_snooze"


def _day(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _last_from_prospect(thread_json: str) -> bool:
    try:
        thread = json.loads(thread_json or "[]")
    except ValueError:
        return False
    return bool(thread) and isinstance(thread[-1], dict) and thread[-1].get("sender") == "prospect"


async def todo(query_db, config, snoozed: dict | None = None, now: datetime | None = None) -> list[dict]:
    """The ordered list for today, already cut to ``cadence.max_items``."""
    cad = config.cadence
    now = now or datetime.now(timezone.utc)
    snoozed = snoozed or {}
    people = await query_db(
        "SELECT id, company_id, first_name, last_name, title, company, phone, status, "
        "COALESCE(stage, 'new') AS stage, email_status, score FROM prospects "
        "WHERE status NOT IN ('lost','opted_out','bounced','not_interested') "
        "AND COALESCE(stage, 'new') NOT IN ('won','lost','meeting_booked','proposal')")
    if not people:
        return []
    sent = {r["prospect_id"]: r["last"] for r in await query_db(
        "SELECT prospect_id, MAX(sent_at) AS last FROM outbox WHERE status = 'sent' GROUP BY prospect_id")}
    logged: dict[str, list[dict]] = {}
    for r in await query_db("SELECT prospect_id, channel, outcome, created_at FROM contact_log"):
        logged.setdefault(r["prospect_id"], []).append(r)
    convs = {r["prospect_id"]: r for r in await query_db(
        "SELECT prospect_id, intent, thread_json FROM conversations WHERE status = 'open'")}
    companies = {c["id"]: c for c in await query_db("SELECT id, phone, location FROM companies")}
    obs: dict[str, list[dict]] = {}
    for o in await query_db("SELECT company_id, signal_code, value_text FROM observations "
                            "WHERE signal_code = 'WHATSAPP_NUMBER'"):
        obs.setdefault(o["company_id"], []).append(o)

    items, calls = [], 0
    for p in sorted(people, key=lambda x: -(x.get("score") or 0)):
        pid = p["id"]
        until = _day(snoozed.get(pid))
        if until and until > now:
            continue
        person = " ".join(x for x in (p.get("first_name"), p.get("last_name")) if x)
        company = (p.get("company") or "").strip()
        # With no person's name, the company is the useful label; never repeat it underneath.
        name = person or company or "Sin nombre"
        base = {"prospect_id": pid, "name": name, "title": p.get("title") or "",
                "company": company if person else ""}
        co = companies.get(p.get("company_id") or "", {})
        phone, _t, whatsapp = phones_for(co, obs.get(p.get("company_id") or "", []))
        number = p.get("phone") or whatsapp or phone
        mobile = whatsapp or (p.get("phone") or "")
        my_log = logged.get(pid, [])
        last_sent = _day(sent.get(pid))
        conv = convs.get(pid)
        if conv and _last_from_prospect(conv["thread_json"]):
            items.append({**base, "rank": 1, "channel": "email", "action": "Responder",
                          "why": "Respondió y aún no le contestas" + (f" ({conv['intent']})" if conv.get("intent") else "")})
            continue
        if any(r["outcome"] in ("replied", "accepted", "declined") for r in my_log):
            continue
        after_email = [r for r in my_log if not last_sent or (_day(r["created_at"]) or now) >= last_sent]
        days = (now - last_sent).days if last_sent else None
        did_wa = any(r["channel"] == "whatsapp_personal" for r in after_email)
        did_call = any(r["channel"] == "call" for r in after_email)
        if last_sent and days is not None:
            if days >= cad.call_after_days and number and not did_call and calls < cad.calls_per_day:
                calls += 1
                items.append({**base, "rank": 3, "channel": "call", "action": "Llamar", "phone": number,
                              "why": f"Sin respuesta al correo hace {days} días"})
            elif days >= cad.whatsapp_after_days and mobile and not did_wa:
                items.append({**base, "rank": 2, "channel": "whatsapp", "action": "Escribir por WhatsApp",
                              "phone": mobile, "why": f"Sin respuesta al correo hace {days} días"})
        elif not my_log and number and p.get("email_status") != "verified":
            items.append({**base, "rank": 4, "channel": "whatsapp" if mobile else "call",
                          "action": "Primer contacto" , "phone": mobile or number,
                          "why": "Aún no lo has contactado y no hay correo verificado"})
    items.sort(key=lambda i: i["rank"])
    return items[:cad.max_items]
