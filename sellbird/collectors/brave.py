"""Brave Search as a way to find who runs a business.

When a company's own website names nobody, Sellbird can ask Brave Search one
question about it ("<name> <city> legal representative OR manager OR owner")
and read the snippets that come back. It keeps a person only when a snippet
names this business and says that person's role in it (legal representative,
manager, owner, founder). Everything is a *suggestion*: the person is stored
with the page it came from, and the email still goes through the same
pattern-and-verify steps as any other contact.

Costs and limits live here, not in the caller:

* the key is BRAVE_API_KEY in ``.env`` (never in a config file or the repo);
* ``brave.max_daily_searches`` caps the calls per day (default 50), counted
  from the ``actions`` table so a restart does not reset it;
* one search per company, and a company is not searched again for 30 days.

Only business information that is already public is used: a name and a role
tied to a named company, and the page it was published on. No personal
profiles are read, and nothing is searched for a person.
"""

from __future__ import annotations

import html as html_lib
import logging
import re

import httpx

from sellbird.collectors import people as people_mod
from sellbird.hispanic import split_registry_name

logger = logging.getLogger(__name__)

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"   # fixed host: never built from data
ACTION_TYPE = "brave_search"
RETRY_AFTER_DAYS = 30
MAX_RESULTS = 10

# "Representante legal: JUAN PEREZ", "Gerente general Juan Pérez", "propietaria Ana Gómez".
_ROLES = (r"representante\s+legal(?:\s+suplente)?|gerente\s+general|gerente|propietari[oa]|due[ñn][oa]|fundador(?:a)?|"
          r"director(?:a)?\s+general|director(?:a)?|presidente|legal\s+representative|managing\s+director|"
          r"general\s+manager|owner|founder|ceo")
_NAME = r"[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ'’-]+(?:\s+[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñ'’-]+){1,3}"
_ROLE_THEN_NAME = re.compile(rf"(?i:\b({_ROLES}))\s*(?:es|:|-|–|—|,|de\s+la\s+empresa|is)?\s*[:\-–—]?\s*({_NAME})")
_NAME_THEN_ROLE = re.compile(rf"({_NAME})\s*[,(–—-]\s*(?i:({_ROLES}))\b")
_FOUNDED_BY = re.compile(rf"(?i:fundad[oa]|dirigid[oa]|a\s+cargo|propiedad|founded|owned(?:\s+and\s+operated)?)\s+(?i:por|by)\s+({_NAME})")

_TITLES = {
    "representante legal": "Representante legal", "legal representative": "Representante legal",
    "gerente general": "Gerente general", "general manager": "Gerente general", "gerente": "Gerente",
    "propietario": "Propietario", "propietaria": "Propietaria", "dueño": "Propietario", "dueno": "Propietario",
    "dueña": "Propietaria", "duena": "Propietaria", "owner": "Propietario",
    "fundador": "Fundador", "fundadora": "Fundadora", "founder": "Fundador",
    "director general": "Director general", "directora general": "Directora general", "director": "Director",
    "directora": "Directora", "presidente": "Presidente", "managing director": "Director general", "ceo": "CEO",
}
_OWNERISH = {"Propietario", "Propietaria", "Fundador", "Fundadora", "Representante legal", "Gerente general",
             "Director general", "Directora general", "Presidente", "CEO"}


def configured(env) -> bool:
    return bool((getattr(env, "brave_api_key", "") or "").strip()) if env is not None else False


def query_for(name: str, city: str = "") -> str:
    """One question about one business. Quotes keep the name together."""
    where = f" {city}" if city else ""
    return f'"{name}"{where} representante legal OR gerente OR propietario OR fundador'


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def _tidy_name(raw: str) -> str:
    words = raw.split()
    if all(w.isupper() for w in words if len(w) > 1):      # RUES-style "JUAN PEREZ GOMEZ"
        words = [w.capitalize() for w in words]
    return " ".join(words)


