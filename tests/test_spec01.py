"""Evals de la SPEC 01 (ingesta). Sin red real: todo con transportes simulados."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx
import pytest

from src.core.config import Market, load_markets
from src.core.db import LeadStore
from src.core.logger import PIIMaskingFilter, mask_text
from src.core.phone_normalizer import normalize_phone
from src.core.security import SecuritySSRFError, validate_public_url
from src.core.status import EnrichmentStatus, LeadStatus, PhoneType
from src.pipelines.ingest import build_queries, ingest_places, run_ingest
from src.providers.discovery.apify import ApifyMapsProvider
from src.providers.discovery.base import PlaceDiscoveryProvider
from src.providers.discovery.nimble import NimbleEnricherProvider, parse_html

FIX = Path(__file__).parent / "fixtures" / "spec01"
M, L, I = PhoneType.MOBILE, PhoneType.LANDLINE, PhoneType.INVALID


@pytest.fixture
def market() -> Market:
    return load_markets("quolix").markets["CO"]


def _public_resolver(_host: str) -> list[str]:
    return ["93.184.216.34"]


def _nimble(handler, calls: list | None = None) -> NimbleEnricherProvider:
    def wrapped(req: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(req)
        return handler(req)

    return NimbleEnricherProvider(
        "test-key",
        client=httpx.Client(transport=httpx.MockTransport(wrapped)),
        sleep=lambda _s: None,
        resolver=_public_resolver,
    )


def _html_handler(req: httpx.Request) -> httpx.Response:
    body = json.loads(req.content)["url"]
    name = "site_dos.html" if "dos" in body else "site_uno.html"
    return httpx.Response(200, json={"data": {"html": (FIX / name).read_text()}})


class FakeDiscovery(PlaceDiscoveryProvider):
    name = "fake"

    def search(self, queries, *, country_code, max_places):
        items = json.loads((FIX / "apify_items.json").read_text())
        return ApifyMapsProvider.parse_items(items)[:max_places]


# ---------------- Eval 1: normalización CO ----------------
@pytest.mark.parametrize(
    ("raw", "e164", "ptype"),
    [
        ("310 555 1234", "+573105551234", M),
        ("031 6012345", "+576016012345", L),  # marcación antigua 03+1 -> 601
        ("+57 (320) 999-8877", "+573209998877", M),
        ("576042223344", "+576042223344", L),
        ("(601) 744 5566", "+576017445566", L),
        ("0057 315 777 8899", "+573157778899", M),
        ("3001234", None, I),  # muy corto
        ("+57 360 123 4567", None, I),  # 360 no es rango móvil
        ("abc", None, I),
        ("", None, I),
    ],
)
def test_eval1_phone_normalization_co(raw, e164, ptype):
    r = normalize_phone(raw, "CO")
    assert (r.e164, r.phone_type) == (e164, ptype)


def test_phone_none_is_invalid():
    assert normalize_phone(None).phone_type is I


# ---------------- Eval 2: SSRF ----------------
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://172.16.0.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://user:pw@example.com/",
        "http://example.com:6379/",
        "ftp://example.com/",
        "",
    ],
)
def test_eval2_ssrf_blocked_without_http(url):
    calls: list = []
    enricher = _nimble(_html_handler, calls)
    with pytest.raises(SecuritySSRFError):
        enricher.enrich(url)
    assert calls == []


def test_ssrf_blocks_hostname_resolving_to_private():
    with pytest.raises(SecuritySSRFError):
        validate_public_url("https://evil.example.com", lambda _h: ["10.1.2.3"])
    with pytest.raises(SecuritySSRFError):  # un solo registro privado basta
        validate_public_url("https://evil.example.com", lambda _h: ["93.184.216.34", "127.0.0.1"])
    assert validate_public_url("https://ok.example.com/x", _public_resolver)


# ---------------- Eval 3: idempotencia ----------------
def test_eval3_idempotent_ingestion(market, tmp_path):
    store = LeadStore(tmp_path / "t.db")
    assert store.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    enricher = _nimble(_html_handler)
    places = ApifyMapsProvider.parse_items(json.loads((FIX / "apify_items.json").read_text()))

    r1 = ingest_places(store, "quolix", market, places, enricher)
    n = store.count("quolix")
    # plc_005 comparte dominio con plc_001: deduplicado por dominio.
    assert (r1.inserted, r1.duplicates, n) == (4, 1, 4)

    store.set_status("quolix", "plc_001", LeadStatus.CONTACTED_1)
    first_seen = store.get("quolix", "plc_001")["last_seen_at"]
    r2 = ingest_places(store, "quolix", market, places, enricher)
    assert (r2.inserted, r2.duplicates) == (0, 5)
    assert store.count("quolix") == n
    row = store.get("quolix", "plc_001")
    assert row["status"] == "CONTACTED_1"  # no se pisa el estado comercial
    assert row["last_seen_at"] >= first_seen


def test_workspaces_are_isolated(market):
    store = LeadStore(":memory:")
    places = ApifyMapsProvider.parse_items(json.loads((FIX / "apify_items.json").read_text()))
    ingest_places(store, "quolix", market, places, None)
    ingest_places(store, "otro", market, places, None)
    assert store.count("quolix") == store.count("otro") > 0


def test_lead_classification(market):
    store = LeadStore(":memory:")
    places = ApifyMapsProvider.parse_items(json.loads((FIX / "apify_items.json").read_text()))
    ingest_places(store, "quolix", market, places, _nimble(_html_handler))
    one = store.get("quolix", "plc_001")
    assert one["status"] == "NEW_ENRICHED" and one["has_whatsapp_widget"] == 1
    assert one["primary_whatsapp_candidate"] == "+573105551234"
    assert json.loads(one["emails_json"]) == ["contacto@uno.example.com", "info@uno.example.com"]
    two = store.get("quolix", "plc_002")  # solo fijo, sin correo -> descartado
    assert two["status"] == "DISCARDED_NO_CONTACT" and two["uses_external_portals_only"] == 1
    assert store.get("quolix", "plc_003")["primary_whatsapp_candidate"] == "+573209998877"
    assert store.get("quolix", "plc_004")["status"] == "DISCARDED_NO_CONTACT"


# ---------------- Eval 4: fallback ----------------
@pytest.mark.parametrize("code", [429, 500])
def test_eval4_enrichment_fallback(market, code):
    calls: list = []
    enricher = _nimble(lambda _r: httpx.Response(code), calls)
    store = LeadStore(":memory:")
    places = ApifyMapsProvider.parse_items(json.loads((FIX / "apify_items.json").read_text()))
    report = ingest_places(store, "quolix", market, places, enricher)
    assert report.seen == 5 and store.count("quolix") == 4  # el lote se completa
    assert len(calls) >= 4  # hubo reintentos
    one = store.get("quolix", "plc_001")
    assert one["enrichment_status"] == EnrichmentStatus.PARTIAL
    assert one["primary_whatsapp_candidate"] == "+573105551234"  # dato de Apify
    # Sin contacto y con enriquecimiento fallido: NO se descarta, queda NEW.
    assert store.get("quolix", "plc_002")["status"] == "NEW"
    # Sin sitio web, sin nada que enriquecer: se evalúa solo con Apify.
    assert store.get("quolix", "plc_004")["status"] == "DISCARDED_NO_CONTACT"


# ---------------- Extras ----------------
def test_parse_html_signals():
    res = parse_html((FIX / "site_uno.html").read_text(), "https://uno.example.com")
    assert "logo@2x.png" not in res.emails
    assert res.whatsapp_numbers == ["+573105551234"]
    assert res.instagram_url and res.has_whatsapp_widget
    assert not res.uses_external_portals_only


def test_apify_provider_flow_and_headers():
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        p = req.url.path
        if req.method == "POST":
            return httpx.Response(201, json={"data": {"id": "r1", "defaultDatasetId": "d1", "status": "RUNNING"}})
        if p.endswith("/actor-runs/r1"):
            return httpx.Response(200, json={"data": {"id": "r1", "defaultDatasetId": "d1", "status": "SUCCEEDED"}})
        return httpx.Response(200, json=json.loads((FIX / "apify_items.json").read_text()))

    prov = ApifyMapsProvider(
        "tok", client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda _s: None, max_places_per_search=30,
    )  # fmt: skip
    places = prov.search(["inmobiliaria Chapinero Bogotá Colombia"], country_code="CO", max_places=3)
    assert len(places) == 3
    start = json.loads(seen[0].content)
    assert start["maxCrawledPlacesPerSearch"] == 3 and start["searchStringsArray"]
    assert all("tok" not in str(r.url) for r in seen)  # token solo por header


def test_run_ingest_limit_and_queries(market):
    q = build_queries(market, "Bogotá")
    assert len(q) == 2 * 4 and q[0][0] == "inmobiliaria Chapinero Bogotá Colombia"
    store = LeadStore(":memory:")
    r = run_ingest(
        store=store, workspace_id="quolix", market=market, discovery=FakeDiscovery(),
        enricher=None, city="Bogotá", limit=2,
    )  # fmt: skip
    assert r.seen == 2
    with pytest.raises(ValueError):
        run_ingest(
            store=store, workspace_id="quolix", market=market, discovery=FakeDiscovery(),
            enricher=None, city=None, limit=101,
        )  # fmt: skip


def test_log_masking(caplog):
    assert mask_text("tel +573001234567") == "tel +57300***4567"
    assert "c***@***" in mask_text("mail correo@x.com")
    assert "abc123" not in mask_text("Authorization: Bearer abc123 token=abc123")
    log = logging.getLogger("t")
    log.addFilter(PIIMaskingFilter())
    with caplog.at_level(logging.INFO):
        log.info("lead %s", "+573001234567")
    assert "+57300***4567" in caplog.text and "3001234567" not in caplog.text


def test_unified_status_covers_all_specs():
    names = {s.value for s in LeadStatus}
    needed = {"NEW_ENRICHED", "DISCARDED_NO_CONTACT", "DISCARDED_LOW_FIT", "CONTACTED_1",
              "REPLIED", "REPLIED_HOT", "OPT_OUT", "DEMO_SCHEDULED", "WON", "DISCARDED"}  # fmt: skip
    assert needed <= names
