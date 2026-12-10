"""Pipeline de ingesta: Apify (Maps) -> Nimbleway (sitio web) -> SQLite.

Uso:
    APIFY_TOKEN=... NIMBLE_API_KEY=... python -m src.pipelines.ingest \
        --workspace quolix --country CO --city Bogotá --limit 20
    python -m src.pipelines.ingest --workspace quolix --country CO --dry-run
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from src.core.config import Market, load_markets, optional_env
from src.core.db import LeadStore, normalize_domain
from src.core.logger import get_logger, setup_logging
from src.core.models import EnrichmentResult, Lead, RawPlace
from src.core.phone_normalizer import (
    NormalizedPhone,
    normalize_phone,
    pick_whatsapp_candidate,
)
from src.core.security import SecuritySSRFError
from src.core.status import EnrichmentStatus, LeadStatus, PhoneType
from src.providers.discovery.base import (
    PlaceDiscoveryProvider,
    ProviderError,
    WebsiteEnricherProvider,
)

log = get_logger(__name__)

MAX_TEST_LIMIT = 100


@dataclass
class IngestReport:
    seen: int = 0
    inserted: int = 0
    duplicates: int = 0
    by_status: Counter = field(default_factory=Counter)
    by_enrichment: Counter = field(default_factory=Counter)


def build_queries(market: Market, city: str | None = None) -> list[tuple[str, str, str | None]]:
    """(consulta, ciudad, zona) = término + zona + ciudad + país."""
    out: list[tuple[str, str, str | None]] = []
    for loc in market.locations:
        if city and loc.city.lower() != city.lower():
            continue
        for term in market.search_terms:
            for zone in loc.zones or [None]:
                parts = [term, zone, loc.city, market.country_name]
                out.append((" ".join(p for p in parts if p), loc.city, zone))
    return out


def _valid_email(e: str) -> bool:
    return "@" in e and "." in e.split("@")[-1]


def build_lead(
    workspace_id: str,
    market: Market,
    place: RawPlace,
    enricher: WebsiteEnricherProvider | None,
) -> Lead:
    region = market.country_code
    enrichment = EnrichmentResult()
    enr_status = EnrichmentStatus.SKIPPED
    if place.website and enricher is not None:
        try:
            enrichment = enricher.enrich(place.website)
            enr_status = EnrichmentStatus.COMPLETE
        except SecuritySSRFError:
            log.warning("URL de sitio bloqueada por SSRF; se omite el enriquecimiento")
        except ProviderError as exc:
            # Degradación controlada: se conservan los datos de Apify.
            log.warning("Enriquecimiento parcial: %s", exc)
            enr_status = EnrichmentStatus.PARTIAL

    raw_phones = [place.phone, *enrichment.whatsapp_numbers, *enrichment.extra_phones]
    phones: list[NormalizedPhone] = [normalize_phone(p, region) for p in raw_phones if p]
    whatsapp = pick_whatsapp_candidate(phones)
    landline = next((p.e164 for p in phones if p.phone_type is PhoneType.LANDLINE), None)
    primary = whatsapp or landline
    ptype = (
        PhoneType.MOBILE if whatsapp else PhoneType.LANDLINE if landline else PhoneType.INVALID
    )
    emails = [e for e in enrichment.emails if _valid_email(e)]

    if emails or whatsapp:
        # Con contacto utilizable: listo salvo que el enriquecimiento fallara.
        status = (
            LeadStatus.NEW
            if enr_status is EnrichmentStatus.PARTIAL
            else LeadStatus.NEW_ENRICHED
        )
    elif enr_status is EnrichmentStatus.PARTIAL:
        status = LeadStatus.NEW  # No descartar: Nimbleway falló, falta información.
    else:
        status = LeadStatus.DISCARDED_NO_CONTACT

    return Lead(
        workspace_id=workspace_id,
        place_id=place.place_id,
        name=place.name,
        address=place.address,
        city=place.city,
        zone=place.zone,
        country_code=region,
        website_url=place.website,
        normalized_domain=normalize_domain(place.website),
        emails=emails,
        phone_raw=place.phone,
        primary_phone_e164=primary,
        phone_type=ptype,
        primary_whatsapp_candidate=whatsapp,
        landline_e164=landline,
        instagram_url=enrichment.instagram_url,
        has_whatsapp_widget=enrichment.has_whatsapp_widget,
        uses_external_portals_only=enrichment.uses_external_portals_only,
        status=status,
        enrichment_status=enr_status,
    )


def ingest_places(
    store: LeadStore,
    workspace_id: str,
    market: Market,
    places: list[RawPlace],
    enricher: WebsiteEnricherProvider | None,
) -> IngestReport:
    report = IngestReport()
    for place in places:
        report.seen += 1
        lead = build_lead(workspace_id, market, place, enricher)
        if store.upsert(lead):
            report.inserted += 1
            report.by_status[lead.status.value] += 1
            report.by_enrichment[lead.enrichment_status.value] += 1
        else:
            report.duplicates += 1
    return report


def run_ingest(
    *,
    store: LeadStore,
    workspace_id: str,
    market: Market,
    discovery: PlaceDiscoveryProvider,
    enricher: WebsiteEnricherProvider | None,
    city: str | None,
    limit: int,
) -> IngestReport:
    if not 1 <= limit <= MAX_TEST_LIMIT:
        raise ValueError(f"limit debe estar entre 1 y {MAX_TEST_LIMIT}")
    queries = [q for q, _, _ in build_queries(market, city)]
    if not queries:
        raise ValueError("Sin consultas: revisa --city y markets.yaml")
    places = discovery.search(queries, country_code=market.country_code, max_places=limit)
    return ingest_places(store, workspace_id, market, places[:limit], enricher)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ingesta de leads (SPEC 01)")
    ap.add_argument("--workspace", default="quolix")
    ap.add_argument("--country", default="CO")
    ap.add_argument("--city")
    ap.add_argument("--limit", type=int, default=20, help=f"1-{MAX_TEST_LIMIT}")
    ap.add_argument("--max-per-search", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true", help="Muestra el plan; sin red ni DB")
    ap.add_argument("--db", type=Path)
    args = ap.parse_args(argv)
    if not 1 <= args.limit <= MAX_TEST_LIMIT:
        ap.error(f"--limit debe estar entre 1 y {MAX_TEST_LIMIT}")

    setup_logging()
    market = load_markets(args.workspace).markets.get(args.country.upper())
    if market is None:
        ap.error(f"País sin configurar en markets.yaml: {args.country}")
    plan = build_queries(market, args.city)
    if args.dry_run:
        print(f"[dry-run] {len(plan)} consultas, máx. {args.limit} lugares:")
        for q, _, _ in plan[:10]:
            print(f"  - {q}")
        return 0

    from src.providers.discovery.apify import ApifyMapsProvider
    from src.providers.discovery.nimble import NimbleEnricherProvider

    discovery = ApifyMapsProvider(max_places_per_search=args.max_per_search)
    enricher = NimbleEnricherProvider() if optional_env("NIMBLE_API_KEY") else None
    if enricher is None:
        log.warning("NIMBLE_API_KEY no definida: sin enriquecimiento web")
    store = LeadStore(args.db or Path("data") / f"{args.workspace}.db")
    try:
        r = run_ingest(
            store=store, workspace_id=args.workspace, market=market, discovery=discovery,
            enricher=enricher, city=args.city, limit=args.limit,
        )  # fmt: skip
    finally:
        store.close()
    print(
        f"vistos={r.seen} nuevos={r.inserted} duplicados={r.duplicates} "
        f"estados={dict(r.by_status)} enriquecimiento={dict(r.by_enrichment)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
