"""Suggest how to fill a person's card, from collected data only.

Same rule as the grade (SPEC 09): the model gets a numbered evidence pack, each fact
with its source, and may only propose from it. Every proposal cites evidence ids; the
code drops a proposal that cites nothing, cites an id that doesn't exist, quotes a
figure that isn't in the cited evidence, or is not one of the allowed values. What is
missing is "sin datos". Nothing is saved or sent here: the panel shows the proposals
and a person applies each one.
"""

from __future__ import annotations

import json
import logging

from sellbird import interviews, wa_manual
from sellbird.examples import real
from sellbird.grading import NO_DATA, _hint, _numbers, build_evidence, load_inputs
from sellbird.untrusted import UNTRUSTED_RULE, fence

logger = logging.getLogger(__name__)

# A booked meeting goes through its own step (it stops follow-ups), so it is never proposed.
STAGES_ALLOWED = ("new", "talking", "proposal", "won", "lost")
MAX_EVIDENCE = 60
FIELDS = ("stage", "next_step", "notes", "avatar", "channel", "whatsapp")


def avatar_options(config) -> list[dict]:
    """Avatars a person defined (with a name or description). Without them, none is proposed."""
    cfg = getattr(config, "interviews", None)
    return [{"id": a.id, "text": " ".join(f"{a.name} {a.description}".split())}
            for a in (getattr(cfg, "avatars", None) or []) if (a.name or a.description).strip()]


def build_person_evidence(config, record: dict, company_items: list[dict]) -> list[dict]:
    """The company's evidence plus what is stored about this person, numbered and sourced."""
    items = list(company_items)

    def add(field: str, value, source: str, when: str = ""):
        value = " ".join(str(value if value is not None else "").split())
        if not value or len(items) >= MAX_EVIDENCE:
            return
        items.append({"id": f"E{len(items) + 1}", "field": field, "value": value[:240],
                      "source": source[:120], "when": (when or "")[:10], "confidence": None})

    p = record["person"]
    add("Etapa actual", p.get("stage") or "new", "Sellbird")
    add("Próximo paso guardado", p.get("next_step"), "ficha")
    add("Notas guardadas", p.get("deal_notes"), "ficha")
    add("Cargo", p.get("title"), p.get("source") or "ficha")
    add("Correo", f"{p.get('email_status') or 'sin verificar'}" if p.get("email") else "", "verificación de correo")
    add("Teléfono", "tiene un teléfono registrado" if p.get("phone") else "", "ficha")
    add("Referido por", p.get("referred_by"), "ficha")
    for e in record.get("emails", [])[-6:]:
        add("Correo escrito", f"paso {e.get('step')}, estado {e.get('status')}", "bandeja de salida",
            e.get("sent_at") or e.get("created_at") or "")
    for c in record.get("conversations", [])[-3:]:
        add("Respuesta recibida", f"intención: {c.get('intent') or 'sin clasificar'}", "conversación",
            c.get("updated_at") or "")
        for m in (c.get("thread") or [])[-3:]:
            if isinstance(m, dict) and m.get("sender", m.get("role")) == "prospect":
                add("Lo que respondió", str(m.get("content") or "")[:200], "conversación", m.get("timestamp") or "")
    for c in record.get("contact_log", [])[:6]:
        add("Contacto anotado", f"{c.get('channel')} · {c.get('outcome')}" + (f" · {c['note']}" if c.get("note") else ""),
            "registro de contactos", c.get("created_at") or "")
    for m in record.get("meetings", [])[:2]:
        add("Reunión", m.get("starts_at") or "agendada", "reuniones", m.get("created_at") or "")
    add("Quien escribe", f"{config.persona.name} ({config.persona.company})", "Configuración")
    desc = real(config.product.description)
    if desc:
        add("Qué vendes", desc, "Configuración")
    return items


def build_prompt(person_name: str, evidence: list[dict], avatars: list[dict], formality: str,
                 can_whatsapp: bool, current_stage: str) -> str:
    pack = "\n".join(
        f"[{e['id']}] {e['field']}: {e['value']} (fuente: {e['source']}" + (f", {e['when']}" if e["when"] else "") + ")"
        for e in evidence)
    av = "; ".join(f"{a['id']} = {a['text']}" for a in avatars) or "none defined: set avatar to null"
    return f"""You propose how to fill in the card of ONE sales contact, using ONLY the numbered evidence below.
Rules, no exceptions:
- Use nothing but the evidence. No general knowledge, no guesses, no invented names, figures, places or facts.
- Every proposal cites the evidence ids it rests on, e.g. ["E2","E5"]. A figure may appear only if it is in the cited evidence.
- When the evidence is not enough for a field, set that field to null. Never fill it in.
- stage: one of {', '.join(STAGES_ALLOWED)} (now: {current_stage}). Propose a change only if the evidence shows it (for example "talking" only if they replied). Otherwise null.
- next_step: one short concrete action for the salesperson (max 120 characters).
- notes: 1-2 short sentences summarising what is known about this person for the salesperson (max 300 characters).
- avatar: one of: {av}. Only if the evidence clearly matches one of those descriptions, else null.
- channel: where the salesperson should contact them next, one of: {', '.join(interviews.CHANNELS)}.
- whatsapp: {"a first WhatsApp message, Colombian Spanish, max 450 characters, treat them with " + formality + ", greet by first name if known, say who writes and why, one question, no links, no prices, no promises" if can_whatsapp else "null (WhatsApp is not possible for this person)"}.
- Write every text in Spanish, short and plain.

{UNTRUSTED_RULE}

Person: {fence(person_name, 'person name')}
Evidence:
{fence(pack, 'collected evidence')}

Return JSON: {{"stage": {{"value": "...", "sources": ["E1"]}} or null, "next_step": {{"text": "...", "sources": ["E1"]}} or null,
"notes": {{"text": "...", "sources": ["E1"]}} or null, "avatar": {{"value": "A1", "sources": ["E1"]}} or null,
"channel": {{"value": "...", "sources": ["E1"]}} or null, "whatsapp": {{"text": "...", "sources": ["E1"]}} or null}}"""


