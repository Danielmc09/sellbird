"""Grade a company from real, sourced data only (SPEC 09).

The model never judges what "should" be done. It gets a numbered evidence
pack (what Apify, the site read, Brave and the email check found, each with
its source) and may only summarise and score that. Every reason must cite
evidence ids; the code rejects an answer that cites nothing, cites an id that
doesn't exist, or quotes a figure that is not in the cited evidence. What is
missing is listed as "no data", never filled in.
"""

from __future__ import annotations

import json
import logging
import re

from sellbird.untrusted import UNTRUSTED_RULE, fence

logger = logging.getLogger(__name__)

MAX_EVIDENCE = 40
MAX_REASONS = 6
NO_DATA = "sin datos"

_NUM = re.compile(r"\d[\d.,]*")


async def load_inputs(query_db, company_id: str) -> tuple[dict, list[dict], list[dict], list[dict]]:
    """The company, its people, its latest observations and its enrichment steps."""
    rows = await query_db("SELECT * FROM companies WHERE id = ?", (company_id,))
    if not rows:
        return {}, [], [], []
    prospects = await query_db(
        "SELECT first_name, last_name, title, email_status, source, status FROM prospects "
        "WHERE company_id = ? AND status != 'lost' LIMIT 20", (company_id,))
    observations = await query_db(
        "SELECT o.signal_code, o.value_text, o.value_num, o.evidence_url, o.collector, "
        "o.confidence, o.observed_at, COALESCE(s.label, o.signal_code) AS label "
        "FROM observations o LEFT JOIN signal_codes s ON s.code = o.signal_code "
        "WHERE o.company_id = ? ORDER BY o.observed_at DESC LIMIT 300", (company_id,))
    steps = await query_db(
        "SELECT tool, result, fields, created_at FROM enrichment_steps "
        "WHERE company_id = ? ORDER BY created_at", (company_id,))
    return rows[0], prospects, observations, steps


def build_evidence(company: dict, prospects: list[dict], observations: list[dict],
                   steps: list[dict]) -> list[dict]:
    """Numbered facts, each with its source. Only what is really stored."""
    items: list[dict] = []

    def add(field: str, value, source: str, when: str = "", confidence: float | None = None):
        value = " ".join(str(value if value is not None else "").split())
        if not value or len(items) >= MAX_EVIDENCE:
            return
        items.append({"id": f"E{len(items) + 1}", "field": field, "value": value[:200],
                      "source": (source or "sin fuente registrada")[:200],
                      "when": (when or "")[:10], "confidence": confidence})

    src = company.get("source_url") or company.get("source") or ""
    for field, key in (("Sector", "industry"), ("Ubicación", "location"), ("Teléfono", "phone"),
                       ("Descripción", "description"), ("Tamaño", "company_size")):
        add(field, company.get(key), src, company.get("created_at") or "")
    add("Sitio web", company.get("website") or company.get("domain"), src,
        company.get("created_at") or "")
    seen: set[tuple] = set()
    for o in observations:
        value = o.get("value_text") or (o.get("value_num") if o.get("value_num") is not None else "")
        key = (o.get("signal_code"), str(value))
        if key in seen:
            continue
        seen.add(key)
        add(o.get("label") or o.get("signal_code") or "Dato", value,
            o.get("evidence_url") or o.get("collector") or "", o.get("observed_at") or "",
            o.get("confidence"))
    for p in prospects:
        name = " ".join(x for x in (p.get("first_name"), p.get("last_name")) if x)
        if name or p.get("title"):
            add("Persona", f"{name} · {p.get('title') or 'sin cargo'} · correo {p.get('email_status') or 'sin verificar'}",
                p.get("source") or "", "")
    for s in steps:
        if s.get("result"):
            add("Paso de enriquecimiento", f"{s.get('tool')}: {s.get('result')}", s.get("tool") or "",
                s.get("created_at") or "")
    return items


def build_prompt(company: dict, evidence: list[dict], icp: dict) -> str:
    pack = "\n".join(
        f"[{e['id']}] {e['field']}: {e['value']} (fuente: {e['source']}"
        + (f", {e['when']}" if e["when"] else "") + ")" for e in evidence)
    return f"""You grade ONE company for a salesperson, using ONLY the numbered evidence below.
Rules, no exceptions:
- Use nothing but the evidence. Do not use general knowledge, assumptions, opinions or advice about what the company should do.
- Every reason must cite the evidence ids it rests on, e.g. ["E2","E5"].
- A figure or name may appear in a reason only if it is in the cited evidence.
- If something needed is not in the evidence, list it under "missing" as "{NO_DATA}: <what>". Never fill it in.
- The score (0-100) only measures how much the EVIDENCE matches this ideal customer: sector {icp.get('industries') or '-'}, decision-maker titles {icp.get('titles') or '-'}, place {icp.get('geography') or '-'}. Missing data lowers confidence, it is not guessed.
- Write every text in Spanish, short and plain.

{UNTRUSTED_RULE}

Company: {fence(company.get('name') or company.get('domain') or '', 'company name')}
Evidence:
{fence(pack, 'collected evidence')}

Return JSON: {{"score": 0-100, "reasons": [{{"text": "...", "sources": ["E1"]}}], "missing": ["{NO_DATA}: ..."]}}"""


