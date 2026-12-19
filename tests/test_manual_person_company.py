"""A person added by hand is tied to their company, so they show in Empresas."""

import asyncio

from sellbird import interviews
from sellbird.config import load_config
from sellbird.models.company import Company
from sellbird.state import StateManager


def _run(tmp_path, coro_fn):
    async def go():
        st = StateManager(str(tmp_path / "t.db"))
        await st.init_db()
        return st, await coro_fn(st)
    return asyncio.run(go())


def test_a_known_company_is_linked_by_email_domain(tmp_path):
    async def go(st):
        cid = await st.add_company(Company(name="EmpresaA", domain="empresaa.example.com", source="apify"))
        res = await interviews.add_contact(st, load_config(), name="Ana Rojas", company="Empresa A S.A.S.",
                                           email="ana@empresaa.example.com")
        return cid, res
    st, (cid, res) = _run(tmp_path, go)
    person = asyncio.run(st.get_prospect_by_email("ana@empresaa.example.com"))
    assert res["success"] and person.company_id == cid


def test_a_company_with_the_same_name_is_reused_and_a_new_one_is_created(tmp_path):
    async def go(st):
        cid = await st.add_company(Company(name="Inmobiliaria Ejemplo", domain="", source="apify"))
        a = await interviews.add_contact(st, load_config(), name="Luis Soto", company="inmobiliaria ejemplo", phone="3001234567")
        b = await interviews.add_contact(st, load_config(), name="Marta Díaz", company="EmpresaB", email="marta@gmail.com")
        return cid, a, b
    st, (cid, a, b) = _run(tmp_path, go)
    async def look():
        async with st._connect() as db:
            rows = await (await db.execute("SELECT id, company_id FROM prospects")).fetchall()
            cos = await (await db.execute("SELECT id, name, domain, source FROM companies")).fetchall()
        return rows, cos
    rows, cos = asyncio.run(look())
    by_pid = dict(rows)
    assert by_pid[a["prospect_id"]] == cid                       # same name, no second company
    new = next(c for c in cos if c[1] == "EmpresaB")
    assert by_pid[b["prospect_id"]] == new[0] and new[2] == "" and new[3] == "manual"   # gmail is not a company domain


def test_refusals_are_in_spanish(tmp_path):
    async def go(st):
        a = await interviews.add_contact(st, load_config(), name="", email="a@b.co")
        b = await interviews.add_contact(st, load_config(), name="Ana")
        return a, b
    _, (a, b) = _run(tmp_path, go)
    assert a["message"] == "Falta el nombre de la persona."
    assert b["message"].startswith("Falta un correo")
