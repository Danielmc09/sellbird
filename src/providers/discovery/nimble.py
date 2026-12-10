"""Enriquecimiento de sitios web vía Nimbleway Extract (sin navegador local)."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from urllib.parse import unquote, urlsplit

import httpx
from bs4 import BeautifulSoup

from src.core.config import require_env
from src.core.db import normalize_domain
from src.core.http import HTTPFailure, new_client, request_with_retry
from src.core.models import EnrichmentResult
from src.core.security import Resolver, validate_public_url
from src.providers.discovery.base import ProviderError, WebsiteEnricherProvider

API_URL = "https://api.nimbleway.com/v2/extract"

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<![\w])(?:\+?57[\s.-]?)?\(?\d{1,3}\)?(?:[\s.-]?\d{2,4}){2,4}(?![\w])")
_BAD_EMAIL_SUFFIX = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js")
_BAD_EMAIL_DOMAINS = ("sentry.io", "wixpress.com", "example.com", "sentry-next.wixpress.com")
_PORTALS = (
    "fincaraiz.com.co", "metrocuadrado.com", "ciencuadras.com", "facebook.com",
    "instagram.com", "linktr.ee", "mercadolibre.com.co", "wa.me",
)  # fmt: skip
_OWN_LISTING_HINTS = ("/inmueble", "/propiedad", "/proyecto", "/venta", "/arriendo")
_WIDGET_HINTS = ("joinchat", "wa-chat", "whatsapp-chat", "elfsight", "getbutton.io", "wa.me/")


def _clean_email(e: str) -> str | None:
    e = e.strip().strip(".,;:").lower()
    if e.endswith(_BAD_EMAIL_SUFFIX) or e.split("@")[-1] in _BAD_EMAIL_DOMAINS:
        return None
    return e


def _wa_number(href: str) -> str | None:
    parts = urlsplit(href)
    if parts.hostname in ("wa.me", "www.wa.me"):
        digits = re.sub(r"\D", "", parts.path)
    elif parts.hostname and parts.hostname.endswith("whatsapp.com"):
        m = re.search(r"phone=(\+?\d+)", parts.query)
        digits = m.group(1).lstrip("+") if m else ""
    else:
        return None
    return f"+{digits}" if len(digits) >= 8 else None


def parse_html(html: str, page_url: str) -> EnrichmentResult:
    """Extracción pura (sin red), testeable con fixtures."""
    soup = BeautifulSoup(html, "html.parser")
    emails: list[str] = []
    wa: list[str] = []
    phones: list[str] = []
    instagram: str | None = None
    portal_links = own_listing_links = 0

    def add(lst: list[str], v: str | None) -> None:
        if v and v not in lst:
            lst.append(v)

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        low = href.lower()
        if low.startswith("mailto:"):
            add(emails, _clean_email(unquote(href[7:].split("?")[0])))
        elif low.startswith("tel:"):
            add(phones, unquote(href[4:]))
        elif (n := _wa_number(href)) is not None:
            add(wa, n)
        elif "instagram.com/" in low and not instagram:
            instagram = href
        host = urlsplit(href).hostname or ""
        if any(host == p or host.endswith("." + p) for p in _PORTALS):
            portal_links += 1
        elif any(h in low for h in _OWN_LISTING_HINTS):
            own_listing_links += 1

    footer = soup.find("footer")
    text = soup.get_text(" ", strip=True)
    for m in _EMAIL_RE.findall(text):
        add(emails, _clean_email(m))
    if footer:
        for m in _PHONE_RE.findall(footer.get_text(" ", strip=True)):
            add(phones, m.strip())

    lowered = html.lower()
    domain = normalize_domain(page_url) or ""
    return EnrichmentResult(
        emails=emails,
        whatsapp_numbers=wa,
        extra_phones=phones,
        instagram_url=instagram,
        has_whatsapp_widget=bool(wa) or any(h in lowered for h in _WIDGET_HINTS),
        uses_external_portals_only=(
            domain in _PORTALS or (portal_links > 0 and own_listing_links == 0)
        ),
    )


class NimbleEnricherProvider(WebsiteEnricherProvider):
    name = "nimble_extract"

    def __init__(
        self,
        api_key: str | None = None,
        *,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        resolver: Resolver | None = None,
    ):
        self._key = api_key or require_env("NIMBLE_API_KEY")
        self._client = client or new_client()
        self._sleep = sleep
        self._resolver = resolver

    def enrich(self, website_url: str) -> EnrichmentResult:
        # Lanza SecuritySSRFError ANTES de cualquier petición HTTP.
        url = validate_public_url(website_url, self._resolver)
        try:
            resp = request_with_retry(
                self._client, "POST", API_URL, sleep=self._sleep,
                headers={"Authorization": f"Bearer {self._key}"},
                json={"url": url, "render": False, "formats": ["html"]},
            )  # fmt: skip
            html = resp.json()["data"]["html"]
        except HTTPFailure as exc:
            raise ProviderError(f"Nimbleway falló: {exc}") from exc
        except (KeyError, ValueError, TypeError) as exc:
            raise ProviderError("Nimbleway devolvió una respuesta inesperada") from exc
        if not isinstance(html, str):
            raise ProviderError("Nimbleway no devolvió HTML")
        return parse_html(html, url)
