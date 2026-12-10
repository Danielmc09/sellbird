"""Estados unificados (SPEC 00-03).

Una sola fuente de verdad para el ciclo de vida de un lead, para que las
specs 01 (ingesta), 02 (motor omnicanal) y 03 (HubSpot) no definan estados
distintos. Las specs 02/03 solo *usan* estos valores; no añaden otros sin
pasar por este archivo.
"""

from __future__ import annotations

from enum import StrEnum


class LeadStatus(StrEnum):
    # --- Ingesta (SPEC 01) ---
    NEW = "NEW"  # Recién descubierto (Apify), aún sin enriquecer o enriquecimiento parcial.
    NEW_ENRICHED = "NEW_ENRICHED"  # Con contacto válido; listo para calificar (SPEC 02).
    DISCARDED_NO_CONTACT = "DISCARDED_NO_CONTACT"  # Ni correo válido ni móvil.
    # --- Calificación y cadencia (SPEC 02) ---
    DISCARDED_LOW_FIT = "DISCARDED_LOW_FIT"  # fit_score < 60.
    QUALIFIED = "QUALIFIED"  # Calificado, mensajes pendientes de aprobación/envío.
    CONTACTED_1 = "CONTACTED_1"
    CONTACTED_2 = "CONTACTED_2"
    CONTACTED_3 = "CONTACTED_3"
    # --- Respuestas (SPEC 02/03) ---
    REPLIED = "REPLIED"  # Respondió sin intención clara aún.
    REPLIED_HOT = "REPLIED_HOT"  # Interesado (HubSpot: En Conversación).
    OPT_OUT = "OPT_OUT"  # Pidió no ser contactado: terminal, nunca se reabre.
    # --- Cierre ---
    DEMO_SCHEDULED = "DEMO_SCHEDULED"
    WON = "WON"
    DISCARDED = "DISCARDED"  # Perdido (HubSpot: Cerrado Perdido).


# Estados que cancelan todos los toques pendientes en ambos canales (SPEC 02).
STOP_OUTREACH_STATUSES: frozenset[LeadStatus] = frozenset(
    {
        LeadStatus.REPLIED,
        LeadStatus.REPLIED_HOT,
        LeadStatus.OPT_OUT,
        LeadStatus.DEMO_SCHEDULED,
        LeadStatus.WON,
        LeadStatus.DISCARDED,
    }
)

TERMINAL_STATUSES: frozenset[LeadStatus] = frozenset(
    {
        LeadStatus.DISCARDED_NO_CONTACT,
        LeadStatus.DISCARDED_LOW_FIT,
        LeadStatus.OPT_OUT,
        LeadStatus.WON,
        LeadStatus.DISCARDED,
    }
)


class EnrichmentStatus(StrEnum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"  # Nimbleway falló/cuota: solo datos de Apify.
    SKIPPED = "SKIPPED"  # Sin sitio web, sin clave, o URL bloqueada por SSRF.


class MessageStatus(StrEnum):
    """Estados de un toque/mensaje programado (SPEC 02)."""

    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    SENT = "SENT"
    CANCELLED_ON_REPLY = "CANCELLED_ON_REPLY"
    FAILED = "FAILED"


class PhoneType(StrEnum):
    MOBILE = "MOBILE"
    LANDLINE = "LANDLINE"
    INVALID = "INVALID"