def _cited(item, by_id: dict) -> tuple[list[str], str] | None:
    """The valid evidence ids of a proposal and the text they cover, or None."""
    if not isinstance(item, dict):
        return None
    ids = item.get("sources")
    if not isinstance(ids, list) or not ids or any(str(i) not in by_id for i in ids):
        return None
    ids = [str(i) for i in ids]
    return ids, " ".join(f"{by_id[i]['field']} {by_id[i]['value']}" for i in ids)


def validate(result, evidence: list[dict], *, avatars: list[dict], current_stage: str,
             can_whatsapp: bool, stop_line: str) -> dict:
    """Per field: a checked proposal ``{value, sources}`` or ``{"empty": reason}``."""
    by_id = {e["id"]: e for e in evidence}
    result = result if isinstance(result, dict) else {}
    out: dict[str, dict] = {}
    allowed_avatars = {a["id"] for a in avatars}
    for field in FIELDS:
        if field == "avatar" and not avatars:
            continue  # nothing defined to choose from: the field is left out
        item = result.get(field)
        empty = {"empty": f"{NO_DATA}: no hay datos suficientes"}
        if field == "whatsapp" and not can_whatsapp:
            out[field] = {"empty": f"{NO_DATA}: no se puede escribir por WhatsApp a esta persona"}
            continue
        cited = _cited(item, by_id)
        if cited is None:
            out[field] = empty
            continue
        ids, cited_text = cited
        raw = item.get("value") if field in ("stage", "avatar", "channel") else item.get("text")
        value = " ".join(str(raw or "").split())
        if not value:
            out[field] = empty
            continue
        if field == "stage" and (value not in STAGES_ALLOWED or value == current_stage):
            out[field] = {"empty": "sin cambios: la etapa actual ya es la que muestran los datos"}
            continue
        if field == "avatar" and value not in allowed_avatars:
            out[field] = empty
            continue
        if field == "channel" and value not in interviews.CHANNELS:
            out[field] = empty
            continue
        if field in ("next_step", "notes", "whatsapp"):
            value = value[:{"next_step": 120, "notes": 300, "whatsapp": 450}[field]]
            if not _numbers(value) <= _numbers(cited_text):
                out[field] = {"empty": f"{NO_DATA}: la propuesta usaba una cifra que no está en los datos"}
                continue
            if field == "whatsapp":
                if "http" in value.lower() or "www." in value.lower():
                    out[field] = empty
                    continue
                if "no vuelvo" not in value.lower():
                    value = f"{value} {stop_line}"[:wa_manual.MAX_DRAFT]
        out[field] = {"value": value, "sources": ids}
    return out


async def suggest_for_person(brain, state, query_db, config, prospect_id: str) -> dict:
    """Propose values for one person's card. Stores nothing."""
    record = await state.person_record(prospect_id)
    if record is None:
        return {"ok": False, "status": 404, "message": "No se encontró a la persona."}
    person = record["person"]
    company, prospects, observations, steps = ({}, [], [], [])
    if person.get("company_id"):
        company, prospects, observations, steps = await load_inputs(query_db, person["company_id"])
    evidence = build_person_evidence(config, record, build_evidence(company, prospects, observations, steps)
                                     if company else [])
    if len(evidence) < 4:
        return {"ok": False, "status": 200,
                "message": "Hay muy pocos datos reales para proponer algo. Primero enriquece la empresa."}
    prepared = await wa_manual.prepare(state, config, prospect_id)
    can_whatsapp = bool(prepared and prepared["number"] and not prepared["blocked"] and real(config.product.description))
    formality = (config.writer.formality or "usted").lower()
    stop_line = wa_manual._GREETING.get(formality, wa_manual._GREETING["usted"])[1]
    avatars = avatar_options(config)
    name = " ".join(x for x in (person.get("first_name"), person.get("last_name")) if x) or person.get("email") or ""
    prompt = build_prompt(name, evidence, avatars, "tú" if formality == "tu" else "vos" if formality == "vos" else "usted",
                          can_whatsapp, person.get("stage") or "new")
    result, outage = None, ""
    for _ in range(2):
        outage = ""
        try:
            result = await brain.think_json(prompt, session_id="sellbird-suggest", agent="grader",
                                            task="suggest_person_card")
        except Exception as e:  # the panel must say why, not break
            logger.warning("Suggest errored for %s: %s", prospect_id, e)
            result, outage = None, f"error al llamar al modelo ({type(e).__name__})"
        if result is None and not outage:
            if getattr(brain, "last_reply_empty", True):
                outage = (getattr(brain, "last_failure", "") or getattr(brain, "paused_reason", "")
                          or "el modelo no devolvió texto")
            else:
                outage = "el modelo respondió algo que no era JSON válido"
        if result is not None or "sesión" in outage:
            break
    if result is None:
        return {"ok": False, "status": 502, "model_error": True,
                "message": f"El modelo no respondió ({outage}). {_hint(outage)}"}
    fields = validate(result, evidence, avatars=avatars, current_stage=person.get("stage") or "new",
                      can_whatsapp=can_whatsapp, stop_line=stop_line)
    used = {i for f in fields.values() for i in f.get("sources", [])}
    return {"ok": True, "fields": fields, "evidence": [e for e in evidence if e["id"] in used]}
