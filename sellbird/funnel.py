"""Metrics of the CRM (SPEC 11): the funnel, the rates between steps, the cost per
answer and the contacts by channel, for the whole project or one avatar.

Everything is counted from what Sellbird already stores, so a number always
matches the People list. A step with nothing behind it reads as no data, not 0 %.
"""

from __future__ import annotations

STEPS = [("people", "People found"), ("reached", "Contacted"), ("replied", "Answered"),
         ("meeting", "Meeting"), ("won", "Deals won")]
_REPLIED = ("talking", "meeting_booked", "proposal", "won")
_MEETING = ("meeting_booked", "proposal", "won")


def _rate(part: int, whole: int):
    return round(100 * part / whole, 1) if whole else None


async def funnel(query_db, avatar: str = "") -> dict:
    where, args = ("WHERE avatar = ?", (avatar,)) if avatar else ("", ())
    people = await query_db(
        f"SELECT id, COALESCE(stage, 'new') AS stage FROM prospects {where}", args)
    ids = {p["id"] for p in people}
    reached_email = {r["prospect_id"] for r in await query_db(
        "SELECT DISTINCT prospect_id FROM outbox WHERE status = 'sent'")} & ids
    logged = await query_db("SELECT prospect_id, channel FROM contact_log")
    by_channel = {"email": len(reached_email)}
    reached = set(reached_email)
    for r in logged:
        if r["prospect_id"] in ids:
            reached.add(r["prospect_id"])
    for ch in sorted({r["channel"] for r in logged}):
        by_channel[ch] = len({r["prospect_id"] for r in logged if r["channel"] == ch and r["prospect_id"] in ids})
    counts = {
        "people": len(people), "reached": len(reached),
        "replied": sum(1 for p in people if p["stage"] in _REPLIED),
        "meeting": sum(1 for p in people if p["stage"] in _MEETING),
        "won": sum(1 for p in people if p["stage"] == "won"),
    }
    steps, prev = [], None
    for key, label in STEPS:
        steps.append({"key": key, "label": label, "count": counts[key],
                      "rate": None if prev is None else _rate(counts[key], prev)})
        prev = counts[key]
    spent = 0.0
    for sql in ("SELECT COALESCE(SUM(cost_usd), 0) AS v FROM enrichment_steps",
                "SELECT COALESCE(SUM(cost_usd), 0) AS v FROM runs"):
        rows = await query_db(sql)
        spent += float(rows[0]["v"]) if rows else 0.0
    cost = None
    if not avatar:  # spend is not tagged by avatar, so it is only shown for the whole project
        cost = {"spent_usd": round(spent, 2),
                "per_answer_usd": round(spent / counts["replied"], 2) if counts["replied"] else None,
                "per_meeting_usd": round(spent / counts["meeting"], 2) if counts["meeting"] else None}
    avatars = [r["avatar"] for r in await query_db(
        "SELECT DISTINCT avatar FROM prospects WHERE avatar != '' ORDER BY avatar")]
    return {"avatar": avatar, "steps": steps, "by_channel": by_channel, "cost": cost, "avatars": avatars}
