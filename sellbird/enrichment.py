"""The enrichment cycle's ledger and its measure of "complete" (SPEC 08).

Every tool (Apify, the site read, Nimbleway, Brave Search, the email check) adds
what it finds to the same company, and each one is tried at most once. This
module holds two things that need no network: the steps ledger
(``enrichment_steps``: which tool ran on which company, what it found and what
it cost) and ``completeness``, how much of a company's file is filled in.
"""

from __future__ import annotations

import asyncio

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
        # Trying is not reading: a site counts once a profile observation exists
        # (the register says so with ``site_read``); callers that don't say fall back to "tried".
        "site": bool(company.get("site_read", bool(company.get("profile_checked_at")))),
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
            read = await query_db(
                "SELECT 1 FROM observations WHERE collector = 'profile' AND company_id = ? LIMIT 1",
                (company_id,))
            out.append({"tool": "site",
                        "result": "Website read" if read else "Website could not be read",
                        "fields": "", "cost_usd": 0.0, "at": c["profile_checked_at"]})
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


# ── The Enrich button: one press, an answer you can read ──

MANUAL_BATCHES = 4   # Scout looks at 10 companies per pass: up to 40 per press


def manual_notes(env, config, unprofiled: int, to_search: int, engine_running: bool,
                 quiet_now: bool) -> list[dict]:
    """What the person should know before the button runs: what is missing and
    where to set it. Each note is {"level": "bloqueo"|"aviso"|"info", "text": ...}.
    Pure, so it can be tested without a network."""
    from sellbird.collectors import brave
    notes: list[dict] = []
    if not unprofiled and not to_search:
        notes.append({"level": "info", "text": "No hay nada pendiente que se pueda hacer solo con las herramientas "
                      "gratis: las empresas sin sitio web o ya revisadas hace poco no se vuelven a buscar hoy."})
    if to_search and not brave.configured(env):
        notes.append({"level": "aviso", "text": "Falta BRAVE_API_KEY: sin ella no se buscan dueños fuera del sitio de la "
                      "empresa. Agrégala en Configuración → Claves (o en crm.env) y reinicia."})
    if to_search and not any(getattr(env, k, "") for k in
                             ("reoon_api_key", "zerobounce_api_key", "hunter_api_key")):
        notes.append({"level": "aviso", "text": "Falta una clave para verificar correos (REOON_API_KEY, ZEROBOUNCE_API_KEY "
                      "o HUNTER_API_KEY): los correos encontrados quedan como «sin verificar» y no se envían."})
    if quiet_now:
        notes.append({"level": "info", "text": "Es horario tranquilo: el motor automático duerme, pero este botón "
                      "trabaja igual ahora mismo."})
    return notes


async def _sites_read(state, run_id: str) -> int:
    async with state._connect() as db:
        async with db.execute(
                "SELECT COUNT(DISTINCT company_id) FROM observations "
                "WHERE collector = 'profile' AND run_id = ?", (run_id,)) as cur:
            row = await cur.fetchone()
    return int(row[0]) if row else 0


async def run_manual(state, config, env, report: dict, batches: int = MANUAL_BATCHES) -> None:
    """Everything free the button can do now, without waiting for the engine's
    cycle: read the sites, then look for the person at each company that has no
    contact yet. ``report`` is updated as it goes so the panel can show progress."""
    from sellbird.agents.scout import Scout
    from sellbird.brain import Brain
    from sellbird.collectors import brave
    from sellbird.pipeline import run_profile_stage

    import time
    report.update({"stage": "sites", "sites_read": 0, "companies_searched": 0, "people_found": 0,
                   "started_at": time.time(), "current": [], "batch": 0, "batches": 0})
    try:
        to_read = await state.count_companies_needing_profile()
        report["sites_queued"] = min(to_read, 200)
        if to_read:
            # Reading is one blocking call: watch the backlog shrink to show progress.
            task = asyncio.create_task(run_profile_stage(state, limit=200, config=config))
            while not task.done():
                await asyncio.sleep(2)
                left = await state.count_companies_needing_profile()
                report["sites_done"] = max(0, min(report["sites_queued"], to_read - left))
            done, _obs, run_id = await task
            # Tried is not read: count the companies that really gave an observation.
            report["sites_tried"] = done
            report["sites_done"] = done
            report["sites_read"] = await _sites_read(state, run_id) if run_id else 0
        report["stage"] = "people"
        report["people_queued"] = report.get("queued_companies") or 0
        report["batches"] = batches
        scout = Scout(Brain(state, config.brain), state, config, env)
        scout._queries_this_cycle = 0
        scout._seen_prospect_keys, scout._seen_domains = set(), set()
        scout._site_reads, scout._site_evidence, scout._own_domains = {}, {}, {}
        scout._challenged = set()
        for i in range(batches):
            pending = await state.companies_needing_prospects(
                limit=10, include_no_domain=brave.configured(env))
            if not pending:
                break
            report["batch"] = i + 1
            report["current"] = [str(c.get("name") or c.get("domain") or "?")[:60] for c in pending][:10]
            report["companies_searched"] += len(pending)
            report["people_found"] += await scout._prospect_via_known_companies()
        report["current"] = []
        report["stage"] = "done"
        report["finished_at"] = time.time()
    except Exception as e:  # the panel must show a reason, never silence
        logger.exception("manual enrichment failed")
        report["stage"] = "failed"
        report["error"] = f"{type(e).__name__}: {e}"[:300]
        report["finished_at"] = time.time()
