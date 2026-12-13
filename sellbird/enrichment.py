"""The enrichment cycle's ledger and its measure of "complete" (SPEC 08).

Every tool (Apify, the site read, Nimbleway, Brave Search, the email check) adds
what it finds to the same company, and each one is tried at most once. This
module holds two things that need no network: the steps ledger
(``enrichment_steps``: which tool ran on which company, what it found and what
it cost) and ``completeness``, how much of a company's file is filled in.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# What a company file is made of, in the order the cycle fills it. Each is worth
# the same: the percentage is simply how many of the eight are known.
FIELDS: list[tuple[str, str]] = [
    ("site", "Website read"),
    ("phone", "Phone or WhatsApp"),
    ("instagram", "Instagram"),
    ("person", "Person named"),
    ("role", "Job title"),
    ("email", "Verified email"),
    ("sector", "Sector"),
    ("signal", "Buying signal"),
]

# Tool names as the ledger stores them.
TOOLS = ("apify", "site", "nimbleway", "brave", "email", "whatsapp", "you")


def _named(prospects: list[dict]) -> list[dict]:
    return [p for p in prospects
            if p.get("status") != "lost" and (p.get("first_name") or p.get("last_name"))]


def completeness(company: dict, prospects: list[dict], row: dict) -> dict:
    """How filled in one company is. ``row`` carries the register's phone,
    whatsapp, instagram, hiring and whatsapp_button facts.

    ``complete`` means: the site was read, a person with a job title is known,
    and there is a way to write that works (a verified email or a WhatsApp number).
    """
    people = _named(prospects)
    has = {
        "site": bool(company.get("profile_checked_at")),
        "phone": bool(row.get("phone") or row.get("whatsapp")),
        "instagram": bool(row.get("instagram")),
        "person": bool(people),
        "role": any((p.get("title") or "").strip() not in ("", "General inbox") for p in people),
        "email": any(p.get("email_status") == "verified" and p.get("status") != "lost"
                     for p in prospects),
        "sector": bool((company.get("industry") or "").strip()),
        "signal": bool(row.get("hiring")) or row.get("whatsapp_button") == "yes",
    }
    done = [k for k, _ in FIELDS if has[k]]
    missing = [label for k, label in FIELDS if not has[k]]
    return {
        "percent": round(100 * len(done) / len(FIELDS)),
        "missing": missing,
        "complete": has["site"] and has["role"] and (has["email"] or bool(row.get("whatsapp"))),
    }


async def record_step(state, company_id: str, tool: str, result: str,
                      fields: list[str] | None = None, cost_usd: float = 0.0) -> None:
    """Write one line in the ledger. Never raises: the ledger must not stop a run."""
    try:
        await state.add_enrichment_step(
            company_id, tool, result[:200], ",".join(fields or [])[:200],
            round(float(cost_usd or 0), 4))
    except Exception as e:  # pragma: no cover - defensive
        logger.warning("Enrichment ledger write failed: %s", e)


async def steps_for(query_db, company_id: str) -> list[dict]:
    """The company's timeline, oldest first: what was found by search and when
    the site and the contacts were last looked at, then every ledger line."""
    rows = await query_db("SELECT * FROM companies WHERE id = ?", (company_id,))
    out: list[dict] = []
    if rows:
        c = rows[0]
        out.append({"tool": "apify" if "apify" in (c.get("source") or "") else "search",
                    "result": "Found by search", "fields": "", "cost_usd": 0.0,
                    "at": c.get("created_at") or ""})
        if c.get("profile_checked_at"):
            out.append({"tool": "site", "result": "Website read", "fields": "",
                        "cost_usd": 0.0, "at": c["profile_checked_at"]})
        if c.get("prospects_checked_at"):
            out.append({"tool": "site", "result": "Looked for people and emails on the site",
                        "fields": "", "cost_usd": 0.0, "at": c["prospects_checked_at"]})
    for s in await query_db(
            "SELECT tool, result, fields, cost_usd, created_at AS at FROM enrichment_steps "
            "WHERE company_id = ? ORDER BY created_at", (company_id,)):
        out.append(s)
    out.sort(key=lambda s: s.get("at") or "")
    return out


SETTING_CAP = "enrichment_daily_cap_usd"


async def daily_cap_usd(state, config) -> float:
    """The most the paid tools may cost per day: what you set in the panel,
    else ``enrichment.max_daily_spend_usd`` from the config file."""
    default = float(getattr(getattr(config, "enrichment", None), "max_daily_spend_usd", 0.0))
    raw = await state.get_setting(SETTING_CAP)
    try:
        return max(0.0, min(1000.0, float(raw))) if raw not in (None, "") else default
    except ValueError:
        return default


async def _scalar(state, sql: str, params: tuple = ()) -> float:
    async with state._connect() as db:
        cur = await db.execute(sql, params)
        row = await cur.fetchone()
    return float(row[0] or 0) if row else 0.0


async def free_status(state, config) -> dict:
    """What each paid-by-the-use tool has used this month against its free
    allowance, and what is left. Dollars are only spent above the allowance
    and only when the daily cap is above zero."""
    from sellbird.collectors import brave
    from sellbird.integrations import nimble
    cfg = getattr(config, "enrichment", None)
    cap = await daily_cap_usd(state, config)
    brave_used = int(await _scalar(
        state, "SELECT COUNT(*) FROM actions WHERE action_type = ? AND strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')",
        (brave.ACTION_TYPE,)))
    apify_used = await _scalar(
        state, "SELECT COALESCE(SUM(cost_usd), 0) FROM runs WHERE provider LIKE 'apify%' "
        "AND strftime('%Y-%m', started_at) = strftime('%Y-%m', 'now')")
    f_brave = int(getattr(cfg, "free_monthly_brave_searches", 1000))
    f_nimble = int(getattr(cfg, "free_monthly_nimble_requests", 100))
    f_apify = float(getattr(cfg, "free_monthly_apify_usd", 5.0))
    n_used = nimble.usage().get("month_calls", 0)
    return {
        "daily_cap_usd": cap,
        "brave": {"used": brave_used, "free": f_brave, "left": max(0, f_brave - brave_used), "unit": "searches"},
        "nimble": {"used": n_used, "free": f_nimble, "left": max(0, f_nimble - n_used), "unit": "requests"},
        "apify": {"used": round(apify_used, 2), "free": f_apify,
                  "left": round(max(0.0, f_apify - apify_used), 2), "unit": "USD"},
    }


async def brave_allowed(state, config) -> bool:
    """May one more Brave search run? Inside the free allowance always; above it
    only while the day's paid spend is under the daily cap (0 means never)."""
    st = (await free_status(state, config))["brave"]
    if st["left"] > 0:
        return True
    cap = await daily_cap_usd(state, config)
    price = float(getattr(getattr(config, "enrichment", None), "brave_cost_per_search_usd", 0.005))
    if cap <= 0 or price <= 0:
        return False
    from sellbird.collectors import brave
    today = await _scalar(state, "SELECT COUNT(*) FROM actions WHERE action_type = ? AND date(created_at) = date('now')",
                          (brave.ACTION_TYPE,))
    over_today = min(today, max(0, st["used"] - st["free"]) )
    return (over_today + 1) * price <= cap


async def apify_allowed(state, config, estimated_usd: float) -> str:
    """"" when an Apify run of this estimated cost fits, else the reason it doesn't."""
    st = (await free_status(state, config))
    left = st["apify"]["left"]
    if estimated_usd <= left:
        return ""
    cap = st["daily_cap_usd"]
    if cap > 0 and estimated_usd - left <= cap:
        return ""
    return (f"This search would cost about ${estimated_usd:.2f} and the free Apify allowance has "
            f"${left:.2f} left this month. Raise the daily limit in Set up to pay for the rest.")
