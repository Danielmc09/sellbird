"""Markets: one file per country, validated, applied without touching sending."""

from pathlib import Path

import pytest
import yaml

from sellbird import contacts, markets
from sellbird.config import ConfigError, SellbirdConfig

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    base = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    cfg = tmp_path / "sellbird.yaml"
    cfg.write_text(yaml.safe_dump(base, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(markets, "_find_config_file", lambda: str(cfg))
    monkeypatch.setenv("SELLBIRD_MARKETS", str(REPO / "markets"))
    return tmp_path


def test_every_shipped_market_is_valid():
    found = {m.code for m in markets.list_markets()}
    assert {"co", "mx", "pe", "cl", "ar", "us", "ca", "es"} <= found
    for m in markets.list_markets():
        assert m.cities and m.verticals["real_estate"].variants


def test_apply_sets_search_country_and_language_but_not_sending(home):
    markets.apply_market("mx")
    out = yaml.safe_load((home / "sellbird.local.yaml").read_text(encoding="utf-8"))
    cfg = SellbirdConfig(**out)
    assert cfg.icp.country_code == "mx" and cfg.writer.language == "es"
    assert all(c.endswith("México") for c in cfg.icp.geography)
    base = yaml.safe_load((home / "sellbird.yaml").read_text(encoding="utf-8"))
    # Mexico has no send_window of its own: sending stays as it was.
    assert out["channels"] == base["channels"] and out["compliance"] == base["compliance"]


def test_switching_markets_replaces_cities_and_terms(home):
    markets.apply_market("co")
    markets.apply_market("us")
    cfg = SellbirdConfig(**yaml.safe_load((home / "sellbird.local.yaml").read_text(encoding="utf-8")))
    assert cfg.icp.country_code == "us" and cfg.writer.language == "en"
    assert not any("Colombia" in c for c in cfg.icp.geography)
    assert list(cfg.icp.keyword_variants) == ["real estate agency"]


def test_city_filter_and_unknown_inputs(home):
    markets.apply_market("co", cities=["bogot", "cali"])
    cfg = SellbirdConfig(**yaml.safe_load((home / "sellbird.local.yaml").read_text(encoding="utf-8")))
    assert cfg.icp.geography == ["Bogotá, Colombia", "Cali, Colombia"]
    with pytest.raises(ConfigError):
        markets.apply_market("zz")
    with pytest.raises(ConfigError):
        markets.apply_market("../co")
    with pytest.raises(ConfigError):
        markets.apply_market("co", cities=["Atlantis"])
    with pytest.raises(ConfigError):
        markets.apply_market("co", vertical="spaceships")


def test_estimate_counts_searches_and_respects_limit():
    m = markets.get_market("co")
    small = markets.estimate(m, limit=10)
    big = markets.estimate(m, limit=30)
    assert small["queries"] == big["queries"] == 6 * 4
    assert big["cost"] == pytest.approx(small["cost"] * 3)


def test_a_bad_rule_or_zone_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("SELLBIRD_MARKETS", str(tmp_path))
    good = yaml.safe_load((REPO / "markets/co.yaml").read_text(encoding="utf-8"))
    for key, value in (("rule", "anything_goes"), ("timezone", "Mars/Olympus")):
        (tmp_path / "co.yaml").write_text(yaml.safe_dump({**good, key: value}), encoding="utf-8")
        with pytest.raises(ConfigError):
            markets.get_market("co")


def test_market_country_sets_the_phone_region(monkeypatch):
    monkeypatch.delenv("APIFY_COUNTRY_CODE", raising=False)
    contacts.set_region("mx")
    try:
        assert contacts.default_region() == "MX"
    finally:
        contacts.set_region("")
    assert contacts.default_region() == "CO"
