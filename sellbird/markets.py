"""Markets: one file per country, chosen instead of hard-coded.

``markets/<code>.yaml`` says where to look (cities), how to search for a kind
of business there (local terms), the country the phones belong to, the
language, time zone and hours, and which rule governs cold contact. Applying
one merges the search part into ``sellbird.local.yaml`` (``icp.industries``,
``icp.keyword_variants``, ``icp.geography``, ``icp.country_code`` and
``writer.language``). It never touches ``channels`` or ``compliance``: choosing
a country can't change who may be emailed or switch on autopilot.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

from sellbird.config import ConfigError, SellbirdConfig, _find_config_file
from sellbird.workspaces import _merge, save_merged

MARKETS_ENV = "SELLBIRD_MARKETS"
_CODE = re.compile(r"^[a-z]{2}$")
# Rules the code knows how to name; the legal text itself is written by a person.
RULES = {"habeas_data", "lfpdppp", "ley_29733", "ley_19628", "ley_25326",
         "can_spam", "casl", "gdpr_lssi"}


class Vertical(BaseModel):
    industry: str
    variants: list[str] = []
    titles: list[str] = []   # who decides at this kind of business; becomes icp.titles


class SendWindow(BaseModel):
    """When cold email may go out in this country; written to channels.email.send_window."""
    start: str = "09:00"
    end: str = "18:00"
    saturday_end: str = ""
    holidays: str = ""


class Market(BaseModel):
    code: str
    name: str
    language: str = "en"
    formality: str = ""
    country_code: str
    timezone: str
    business_hours: str = "09:00-18:00"
    rule: str
    notes: str = ""
    send_window: SendWindow | None = None
    cities: list[str] = Field(min_length=1)
    # What this country calls its divisions ("Departamento", "Estado", "Provincia"),
    # and each one's cities. Optional: a market without them still works by city.
    region_label: str = "Región"
    regions: dict[str, list[str]] = {}
    verticals: dict[str, Vertical]


def markets_dir() -> Path:
    from sellbird.config import PROJECT_ROOT
    override = os.environ.get(MARKETS_ENV, "").strip()
    return Path(override) if override else Path(PROJECT_ROOT) / "markets"


def _load(path: Path) -> Market:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        market = Market(**data)
    except (yaml.YAMLError, ValidationError, TypeError) as e:
        raise ConfigError(f"Invalid market file {path.name}: {e}")
    if not _CODE.match(market.code) or market.code != path.stem:
        raise ConfigError(f"{path.name}: the code must be two letters and match the file name.")
    if market.rule not in RULES:
        raise ConfigError(f"{path.name}: unknown rule {market.rule!r} (known: {', '.join(sorted(RULES))}).")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(market.timezone)
    except Exception:
        raise ConfigError(f"{path.name}: unknown time zone {market.timezone!r}.")
    return market


def list_markets() -> list[Market]:
    root = markets_dir()
    if not root.is_dir():
        return []
    return [_load(p) for p in sorted(root.glob("*.yaml")) if _CODE.match(p.stem)]


def get_market(code: str) -> Market:
    code = (code or "").strip().lower()
    if not _CODE.match(code):
        raise ConfigError(f"Invalid market code: {code!r}")
    path = markets_dir() / f"{code}.yaml"
    if not path.is_file():
        known = ", ".join(m.code for m in list_markets()) or "none found"
        raise ConfigError(f"No market {code!r} in {markets_dir()} (found: {known}).")
    return _load(path)


def search_terms(market: Market, vertical: str = "") -> tuple[str, list[str]]:
    key = vertical or next(iter(market.verticals))
    if key not in market.verticals:
        raise ConfigError(f"{market.name} has no vertical {key!r} (has: {', '.join(market.verticals)}).")
    v = market.verticals[key]
    return v.industry, list(dict.fromkeys(v.variants))


# One search is paid for each (term x place). A whole country is possible, but not by accident.
MAX_PLACES = 60
_EXTRA_PLACE = re.compile(r"^[^\W\d_][\w .'’\-]{1,59}$", re.UNICODE)


def _fold(text: str) -> str:
    from sellbird.hispanic import fold
    return re.sub(r"\s+", " ", fold(text)).strip()


def _country(market: Market) -> str:
    return market.name


def _place(market: Market, region: str, city: str) -> str:
    # "Bogotá, Colombia", not "Bogotá, Bogotá D.C., Colombia"; and a main city keeps
    # the name it always had ("Cali, Colombia"), so one place is never two.
    short = f"{city}, {_country(market)}"
    if _fold(city) in _fold(region) or any(_fold(c) == _fold(short) for c in market.cities):
        return short
    return f"{city}, {region}, {_country(market)}"


def find_region(market: Market, name: str) -> str:
    key = _fold(name)
    for region in market.regions:
        if _fold(region) == key:
            return region
    raise ConfigError(f"{market.name} no tiene «{name}» en su lista de {market.region_label.lower()}s.")


def resolve_places(market: Market, cities: list[str] | None = None, regions: list[str] | None = None,
                   extra: list[str] | None = None) -> list[str]:
    """The places to search, from what the person picked.

    Only regions: every city of those regions. Only cities: those cities. Both:
    the two together. A city typed by hand ("extra") is added as written. Nothing
    picked: the country's main cities. The one place every screen asks.
    """
    cities = [c.strip() for c in (cities or []) if isinstance(c, str) and c.strip()]
    regions = [r.strip() for r in (regions or []) if isinstance(r, str) and r.strip()]
    extra = [e.strip() for e in (extra or []) if isinstance(e, str) and e.strip()]
    if not (cities or regions or extra):
        return list(market.cities)
    places: list[str] = []
    for name in regions:
        region = find_region(market, name)
        places += [_place(market, region, c) for c in market.regions[region]]
    for name in cities:
        wanted, _, region_hint = name.partition(",")
        hit = None
        for region, region_cities in market.regions.items():
            if region_hint.strip() and _fold(region_hint) != _fold(region):
                continue
            for c in region_cities:
                if _fold(c) == _fold(wanted):
                    hit = _place(market, region, c)
                    break
            if hit:
                break
        if not hit:                      # the older way: part of a main city's name
            w = _fold(name)
            hit = next((c for c in market.cities if w in _fold(c)), None)
        if not hit:
            raise ConfigError(f"«{name}» no está en la lista de ciudades de {market.name}. "
                              "Escríbela en «Otra ciudad» si no aparece.")
        places.append(hit)
    for name in extra:
        if not _EXTRA_PLACE.match(name):
            raise ConfigError(f"«{name[:40]}» no parece un nombre de ciudad (solo letras, espacios, punto y guion; máximo 60).")
        # A city the list already has keeps its department; any other is added as written.
        known = next((_place(market, r, c) for r, cs in market.regions.items() for c in cs
                      if _fold(c) == _fold(name)), None)
        places.append(known or f"{name}, {_country(market)}")
    places = list(dict.fromkeys(places))
    if len(places) > MAX_PLACES:
        raise ConfigError(f"Elegiste {len(places)} lugares y cada uno es una búsqueda de pago. "
                          f"El máximo es {MAX_PLACES}: elige menos departamentos o ciudades.")
    return places


def selection(code: str, vertical: str = "", cities: list[str] | None = None,
              regions: list[str] | None = None, extra: list[str] | None = None,
              limit: int = 30) -> dict:
    """What a choice of places would search and cost, before anything runs.
    The same function feeds the filter, the guided step and Encontrar."""
    market = get_market(code)
    places = resolve_places(market, cities, regions, extra)
    return {**estimate(market, vertical, limit=limit, cities=places),
            "code": market.code, "places": places, "place_count": len(places)}


def estimate(market: Market, vertical: str = "", limit: int = 30,
             cities: list[str] | None = None) -> dict:
    """Queries and Apify cost for one market, before anything runs."""
    from sellbird.collectors.discover import PROVIDERS, DiscoveryQuery

    industry, variants = search_terms(market, vertical)
    places = cities or market.cities
    queries = [DiscoveryQuery(term=t, location=c, depth=30, limit=limit)
               for t in [industry, *variants] for c in places]
    return {"queries": len(queries), "places": len(places),
            "cost": round(PROVIDERS["apify_maps"].estimate(queries), 2)}


def apply_market(code: str, vertical: str = "", cities: list[str] | None = None,
                 regions: list[str] | None = None, extra: list[str] | None = None) -> Path:
    """Merge the market's search settings into sellbird.local.yaml."""
    market = get_market(code)
    industry, variants = search_terms(market, vertical)
    chosen = resolve_places(market, cities, regions, extra)
    section = {
        "icp": {"industries": [industry], "keyword_variants": {industry: variants},
                "geography": chosen, "country_code": market.country_code},
        "writer": {"language": market.language, "formality": market.formality},
        # Outside business hours is quiet time, in the market's own zone.
        "usage": {"quiet_hours": {"timezone": market.timezone, "start": _hours(market)[1],
                                  "end": _hours(market)[0]}},
    }
    if market.send_window is not None:
        w = market.send_window
        section.setdefault("channels", {}).setdefault("email", {})["send_window"] = {
            "start": w.start, "end": w.end, "weekdays_only": True,
            "saturday_end": w.saturday_end, "holidays": w.holidays}
    titles = list(market.verticals[vertical or next(iter(market.verticals))].titles)
    if titles:
        section["icp"]["titles"] = titles
    current = Path(_find_config_file())
    base = yaml.safe_load(current.read_text(encoding="utf-8-sig")) or {}
    merged = _merge(base, section)
    # Replace, don't blend: a market's cities and terms stand alone.
    merged["icp"]["geography"] = chosen
    merged["icp"]["keyword_variants"] = {industry: variants}
    if titles:
        merged["icp"]["titles"] = titles
    try:
        SellbirdConfig(**merged)
    except Exception as e:
        raise ConfigError(f"The merged configuration is not valid: {e}")
    return save_merged(current, merged)


def _hours(market: Market) -> tuple[str, str]:
    start, _, end = market.business_hours.partition("-")
    return start.strip() or "09:00", end.strip() or "18:00"


def current_market_code() -> str:
    """The country the config is set to search in now, or ''."""
    try:
        from sellbird.config import load_config
        return (load_config().icp.country_code or "").lower()
    except Exception:
        return ""


def current_places() -> list[str]:
    """The places the config searches now (what Find businesses will use)."""
    try:
        from sellbird.config import load_config
        return list(load_config().icp.geography or [])
    except Exception:
        return []
