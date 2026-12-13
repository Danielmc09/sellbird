"""Objection defaults are Spanish (Colombia); what a person saved is never touched."""

import re
from pathlib import Path

import yaml

from sellbird.config import DEFAULT_OBJECTIONS_ES, LEGACY_OBJECTIONS, ProductConfig

ROOT = Path(__file__).resolve().parent.parent


def _product(objections):
    return ProductConfig(name="Producto Ejemplo", description="d", pricing="p",
                         key_benefits=["b"], objection_responses=objections)


def test_template_ships_spanish_objections():
    data = yaml.safe_load((ROOT / "sellbird.yaml").read_text(encoding="utf-8"))
    assert data["product"]["objection_responses"] == DEFAULT_OBJECTIONS_ES
    keys = set(DEFAULT_OBJECTIONS_ES)
    assert {"es muy caro", "ya tengo una solución", "no me interesa", "no tengo tiempo", "mándame información"} <= keys


def test_defaults_promise_nothing_invented():
    text = " ".join(DEFAULT_OBJECTIONS_ES.values()).lower()
    assert "roi" not in text and not re.search(r"\b30 días\b", text) and "garantiz" not in text


def test_untouched_english_defaults_read_as_spanish():
    assert _product(dict(LEGACY_OBJECTIONS)).objection_responses == DEFAULT_OBJECTIONS_ES


def test_what_the_user_saved_is_kept():
    mine = {"too expensive": "Consider the ROI"}
    assert _product(mine).objection_responses == mine
    edited = dict(LEGACY_OBJECTIONS, **{"not interested": "Mi propia respuesta"})
    assert _product(edited).objection_responses == edited
    assert _product({}).objection_responses == {}


def test_company_screen_marks_examples_and_saved():
    js = (ROOT / "sellbird/web/app.js").read_text(encoding="utf-8")
    for needle in ('placeholder="Example: 100 Example Street', 'placeholder="Example: https://cal.example.com',
                   "coChip('co-c-address'", "coChip('co-o-booking'", "coSectionChip('objections'"):
        assert needle in js
    es = (ROOT / "sellbird/web/i18n-es-4.js").read_text(encoding="utf-8")
    for needle in ('"Saved": "Guardado"', '"Missing": "Falta"', '"Not saved yet": "Sin guardar"'):
        assert needle in es
