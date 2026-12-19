"""Recorrido de captura en español, de punta a punta, con empresas ficticias.

EmpresaA (sitio con página de equipo en español), EmpresaB (el dueño solo aparece
en una frase) y EmpresaC (sin sitio web, solo Brave). Base de datos real, sitios y
buscador simulados: nada sale a internet. Prueba la cadena completa: encontrar
al dueño, armar el correo (tildes, dos apellidos), guardar a la persona y contar.
"""

import asyncio
from types import SimpleNamespace

import pytest

import sellbird.integrations.email_finder as ef
from sellbird.agents.scout import Scout
from sellbird.collectors import brave
from sellbird.config import EnvConfig, load_config
from sellbird.models.company import Company
from sellbird.state import StateManager
from tests.test_scout_decision_maker import no_network  # noqa: F401  (fixture)

HOME_A = """<html lang="es"><head><title>EmpresaA Inmobiliaria</title></head><body>
<nav><a href="/quienes-somos">Quiénes somos</a> <a href="/nuestro-equipo">Nuestro equipo</a> <a href="/contacto">Contacto</a></nav>
<p>Vendemos y arrendamos propiedades en Bogotá.</p></body></html>"""
TEAM_A = """<html lang="es"><body>
<h3>José Gómez Pérez</h3><p>Gerente general</p>
<h3>Ángela Muñoz</h3><p>Directora comercial</p></body></html>"""
HOME_B = """<html lang="es"><head><title>EmpresaB Propiedades</title></head><body>
<p>EmpresaB nació en Medellín y fue fundada por María Fernanda Ruiz en 2008. Hoy atendemos toda Antioquia.</p></body></html>"""


def _scout(state, pages):
    config = load_config()
    config.icp.titles = ["Gerente", "Propietario", "Dueño", "Fundador", "Representante legal"]
    config.icp.industries = ["inmobiliaria"]
    config.brave.enabled = True
    scout = Scout(brain=None, state=state, config=config, env=EnvConfig(brave_api_key="fake-key"))
    scout._seen_prospect_keys, scout._seen_domains = set(), set()
    scout._site_reads, scout._site_evidence, scout._own_domains = {}, {}, {}
    scout._challenged = set()

    async def fetch(url, **kw):
        page = pages.get(url)
        return None if page is None else SimpleNamespace(text=page, url=url, status_code=200)
    scout._fetch = fetch
    return scout


@pytest.mark.asyncio
async def test_spanish_capture_end_to_end(tmp_path, monkeypatch, no_network):
    state = StateManager(str(tmp_path / "t.db"))
    await state.init_db()
    a = await state.add_company(Company(name="EmpresaA", domain="empresaa.example.com", source="apify",
                                        location="Bogotá, Colombia"))
    b = await state.add_company(Company(name="EmpresaB", domain="empresab.example.com", source="apify",
                                        location="Medellín, Colombia"))
    c = await state.add_company(Company(name="EmpresaC", domain="", website="", source="apify",
                                        location="Cali, Colombia"))
    pages = {"https://empresaa.example.com": HOME_A, "https://empresaa.example.com/nuestro-equipo": TEAM_A,
             "https://empresab.example.com": HOME_B}

    async def fake_search(key, query, country="", language="es"):
        assert "EmpresaC" in query
        return [{"title": "EmpresaC SAS - Registro mercantil", "url": "https://registro.example.com/c",
                 "description": "EmpresaC SAS. Representante legal: CARLOS GOMEZ PEREZ. Cali."}]
    monkeypatch.setattr(brave, "search", fake_search)

    scout = _scout(state, pages)
    assert await state.count_companies_needing_prospects(include_no_domain=True) == 3
    for _ in range(2):                   # a second press finds nothing new and does not repeat anyone
        await scout._prospect_via_known_companies()

    people = {}
    for cid in (a, b, c):
        for p in await state.get_contacts_for_company(cid):
            people[(p.first_name, p.last_name)] = p
    # EmpresaA: the manager, with accents folded in the address and the first surname only.
    jose = people[("José", "Gómez Pérez")]
    assert jose.title == "Gerente general" and jose.email == "jose.gomez@empresaa.example.com"
    # EmpresaB: found in a sentence on the home page.
    maria = people[("María", "Ruiz")]
    assert maria.title == "Fundador" and maria.email == "maria.ruiz@empresab.example.com"
    # EmpresaC: no website, found by name, no email.
    carlos = people[("Carlos", "Gomez Perez")]
    assert carlos.email == "" and carlos.source == "brave_search"
    # The directora comercial does not match the ICP titles (Gerente/Propietario...), so she is not a lead.
    assert ("Ángela", "Muñoz") not in people
    # Nobody is left "to search", counted the same way the search counts.
    assert await state.count_companies_needing_prospects(include_no_domain=True) == 0