def _split(name: str, business_name: str = "") -> tuple[str, str] | None:
    """First name and surnames. "CARLOS GOMEZ PEREZ" keeps both surnames (the
    address uses the first); a text that is only business words ("Inmobiliaria
    Andina SAS") or the business's own name is not a person."""
    name = _tidy_name(name)
    folded = [w for w in re.findall(r"[a-z]+", people_mod.fold_accents(name).lower())]
    if not folded or any(w in people_mod._GENERIC_BUSINESS_WORDS for w in folded):
        return None
    if business_name and len(folded) >= 2 and " ".join(folded) in " ".join(
            re.findall(r"[a-z]+", people_mod.fold_accents(business_name).lower())):
        return None
    split = people_mod.split_person_name(name)
    if split:
        return split
    words = name.split()
    if 3 <= len(words) <= 4 and all(re.fullmatch(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", w) for w in words):
        return split_registry_name(name)
    return None


def people_from_results(results: list[dict], domain: str, business_name: str = "") -> list[dict]:
    """Owners and managers a result names for THIS business. Each result must
    mention the business; the same person found twice is kept once."""
    found, seen = [], set()
    for res in results:
        text = _clean(f"{res.get('title', '')}. {res.get('description', '')}")
        if not text or not people_mod.names_business(text, domain, business_name):
            continue
        hits: list[tuple[str, str]] = []
        for m in _ROLE_THEN_NAME.finditer(text):
            hits.append((m.group(2), m.group(1)))
        for m in _NAME_THEN_ROLE.finditer(text):
            hits.append((m.group(1), m.group(2)))
        for m in _FOUNDED_BY.finditer(text):
            hits.append((m.group(1), "fundador"))
        for raw, role in hits:
            split = _split(raw, business_name)
            if not split:
                continue
            title = _TITLES.get(re.sub(r"\s+", " ", role.lower()), role.capitalize())
            key = (split[0].lower(), split[1].lower())
            if key in seen:
                continue
            seen.add(key)
            owner = title in _OWNERISH
            found.append({
                "first_name": split[0], "last_name": split[1], "title": title,
                "full_name": _tidy_name(raw), "owner": owner,
                "rank": people_mod.owner_rank(title, owner), "source": ACTION_TYPE,
                "evidence": text[:200], "evidence_url": res.get("url", ""),
            })
    found.sort(key=lambda p: -(p["rank"] or 0))
    return found


async def search(api_key: str, query: str, country: str = "", language: str = "es") -> list[dict]:
    """One Brave web search. Returns title/url/description dicts; [] on any failure."""
    params = {"q": query, "count": MAX_RESULTS, "safesearch": "moderate"}
    if country:
        params["country"] = country.upper()[:2]
    if language:
        params["search_lang"] = language
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            r = await client.get(BRAVE_URL, params=params,
                                 headers={"X-Subscription-Token": api_key, "Accept": "application/json"})
    except httpx.HTTPError as e:
        logger.warning("Brave search failed: %s", type(e).__name__)
        return []
    if r.status_code != 200:
        logger.warning("Brave search answered HTTP %s", r.status_code)
        return []
    try:
        rows = (r.json().get("web") or {}).get("results") or []
    except ValueError:
        return []
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "description": x.get("description", "")}
            for x in rows if isinstance(x, dict)]


async def searches_today(state) -> int:
    """Brave searches made today (UTC), from the actions table."""
    async with state._connect() as db:
        cur = await db.execute(
            "SELECT COUNT(*) FROM actions WHERE action_type = ? AND date(created_at) = date('now')", (ACTION_TYPE,))
        row = await cur.fetchone()
    return int(row[0] if row else 0)


async def recently_searched(state, company_id: str) -> bool:
    async with state._connect() as db:
        cur = await db.execute(
            "SELECT 1 FROM actions WHERE action_type = ? AND details_json LIKE ? "
            "AND created_at > datetime('now', ?) LIMIT 1",
            (ACTION_TYPE, f'%"company_id": "{company_id}"%', f"-{RETRY_AFTER_DAYS} days"))
        return await cur.fetchone() is not None


async def find_owner(state, env, config, company_id: str, domain: str, name: str, city: str = "") -> list[dict]:
    """The people Brave finds for one company, within the daily cap. [] when
    off, over the cap, searched recently, or nothing credible turns up."""
    brave = getattr(config, "brave", None)
    if not configured(env) or brave is None or not brave.enabled or not name:
        return []
    if await searches_today(state) >= brave.max_daily_searches:
        logger.info("Brave: daily limit of %s searches reached", brave.max_daily_searches)
        return []
    if await recently_searched(state, company_id):
        return []
    from sellbird.enrichment import brave_allowed
    if not await brave_allowed(state, config):
        logger.info("Brave: this month's free searches are used up")
        return []
    icp = getattr(config, "icp", None)
    country = getattr(icp, "country_code", "") or ""
    results = await search(env.brave_api_key.strip(), query_for(name, city), country)
    await state.log_action(ACTION_TYPE, "scout", {"company_id": company_id, "results": len(results)})
    people = people_from_results(results, domain, name)
    from sellbird.enrichment import record_step
    await record_step(state, company_id, "brave",
                      f"{len(people)} person(s) found" if people else "Nobody credible found",
                      ["person", "role"] if people else [])
    return people