def _numbers(text: str) -> set[str]:
    return {n.strip(".,") for n in _NUM.findall(text or "") if n.strip(".,")}


def validate(result, evidence: list[dict]) -> tuple[dict | None, str]:
    """(grade, "") when the answer rests on the evidence, else (None, why not)."""
    if not isinstance(result, dict):
        return None, "la respuesta no tenía el formato pedido"
    by_id = {e["id"]: e for e in evidence}
    try:
        score = int(result.get("score"))
    except (TypeError, ValueError):
        return None, "no trajo un puntaje válido"
    score = max(0, min(100, score))
    reasons_in = result.get("reasons")
    if not isinstance(reasons_in, list) or not reasons_in:
        return None, "no dio razones con fuente"
    reasons = []
    for r in reasons_in[:MAX_REASONS]:
        if not isinstance(r, dict):
            return None, "una razón no tenía el formato pedido"
        text = " ".join(str(r.get("text") or "").split())[:300]
        ids = r.get("sources")
        if not text or not isinstance(ids, list) or not ids:
            return None, "una razón no citó su fuente"
        ids = [str(i) for i in ids]
        if any(i not in by_id for i in ids):
            return None, "una razón citó una fuente que no existe"
        cited = " ".join(f"{by_id[i]['field']} {by_id[i]['value']}" for i in ids)
        if not _numbers(text) <= _numbers(cited):
            return None, "una razón usó una cifra que no está en la evidencia citada"
        reasons.append({"text": text, "sources": ids})
    missing = [" ".join(str(m).split())[:200] for m in (result.get("missing") or [])
               if isinstance(m, (str, int, float))][:10]
    return {"score": score, "reasons": reasons, "missing": missing}, ""


async def grade_company(brain, state, query_db, config, company_id: str) -> dict:
    """Grade one company and keep the result with the evidence it used."""
    company, prospects, observations, steps = await load_inputs(query_db, company_id)
    if not company:
        return {"ok": False, "company_id": company_id, "message": "empresa no encontrada"}
    evidence = build_evidence(company, prospects, observations, steps)
    if len(evidence) < 3:
        why = "Hay muy pocos datos reales para calificar. Primero enriquece la empresa."
        await state.add_company_grade(company_id, None, [], evidence, [], "sin_calificar", why, "")
        return {"ok": False, "company_id": company_id, "message": why}
    icp = config.icp.model_dump() if hasattr(config.icp, "model_dump") else dict(config.icp)
    prompt = build_prompt(company, evidence, icp)
    grade, why = None, "no hubo respuesta del modelo"
    for _ in range(2):  # one retry, then it stays ungraded
        try:
            result = await brain.think_json(prompt, session_id="sellbird-grade",
                                            agent="grader", task="grade_company")
        except Exception as e:  # an outage must not break the batch
            logger.warning("Grading errored for %s: %s", company_id, e)
            result = None
        if result is not None:
            grade, why = validate(result, evidence)
        if grade:
            break
    model = getattr(getattr(brain, "config", None), "model", "") or ""
    if not grade:
        msg = f"No se calificó: {why}."
        await state.add_company_grade(company_id, None, [], evidence, [], "sin_calificar", msg, model)
        return {"ok": False, "company_id": company_id, "message": msg}
    await state.add_company_grade(company_id, grade["score"], grade["reasons"], evidence,
                                  grade["missing"], "ok", "", model)
    return {"ok": True, "company_id": company_id, **grade}


def grade_view(row: dict | None) -> dict | None:
    """A stored grade as the panel shows it."""
    if not row:
        return None
    def load(key):
        try:
            return json.loads(row.get(key) or "[]")
        except ValueError:
            return []
    return {"score": row.get("score"), "status": row.get("status"), "note": row.get("note") or "",
            "reasons": load("reasons_json"), "missing": load("missing_json"),
            "evidence": load("evidence_json"), "model": row.get("model") or "",
            "created_at": row.get("created_at") or ""}
