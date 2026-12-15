"""Brave looks for the owner of a business that has no website, and never
mistakes the business's own name for a person. Fictional data only."""

import asyncio

from sellbird.agents.scout import Scout
from sellbird.collectors import brave
from sellbird.config import EnvConfig, SellbirdConfig, load_config
from sellbird.models.company import Company
from sellbird.state import StateManager


def _res(desc, title="EmpresaB SAS - Registro"):
    return {"title": title, "description": desc, "url": "https://registro.example.com/empresab"}


def test_two_surnames_from_a_registry_name_are_both_kept():
    found = brave.people_from_results(
        [_res("EmpresaB SAS. Representante legal: CARLOS GOMEZ PEREZ. Bogotá.")], "", "EmpresaB")
    assert found[0]["first_name"] == "Carlos" and found[0]["last_name"] == "Gomez Perez"


def test_compound_given_name_keeps_one_surname():
    found = brave.people_from_results(
        [_res("EmpresaB SAS. Representante legal: ANA MARIA ROJAS. Bogotá.")], "", "EmpresaB")
    assert (found[0]["first_name"], found[0]["last_name"]) == ("Ana", "Rojas")


def test_the_business_name_is_not_a_person():
    found = brave.people_from_results(
        [_res("Inmobiliaria Andina SAS - Representante legal: Luis Soto Mora. Inmobiliaria Andina SAS - Gerente")],
        "", "Inmobiliaria Andina")
    assert [(p["first_name"], p["last_name"]) for p in found] == [("Luis", "Soto Mora")]
    assert not any(p["first_name"] in ("Inmobiliaria", "Andina") for p in found)


def test_a_business_without_a_website_is_searched_and_the_person_has_no_email(tmp_path, monkeypatch):
    async def go():
        state = StateManager(str(tmp_path / "t.db"))
        await state.init_db()
        company = Company(name="EmpresaB", domain="", website="", source="apify", location="Bogotá, Colombia")
        cid = await state.add_company(company)
        config = load_config()
        config.brave.enabled = True
        config.icp.titles = ["Gerente", "Propietario", "Representante legal"]
        env = EnvConfig(brave_api_key="fake-key")

        async def fake_search(key, query, country="", language="es"):
            assert "EmpresaB" in query
            return [_res("EmpresaB SAS. Representante legal: Marta Díaz Ruiz. Bogotá.")]
        monkeypatch.setattr(brave, "search", fake_search)
        scout = Scout(brain=None, state=state, config=config, env=env)
        scout._seen_prospect_keys, scout._seen_domains = set(), set()
        assert await state.count_companies_needing_prospects() == 0            # no website, no Brave: not counted
        assert await state.count_companies_needing_prospects(include_no_domain=True) == 1
        added = await scout._prospect_via_known_companies()
        people = await state.get_contacts_for_company(cid)
        return added, people, await state.count_companies_needing_prospects(include_no_domain=True)
    added, people, left = asyncio.run(go())
    assert added == 1 and left == 0
    assert (people[0].first_name, people[0].last_name, people[0].email) == ("Marta", "Díaz Ruiz", "")
