"""Per-market compliance reminders, Spanish defaults and drafting language."""

from pathlib import Path

import pytest
import yaml

from sellbird import markets
from sellbird.agents.writer import language_block
from sellbird.config import (
    DEFAULT_OPT_OUT_LINE, DEFAULT_OPT_OUT_LINE_ES, ComplianceConfig, SellbirdConfig,
    compliance_footer_lines, compliance_notice,
)
from sellbird.gate import pre_send_check
from sellbird.market_rules import SUGGESTED, market_notice

REPO = Path(__file__).resolve().parent.parent


def _cfg(country="", language="en", formality="", **compliance):
    data = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    data["icp"]["country_code"] = country
    data["writer"] = {**(data.get("writer") or {}), "language": language, "formality": formality}
    data["compliance"] = {**(data.get("compliance") or {}), **compliance}
    data.setdefault("channels", {}).setdefault("email", {})["enabled"] = True
    return SellbirdConfig(**data)


@pytest.fixture(autouse=True)
def _markets(monkeypatch):
    monkeypatch.setenv("SELLBIRD_MARKETS", str(REPO / "markets"))


def test_footer_order_and_spanish_default():
    cfg = _cfg(language="es", postal_address="Calle 1, Ciudad", source_notice="De tu web.")
    assert compliance_footer_lines(cfg) == ["Calle 1, Ciudad", "De tu web.", DEFAULT_OPT_OUT_LINE_ES]
    assert compliance_footer_lines(_cfg(language="en"))[-1] == DEFAULT_OPT_OUT_LINE


def test_own_opt_out_line_is_never_replaced():
    cfg = _cfg(language="es", opt_out_line="Si prefieres darte de baja, respóndeme «baja».")
    assert compliance_footer_lines(cfg)[-1] == "Si prefieres darte de baja, respóndeme «baja»."


def test_suggested_wording_is_valid_in_both_languages():
    for lines in SUGGESTED.values():
        ComplianceConfig(**lines)


def test_latam_market_asks_for_a_source_line_in_spanish():
    note = market_notice(_cfg("co", "es"))
    assert "habeas_data" in note and "compliance.source_notice" in note
    assert market_notice(_cfg("co", "es", source_notice="De tu web.", data_policy_line="Responsable: Ejemplo SAS. https://example.com/datos")) == ""


def test_us_asks_for_postal_address_and_canada_for_consent():
    assert "postal address" in market_notice(_cfg("us"))
    assert "consent" in market_notice(_cfg("ca", postal_address="1 Main St"))
    assert market_notice(_cfg("us", postal_address="1 Main St")) == ""
    assert market_notice(_cfg("")) == ""


def test_compliance_notice_includes_the_market_reminder():
    assert "habeas_data" in compliance_notice(_cfg("co", "es", postal_address="Calle 1"))


def test_gate_requires_the_source_line_when_one_is_set():
    base = dict(to_email="ana@example.com", subject="Hola", kind="sequence")
    assert pre_send_check(body="Hola Ana", source_notice="De tu web.", **base).reasons == [
        "source notice footer missing"]
    assert pre_send_check(body="Hola Ana\n\nDe tu web.", source_notice="De tu web.", **base).ok


def test_language_block_follows_language_and_formality():
    assert language_block(_cfg(language="en")) == ""
    assert "de usted" in language_block(_cfg(language="es", formality="usted"))
    assert "de vos" in language_block(_cfg(language="es", formality="vos"))
    assert "neutro" in language_block(_cfg(language="es"))


def test_apply_market_sets_register_and_quiet_hours_but_not_compliance(tmp_path, monkeypatch):
    base = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    cfg = tmp_path / "sellbird.yaml"
    cfg.write_text(yaml.safe_dump(base, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(markets, "_find_config_file", lambda: str(cfg))
    markets.apply_market("ar")
    out = yaml.safe_load((tmp_path / "sellbird.local.yaml").read_text(encoding="utf-8"))
    assert out["writer"]["formality"] == "vos"
    assert out["usage"]["quiet_hours"] == {"timezone": "America/Argentina/Buenos_Aires",
                                           "start": "18:00", "end": "09:00"}
    assert out["compliance"] == base["compliance"] and out["channels"] == base["channels"]


def test_a_market_without_a_postal_rule_is_not_asked_for_one_or_told_about_us_law():
    text = compliance_notice(_cfg("co", "es", postal_address=""))
    assert "postal" not in text.split("Mercado")[0] and "CAN-SPAM" not in text
    assert "habeas_data" in text


def test_a_us_market_still_asks_for_a_postal_address():
    assert "compliance.postal_address" in compliance_notice(_cfg("us", "en", postal_address=""))
