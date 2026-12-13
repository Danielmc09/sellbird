"""Quiet hours: editable, shown in the status, night website reading; log in Spanish; compliance lines."""
import asyncio
import re
from pathlib import Path

import pytest
import yaml

from sellbird import offer


def test_save_quiet_hours_validates_and_keeps_zone(tmp_path):
    f = tmp_path / "c.yaml"
    f.write_text(yaml.safe_dump({"usage": {"quiet_hours": {"start": "22:00", "end": "07:00",
                                                           "timezone": "America/Bogota"}}}))
    out = offer.save_quiet_hours(f, "21:30", "06:00")
    assert out == {"start": "21:30", "end": "06:00", "timezone": "America/Bogota"}
    assert yaml.safe_load(f.read_text())["usage"]["quiet_hours"]["timezone"] == "America/Bogota"
    with pytest.raises(ValueError):
        offer.save_quiet_hours(f, "25:00", "06:00")
    with pytest.raises(ValueError):
        offer.save_quiet_hours(f, "21:30", "tarde")


def test_compliance_lines_are_editable(tmp_path):
    f = tmp_path / "c.yaml"
    f.write_text("compliance: {}\n")
    offer.save_company(f, "compliance", {"source_notice": "Encontré tu correo en tu sitio.",
                                         "data_policy_line": "Responsable: Ejemplo SAS. https://example.com/datos"})
    got = yaml.safe_load(f.read_text())["compliance"]
    assert got["source_notice"].startswith("Encontré") and "example.com" in got["data_policy_line"]


def test_quiet_site_reading_runs_without_model(monkeypatch):
    from sellbird import main
    calls = []

    class S:
        async def count_companies_needing_profile(self):
            return 3

    async def fake(state, limit, config):
        calls.append(limit)
        return 3, 12, "r"

    monkeypatch.setattr(main, "run_profile_stage", fake)
    asyncio.run(main._quiet_site_reading(S(), object()))
    assert calls == [50]


def test_quiet_site_reading_never_raises(monkeypatch):
    from sellbird import main

    class S:
        async def count_companies_needing_profile(self):
            raise RuntimeError("boom")

    asyncio.run(main._quiet_site_reading(S(), object()))


def test_log_patterns_cover_engine_messages():
    js = (Path(__file__).parent.parent / "sellbird" / "web" / "app.js").read_text(encoding="utf-8")
    block = js[js.index("const LOG_PATTERNS_ES"):js.index("function translateLogLine")]
    for key in ("Sellbird is online", "Database initialized", "Thinking with", "Quiet hours. Sleeping",
                "Cycle complete", "Decision: ", "Checking pipeline state"):
        pat = re.escape(key).replace("\\ ", " ")
        assert key.split(".")[0].split(":")[0] in block.replace("\\.", "."), key
    assert "AVISO" in js
