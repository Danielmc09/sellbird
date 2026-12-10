"""Interfaz común de los proveedores de descubrimiento/enriquecimiento."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.core.models import EnrichmentResult, RawPlace


class ProviderError(RuntimeError):
    """Falla de un proveedor externo (sin datos sensibles en el mensaje)."""


class DiscoveryProvider(ABC):
    """Contrato mínimo: dado un contexto, produce datos normalizados."""

    name: str


class PlaceDiscoveryProvider(DiscoveryProvider):
    @abstractmethod
    def search(self, queries: list[str], *, country_code: str, max_places: int) -> list[RawPlace]:
        """Busca lugares para cada consulta (término + zona + ciudad + país)."""


class WebsiteEnricherProvider(DiscoveryProvider):
    @abstractmethod
    def enrich(self, website_url: str) -> EnrichmentResult:
        """Extrae señales de contacto del sitio. Valida la URL contra SSRF primero."""
