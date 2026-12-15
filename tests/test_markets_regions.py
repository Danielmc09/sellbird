"""The location filter: country, department/state, city, or both; and one count
everywhere (the filter, the guided step and Encontrar)."""

from pathlib import Path

import pytest
import yaml

from sellbird import markets
from sellbird.config import ConfigError, SellbirdConfig
from sellbird.hispanic import fold
from tests.test_dashboard_signals import client  # noqa: F401  (fixture)

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    base = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    cfg = tmp_path / "sellbird.yaml"
    cfg.write_text(yaml.safe_dump(base, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(markets, "_find_config_file", lambda: str(cfg))
    monkeypatch.setenv("SELLBIRD_MARKETS", str(REPO / "markets"))
    return tmp_path


def test_every_market_has_regions_and_a_label():
    for m in markets.list_markets():
        assert m.regions and m.region_label, m.code
        for region, cities in m.regions.items():
            assert cities, f"{m.code}/{region} has no cities"
    assert markets.get_market("co").region_label == "Departamento"
    assert markets.get_market("mx").region_label == "Estado"
    assert markets.get_market("ar").region_label == "Provincia"


def test_main_cities_are_in_the_regions_of_their_market():
    for m in markets.list_markets():
        known = {fold(c) for r in m.regions.values() for c in r}
        for main in m.cities:
            assert fold(main.split(",")[0]) in known, (m.code, main)


def test_nothing_picked_is_the_main_cities():
    co = markets.get_market("co")
    assert markets.resolve_places(co) == co.cities


def test_a_department_is_all_its_cities():
    co = markets.get_market("co")
    places = markets.resolve_places(co, regions=["antioquia"])           # case and accents don't matter
    assert len(places) == len(co.regions["Antioquia"]) and all("Colombia" in p for p in places)
    assert "Medellín, Colombia" in places and "Envigado, Antioquia, Colombia" in places


def test_one_city_is_just_that_city():
    assert markets.resolve_places(markets.get_market("mx"), cities=["Monterrey"]) == ["Monterrey, México"]
    assert markets.resolve_places(markets.get_market("co"), cities=["Chia"]) == ["Chía, Cundinamarca, Colombia"]


def test_department_and_city_together_is_the_union_without_repeats():
    co = markets.get_market("co")
    both = markets.resolve_places(co, regions=["Antioquia"], cities=["Cali", "Medellín"])
    assert both[:len(co.regions["Antioquia"])] == markets.resolve_places(co, regions=["Antioquia"])
    assert "Cali, Colombia" in both and len(both) == len(set(both)) == len(co.regions["Antioquia"]) + 1


def test_a_typed_city_is_added_and_checked():
    co = markets.get_market("co")
    assert markets.resolve_places(co, extra=["La Ceja"]) == ["La Ceja, Colombia"]
    assert markets.resolve_places(co, extra=["Chía"]) == ["Chía, Cundinamarca, Colombia"]
    for bad in ("<script>", "x", "a" * 80, "Bogotá; DROP"):
        with pytest.raises(ConfigError):
            markets.resolve_places(co, extra=[bad])


def test_unknown_picks_and_too_many_places_are_refused_in_spanish():
    co = markets.get_market("co")
    with pytest.raises(ConfigError, match="no tiene"):
        markets.resolve_places(co, regions=["Atlantida"])
    with pytest.raises(ConfigError, match="Otra ciudad"):
        markets.resolve_places(co, cities=["Atlantis"])
    with pytest.raises(ConfigError, match="máximo"):
        markets.resolve_places(co, extra=[f"Ciudad {chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(70)])


def test_apply_writes_the_chosen_places(home):
    markets.apply_market("co", regions=["Antioquia"], cities=["Cali"])
    cfg = SellbirdConfig(**yaml.safe_load((home / "sellbird.local.yaml").read_text(encoding="utf-8")))
    assert cfg.icp.geography == markets.resolve_places(markets.get_market("co"), regions=["Antioquia"], cities=["Cali"])
    assert cfg.icp.country_code == "co"


def test_the_endpoint_gives_regions_and_the_filter_count(client):
    data = client.get("/api/markets").json()
    co = next(m for m in data["markets"] if m["code"] == "co")
    assert co["region_label"] == "Departamento" and "Antioquia" in co["regions"]
    r = client.post("/api/markets/places", json={"code": "co", "regions": ["Antioquia"], "limit": 20}).json()
    assert r["success"] and r["place_count"] == 6 and r["queries"] == 6 * 4
    bad = client.post("/api/markets/places", json={"code": "co", "regions": ["Nada"]})
    assert bad.status_code == 400 and "no tiene" in bad.json()["message"]
    assert client.post("/api/markets/places", json={"code": "zz"}).status_code == 400


def test_the_filter_count_is_the_count_encontrar_shows(client, home, monkeypatch):
    """Pick a department and a city, apply, then ask Encontrar to estimate the same
    places: same searches, same cost."""
    # Encontrar reads the config the way it always does: the local file once the market is applied.
    monkeypatch.setattr("sellbird.config._find_config_file", lambda: str(
        home / "sellbird.local.yaml" if (home / "sellbird.local.yaml").exists() else home / "sellbird.yaml"))
    pick = {"code": "co", "regions": ["Antioquia"], "cities": ["Cali"], "limit": 20}
    shown = client.post("/api/markets/places", json=pick).json()
    applied = client.post("/api/markets/apply", json=pick).json()
    assert applied["success"] and applied["places"] == shown["places"]
    est = client.post("/api/discover/estimate", json={
        "provider": "apify_maps", "cities": applied["places"], "limit": 20, "depth": 30}).json()
    assert est["query_count"] == shown["queries"]
    assert est["estimated_cost"] == pytest.approx(shown["cost"], abs=0.01)
