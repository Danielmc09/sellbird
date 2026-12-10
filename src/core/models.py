"""Modelos pydantic v2 del pipeline de ingesta."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from src.core.status import EnrichmentStatus, LeadStatus, PhoneType


class RawPlace(BaseModel):
    """Un lugar tal como lo entrega el descubrimiento (Google Maps vía Apify)."""

    model_config = ConfigDict(extra="ignore")

    place_id: str = Field(min_length=1)
    name: str
    address: str | None = None
    city: str | None = None
    zone: str | None = None
    website: str | None = None
    phone: str | None = None
    category: str | None = None
    maps_url: str | None = None


class EnrichmentResult(BaseModel):
    emails: list[str] = Field(default_factory=list)
    whatsapp_numbers: list[str] = Field(default_factory=list)  # crudos, de wa.me
    extra_phones: list[str] = Field(default_factory=list)  # crudos, de tel:/footer
    instagram_url: str | None = None
    has_whatsapp_widget: bool = False
    uses_external_portals_only: bool = False


class Lead(BaseModel):
    workspace_id: str
    place_id: str
    name: str
    address: str | None = None
    city: str | None = None
    zone: str | None = None
    country_code: str
    website_url: str | None = None
    normalized_domain: str | None = None
    emails: list[str] = Field(default_factory=list)
    phone_raw: str | None = None
    primary_phone_e164: str | None = None
    phone_type: PhoneType = PhoneType.INVALID
    primary_whatsapp_candidate: str | None = None
    landline_e164: str | None = None
    instagram_url: str | None = None
    has_whatsapp_widget: bool = False
    uses_external_portals_only: bool = False
    status: LeadStatus = LeadStatus.NEW
    enrichment_status: EnrichmentStatus = EnrichmentStatus.SKIPPED
