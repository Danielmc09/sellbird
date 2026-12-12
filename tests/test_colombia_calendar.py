"""Colombia's calendar: public holidays, Saturday morning, and the data-policy footer line."""

from datetime import date, datetime
from pathlib import Path

import pytest
import pytz
import yaml

from sellbird import holidays, markets
from sellbird.config import ComplianceConfig, SellbirdConfig, SendWindowConfig, compliance_footer_lines
from sellbird.gate import pre_send_check
from sellbird.market_rules import market_notice
from sellbird.send_window import in_window, next_send_time

REPO = Path(__file__).resolve().parent.parent
BOGOTA = "America/Bogota"


def test_colombia_2026_holidays_are_the_official_eighteen():
    official = {
        "2026-01-01", "2026-01-12", "2026-03-23", "2026-04-02", "2026-04-03", "2026-05-01",
        "2026-05-18", "2026-06-08", "2026-06-15", "2026-06-29", "2026-07-20", "2026-08-07",
        "2026-08-17", "2026-10-12", "2026-11-02", "2026-11-16", "2026-12-08", "2026-12-25",
    }
    assert {d.isoformat() for d in holidays.colombia(2026)} == official


def test_moved_holidays_land_on_a_monday_and_fixed_ones_stay():
    days = holidays.colombia(2027)
    assert date(2027, 7, 20) in days and date(2027, 12, 25) in days   # fixed dates
    moved = [d for d, n in days.items() if n in ("Reyes Magos", "Corpus Christi", "Todos los Santos")]
    assert moved and all(d.weekday() == 0 for d in moved)
    assert holidays.is_holiday("CO", date(2027, 3, 26)) and not holidays.is_holiday("co", date(2027, 3, 24))
    assert not holidays.is_holiday("xx", date(2027, 3, 26))


def _utc(y, m, d, h):          # a Bogota wall-clock time as naive UTC
    return pytz.timezone(BOGOTA).localize(datetime(y, m, d, h)).astimezone(pytz.utc).replace(tzinfo=None)


W = SendWindowConfig(start="09:00", end="18:00", saturday_end="13:00", holidays="co")


def test_saturday_is_open_until_one_and_sunday_is_closed():
    assert in_window(_utc(2026, 12, 12, 10), BOGOTA, W)          # Saturday 10:00
    assert not in_window(_utc(2026, 12, 12, 14), BOGOTA, W)      # Saturday 14:00
    assert not in_window(_utc(2026, 12, 13, 10), BOGOTA, W)      # Sunday
    assert not in_window(_utc(2026, 12, 12, 10), BOGOTA, SendWindowConfig(start="09:00", end="18:00"))


def test_a_holiday_is_closed_and_the_next_send_skips_it():
    assert not in_window(_utc(2026, 12, 8, 10), BOGOTA, W)       # Inmaculada, a Tuesday
    after = next_send_time(_utc(2026, 12, 8, 10), BOGOTA, W)
    local = pytz.utc.localize(after).astimezone(pytz.timezone(BOGOTA))
    assert local.date() == date(2026, 12, 9) and local.hour >= 9


def test_the_window_validates_its_new_fields():
    with pytest.raises(ValueError):
        SendWindowConfig(holidays="zz")
    with pytest.raises(ValueError):
        SendWindowConfig(start="09:00", end="18:00", saturday_end="08:00")
    assert SendWindowConfig(saturday_end="").saturday_end == ""


@pytest.fixture
def home(tmp_path, monkeypatch):
    base = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    cfg = tmp_path / "sellbird.yaml"
    cfg.write_text(yaml.safe_dump(base, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(markets, "_find_config_file", lambda: str(cfg))
    monkeypatch.setenv("SELLBIRD_MARKETS", str(REPO / "markets"))
    return tmp_path


def test_applying_colombia_turns_on_the_colombian_send_window(home):
    markets.apply_market("co")
    out = yaml.safe_load((home / "sellbird.local.yaml").read_text(encoding="utf-8"))
    cfg = SellbirdConfig(**out)
    w = cfg.channels.email.send_window
    assert (w.start, w.end, w.saturday_end, w.holidays, w.weekdays_only) == ("09:00", "18:00", "13:00", "co", True)


def test_the_data_policy_line_goes_in_the_footer_and_the_notice_asks_for_it(home, monkeypatch):
    monkeypatch.setenv("SELLBIRD_MARKETS", str(REPO / "markets"))
    data = yaml.safe_load((REPO / "sellbird.yaml").read_text(encoding="utf-8"))
    data["icp"]["country_code"] = "co"
    data["writer"] = {**(data.get("writer") or {}), "language": "es"}
    data.setdefault("channels", {}).setdefault("email", {})["enabled"] = True
    cfg = SellbirdConfig(**data)
    assert "data_policy_line" in market_notice(cfg)
    data["compliance"] = {**(data.get("compliance") or {}),
                          "data_policy_line": "Responsable: Ejemplo SAS. Política de datos: https://example.com/datos"}
    cfg = SellbirdConfig(**data)
    assert "data_policy_line" not in market_notice(cfg)
    lines = compliance_footer_lines(cfg)
    assert lines[-2].startswith("Responsable") and "baja" not in lines[-2]


def test_the_policy_link_does_not_use_up_the_one_link_allowed():
    policy = "Política de datos: https://example.com/datos"
    body = "Hola Ana,\n\nAgende aquí: https://example.com/cita\n\n" + policy + "\nResponda para no recibir más."
    with_exempt = pre_send_check("ana@example.com", "Hola", body, kind="reply", data_policy_line=policy)
    without = pre_send_check("ana@example.com", "Hola", body, kind="reply")
    assert not any("too many links" in r for r in with_exempt.reasons)
    assert any("too many links" in r for r in without.reasons)


def test_compliance_config_default_has_no_policy_line():
    assert ComplianceConfig().data_policy_line == ""
