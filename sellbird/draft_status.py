"""Why a person has no email draft yet, in plain Spanish.

Read only and free of I/O: the dashboard passes in what it already knows, so
the person's page can say "the engine is off" or "queued, next cycle" instead
of a vague "wait for Sellbird". The state is one of:

    no_email, not_deliverable, contacted, below_score, no_tip,
    writing, failed, queued, engine_off, quiet
"""

from __future__ import annotations

from sellbird.state import WRITABLE_EMAIL_STATUSES

NO_TIP_STATUS = "no_tip"


def draft_status(prospect, *, engine_on: bool, quiet: bool, interval_min: int,
                 min_score: int = 0, writing: bool = False, failed: str = "") -> dict:
    """What is happening with this person's first email: ``state``, a ``title``,
    a ``text`` that says what to do, and which ``actions`` make sense."""
    def out(state, title, text, actions=()):
        return {"state": state, "title": title, "text": text, "actions": list(actions)}

    if writing:
        return out("writing", "Redactando el correo…",
                   "Claude está escribiendo el borrador ahora. Tarda uno o dos minutos; "
                   "aparecerá aquí solo, no cierres esta ventana.")
    if failed:
        return out("failed", "No se pudo redactar",
                   failed + " Puedes intentarlo de nuevo.", ["write"])
    email = (getattr(prospect, "email", "") or "").strip()
    if not email:
        return out("no_email", "Esta persona no tiene correo",
                   "Sin dirección no hay a quién escribirle. Búscala con Enriquecer, "
                   "o escríbele por WhatsApp.", ["enrich"])
    status = (getattr(prospect, "email_status", "") or "guess")
    if status not in WRITABLE_EMAIL_STATUSES:
        why = {"invalid": "La dirección no existe (rebotaría).",
               "guess": "La dirección es solo una suposición y no está verificada."}.get(
                   status, "La dirección no está verificada.")
        return out("not_deliverable", "El correo no está verificado",
                   why + " Sellbird no redacta ni envía a direcciones así para cuidar tu reputación. "
                   "Agrega una clave para verificar correos en Configuración, "
                   "o escríbelo tú.", ["keys"])
    pstatus = getattr(prospect, "status", "new") or "new"
    if pstatus == NO_TIP_STATUS:
        return out("no_tip", "No hay un dato concreto para personalizarlo",
                   "Sellbird no encontró nada específico de esta empresa en qué basar el correo, "
                   "así que no lo redacta. Enriquecer puede leer más de su sitio.", ["enrich"])
    if pstatus != "new":
        return out("contacted", "Ya se le escribió antes",
                   f"El estado de esta persona es «{pstatus}», así que no se redacta otro primer correo.")
    if min_score and (getattr(prospect, "score", 0) or 0) < min_score:
        return out("below_score", "Su encaje está por debajo del mínimo",
                   f"Solo se redacta a quienes tienen encaje de {min_score} o más. "
                   "Puedes bajar ese mínimo en Configuración, o escribirle tú.")
    if not engine_on:
        return out("engine_off", "El motor está apagado",
                   "Nadie está redactando. Puedes pedir este borrador ahora (tarda un par de minutos), "
                   "o encender el motor para que redacte a todos.", ["write", "engine"])
    if quiet:
        return out("quiet", "Es horario tranquilo",
                   "El motor está encendido pero descansa en este horario. Puedes pedir el borrador ahora mismo.",
                   ["write"])
    return out("queued", "En cola: lo redactará en su próximo ciclo",
               f"El motor está encendido y revisa pendientes cada {interval_min} minutos. "
               "Si no quieres esperar, pídelo ahora.", ["write"])
