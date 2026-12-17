"""The CSV register reads in Spanish when the panel is in Spanish, and the counters agree."""

import csv
import io
from pathlib import Path

from sellbird.register import COLUMNS, to_csv


ROW = {
    "company": "EmpresaA", "website": "", "sector": "", "area": "", "fit": 40,
    "why_selected": "Found via apify; sector: inmobiliaria · verified email", "status": "Not processed yet",
    "why_not_contacted": "Website could not be read (no connection or the site did not answer). Press Enrich to try again.",
    "contacts": "Ana Rojas (Propietaria): ana@x.co [guess]", "phone": "", "phone_type": "LANDLINE",
    "whatsapp": "", "site_emails": "", "instagram": "", "whatsapp_button": "yes", "contact_form": "", "hiring": "",
    "completeness": 25, "found_via": "", "first_found": "2026-12-15",
}


def _read(text):
    return list(csv.reader(io.StringIO(text)))


def test_spanish_csv_has_spanish_headers_and_sentences():
    head, row = _read(to_csv([ROW], "es"))
    assert head[0] == "empresa" and "por_que_no_se_contacto" in head and len(head) == len(COLUMNS)
    got = dict(zip(head, row))
    assert got["estado"] == "Sin procesar aún"
    assert got["por_que_no_se_contacto"].startswith("No se pudo leer el sitio web")
    assert got["por_que_se_eligio"] == "Encontrada vía apify; sector: inmobiliaria · correo verificado"
    assert got["tipo_de_telefono"] == "fijo" and got["boton_de_whatsapp"] == "sí"
    assert "[adivinado]" in got["contactos"] and "Ana Rojas (Propietaria)" in got["contactos"]


def test_english_csv_is_unchanged():
    head, row = _read(to_csv([ROW]))
    assert head == COLUMNS and row[COLUMNS.index("status")] == "Not processed yet"


def test_companies_banner_counts_what_the_enrich_button_counts():
    js = Path("sellbird/web/app.js").read_text()
    assert "c.complete === false" in js
    assert "' <small>' + Math.round(100 * p[1] / all)" in js
