"""The company register in Spanish, for the CSV a Spanish-language panel exports.

The register is built in English (the dashboard translates it on screen); the CSV is
read outside the panel, so its headers and the sentences in it are translated here.
Text from websites (company names, titles, e-mails) is left as found.
"""

from __future__ import annotations

import re

HEADERS = {
    "company": "empresa", "website": "sitio_web", "sector": "sector", "area": "zona", "fit": "encaje",
    "why_selected": "por_que_se_eligio", "status": "estado", "why_not_contacted": "por_que_no_se_contacto",
    "contacts": "contactos", "phone": "telefono", "phone_type": "tipo_de_telefono", "whatsapp": "whatsapp",
    "site_emails": "correos_del_sitio", "instagram": "instagram", "whatsapp_button": "boton_de_whatsapp",
    "contact_form": "formulario_de_contacto", "hiring": "contratando", "completeness": "completitud",
    "found_via": "encontrada_en", "first_found": "primera_vez",
}

WORDS = {
    "Not processed yet": "Sin procesar aún", "Not contacted": "Sin contactar", "Ready": "Lista",
    "Draft waiting": "Borrador esperando", "Approved": "Aprobada", "Emailed": "Correo enviado",
    "Replied": "Respondió", "Queued": "En cola", "Excluded": "Excluida", "Opted out": "No quiere correos",
    "LANDLINE": "fijo", "MOBILE": "móvil", "INVALID": "inválido", "yes": "sí", "no": "no",
    "Website could not be read (no connection or the site did not answer). Press Enrich to try again.":
        "No se pudo leer el sitio web (sin conexión o el sitio no respondió). Pulsa Enriquecer para intentarlo de nuevo.",
    "Website read, but no named person or usable email on it.":
        "Se leyó el sitio, pero no tiene una persona con nombre ni un correo utilizable.",
    "Website read; Sellbird hasn't looked for contacts here yet. Turn the engine on (Set up, Engine, Start) and it will.":
        "Se leyó el sitio; aún no se han buscado contactos aquí. Enciende el motor (Configuración, Motor, Iniciar) y lo hará.",
    "Found by search; website not read yet": "Encontrada en una búsqueda; el sitio aún no se ha leído",
    "On your do-not-contact list": "Está en tu lista de no contactar",
    "Every contact here is on your do-not-contact list": "Todos los contactos están en tu lista de no contactar",
    "A contact here asked not to be emailed": "Un contacto pidió que no le escribieran",
    "Email written, waiting for your review in the Outbox": "Correo escrito, esperando tu revisión en la bandeja de salida",
    "Deliverable email found; Sellbird will write to it on a coming cycle":
        "Se encontró un correo entregable; se le escribirá en un próximo ciclo",
    "Drafts were rejected or blocked before sending": "Los borradores se rechazaron o se bloquearon antes de enviarse",
    "Staged for a campaign": "Preparada para una campaña",
    "Contacts found were not relevant (e.g. not a factory, wrong person)":
        "Los contactos encontrados no eran relevantes (p. ej. no es el negocio buscado o es otra persona)",
    "Only a risky (catch-all) email, which your rules don't send to. Try phone, LinkedIn or the cold-email domain later.":
        "Solo hay un correo riesgoso (acepta todo), al que tus reglas no envían. Prueba por teléfono, LinkedIn o más adelante.",
    "Sellbird couldn't write a draft after several tries; see the log, and fix the cause to retry":
        "No se pudo escribir un borrador tras varios intentos; revisa el registro y corrige la causa para reintentar",
    "General inbox": "Buzón general", "no email": "sin correo", "unchecked": "sin verificar",
    "verified": "verificado", "risky": "riesgoso", "guess": "adivinado", "invalid": "inválido",
    "sector": "sector", "verified email": "correo verificado", "risky email": "correo riesgoso",
    "guessed email": "correo adivinado", "general inbox only": "solo buzón general",
    "named contact (not a target title)": "contacto con nombre (cargo fuera del objetivo)",
    "WhatsApp-capable mobile number": "móvil con WhatsApp", "contact form": "formulario de contacto",
    "contact form only": "solo formulario de contacto", "landline": "fijo", "landline only": "solo fijo",
    "no way to reach yet": "aún sin forma de contacto", "careers page, no matching role":
        "página de empleo, sin cargo coincidente",
}

_TAIL = {
    " Contact form available.": " Hay formulario de contacto.",
    " WhatsApp number on file: you can write to them from their page.":
        " Hay un WhatsApp guardado: puedes escribirles desde su ficha.",
}

PATTERNS = [
    (re.compile(r"^Found via (.+)$"), lambda m: "Encontrada vía " + m[1]),
    (re.compile(r"^decision maker: (.+)$"), lambda m: "decisor: " + m[1]),
    (re.compile(r"^hiring: (.+)$"), lambda m: "contratando: " + m[1]),
    (re.compile(r"^sector: (.+)$"), lambda m: "sector: " + m[1]),
    (re.compile(r"^Approved by you; first send due (.+)$"), lambda m: "Aprobado por ti; primer envío previsto el " + m[1]),
    (re.compile(r"^Approved by you$"), lambda m: "Aprobado por ti"),
    (re.compile(r"^Found (.+), but no valid email \(address guessed or rejected by the verifier\)\. "
                r"Try phone, LinkedIn or a contact database\.$"),
     lambda m: "Se encontró " + m[1] + ", pero sin correo válido (dirección adivinada o rechazada por el "
               "verificador). Prueba por teléfono, LinkedIn o una base de contactos."),
]


def _one(text: str) -> str:
    text = text.strip()
    if text in WORDS:
        return WORDS[text]
    for rx, fn in PATTERNS:
        m = rx.match(text)
        if m:
            return fn(m)
    return text


def tr(text: str) -> str:
    """One cell of free text in Spanish; what it doesn't know stays as it is."""
    text = str(text or "")
    if not text:
        return text
    tail = ""
    for en, es in _TAIL.items():
        if text.endswith(en):
            text, tail = text[: -len(en)], es
            break
    if text in WORDS or any(rx.match(text) for rx, _ in PATTERNS):
        return _one(text) + tail
    return text + tail


def _list(text: str, sep: str) -> str:
    return sep.join(_one(part) for part in str(text or "").split(sep)) if text else ""


def _contacts(text: str) -> str:
    out = text
    for en in ("General inbox", "no email", "[not relevant]"):
        out = out.replace(en, "[no relevante]" if en == "[not relevant]" else WORDS.get(en, en))
    for en in ("verified", "risky", "guess", "invalid", "unchecked"):
        out = re.sub(r"\[" + en + r"\]", "[" + WORDS[en] + "]", out)
    return out


def translate_row(row: dict) -> dict:
    """A register row with its sentences in Spanish."""
    out = dict(row)
    out["status"] = _one(row.get("status") or "")
    out["why_not_contacted"] = tr(row.get("why_not_contacted"))
    out["why_selected"] = "; ".join(
        _list(part, " · ") for part in str(row.get("why_selected") or "").split("; ") if part)
    out["contacts"] = _contacts(str(row.get("contacts") or ""))
    out["phone_type"] = _one(row.get("phone_type") or "")
    out["whatsapp_button"] = _one(row.get("whatsapp_button") or "")
    return out
