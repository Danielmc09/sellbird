"""Spanish sites (LATAM): the owner is found on a team page, in a sentence and
through the menu, with titles in Spanish. Fictional businesses only."""

import pytest

from sellbird.collectors import people as P
from tests.test_scout_decision_maker import FakeState, site_scout, no_network  # noqa: F401

TEAM_ES = """<html lang="es"><body><nav>
<a href="/quienes-somos">Quiénes somos</a><a href="/nuestro-equipo">Nuestro equipo</a><a href="/contacto">Contacto</a></nav>
<h3>Carlos Gómez</h3><p>Gerente general</p>
<h3>Ana María Rojas</h3><p>Directora comercial</p>
<h3>Luis Pérez</h3><p>Propietario</p></body></html>"""
TEAM_EN = TEAM_ES.replace("Gerente general", "General Manager").replace("Directora comercial", "Sales Director") \
    .replace("Propietario", "Owner")


def _names(people):
    return [(p["first_name"], p["last_name"], p["title"]) for p in people]


def test_team_page_in_spanish_finds_people_like_the_english_one():
    es = P.find_people([("https://empresaa.example.com/equipo", TEAM_ES)], "empresaa.example.com", "EmpresaA")
    en = P.find_people([("https://empresaa.example.com/team", TEAM_EN)], "empresaa.example.com", "EmpresaA")
    assert len(es) == len(en) == 3
    assert es[0]["first_name"] == "Luis" and es[0]["owner"]       # the owner ranks first


@pytest.mark.parametrize("text,first,last,title", [
    ("La inmobiliaria fue fundada por Carlos Gómez Pérez en 2005.", "Carlos", "Gómez Pérez", "Fundador"),
    ("EmpresaB es de propiedad de Ana Rojas.", "Ana", "Rojas", "Propietario"),
    ("Conoce a su propietaria, Ana Rojas, y a su equipo.", "Ana", "Rojas", "Propietaria"),
    ("Luis Soto, gerente general de EmpresaB, te atenderá.", "Luis", "Soto", "Gerente general"),
    ("Marta Díaz fundó la empresa en 1999.", "Marta", "Díaz", "Fundador"),
    ("Dirigida por Jorge Vargas desde 2010.", "Jorge", "Vargas", "Gerente"),
])
def test_spanish_sentences_name_the_owner(text, first, last, title):
    found = P.people_from_prose(f"<p>{text}</p>", "empresab.example.com", "EmpresaB")
    assert (first, last, title) in _names(found)


def test_menu_links_in_spanish_are_followed():
    links = P.menu_links(TEAM_ES, "https://empresaa.example.com/")
    assert any("quienes-somos" in u for u in links) and any("nuestro-equipo" in u for u in links)
    assert any("contacto" in u for u in links)


def test_spanish_titles_are_owner_titles():
    for t in ("Propietario", "Dueña", "Fundadora", "Representante legal", "Gerente general", "Socio fundador"):
        assert P.is_owner_title(t), t
    for t in ("Subgerente", "Asistente del gerente", "Ex propietario", "Auxiliar administrativo", "Vicepresidente"):
        assert not P.is_owner_title(t), t
    assert P.owner_rank("Propietario") > P.owner_rank("Gerente general") > P.owner_rank("Gerente") > P.owner_rank("Asesor")


def test_spanish_titles_match_the_market_icp():
    icp = ["Gerente", "Propietario", "Dueño", "Fundador", "Representante legal"]
    assert P.title_matches("Gerente general", icp)
    assert P.title_matches("Propietaria", icp) and P.title_matches("Dueña", icp)
    assert P.title_matches("Fundadora", icp)
    assert not P.title_matches("Asistente administrativa", icp)


def test_two_surnames_are_kept_and_one_given_name_pair_is_not_a_surname():
    assert P.split_person_name("Carlos Gómez Pérez") == ("Carlos", "Gómez Pérez")
    assert P.split_person_name("Ana María Rojas") == ("Ana", "Rojas")
    assert P.split_person_name("Maren Hollis Pryor") == ("Maren", "Pryor")   # English middle name, as before


@pytest.mark.asyncio
async def test_scout_finds_the_owner_of_a_spanish_site_end_to_end(no_network):
    async def verified(first, last, domain, **kw):
        return f"{first.lower()}@{domain}", "guess"
    pages = {"https://empresaa.example.com": TEAM_ES.replace("<h3>Carlos", "<h3>Carlos"),
             "https://empresaa.example.com/nuestro-equipo": TEAM_ES}
    scout = site_scout(pages, titles=["Gerente", "Propietario", "Dueño", "Fundador"])
    scout._resolve_email = verified
    contacts = await scout._contacts_from_company("c1", "empresaa.example.com", "EmpresaA", "inmobiliaria")
    assert {c.first_name for c in contacts} >= {"Luis"}
    assert contacts[0].title == "Propietario"


@pytest.mark.asyncio
async def test_spanish_site_without_menu_tries_the_spanish_paths(no_network):
    page = '<html lang="es"><body><p>Bienvenidos a EmpresaB</p></body></html>'
    pages = {"https://empresab.example.com": page,
             "https://empresab.example.com/equipo": "<h3>Marta Díaz</h3><p>Propietaria</p>"}
    scout = site_scout(pages, titles=["Propietario"])
    site = await scout._read_site("empresab.example.com")
    assert any(u.endswith("/equipo") for u, _ in site["pages"])
