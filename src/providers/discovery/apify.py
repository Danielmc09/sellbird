"""Descubrimiento de inmobiliarias en Google Maps vía Apify (sin navegador local)."""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx

from src.core.config import optional_env, require_env
from src.core.http import HTTPFailure, new_client, request_with_retry
from src.core.logger import get_logger
from src.core.models import RawPlace
from src.providers.discovery.base import PlaceDiscoveryProvider, ProviderError

log = get_logger(__name__)

API = "https://api.apify.com/v2"
DEFAULT_ACTOR = "compass~crawler-google-places"
DEFAULT_MAX_PER_SEARCH = 30


class ApifyMapsProvider(PlaceDiscoveryProvider):
    name = "apify_maps"

    def __init__(
        self,
        token: str | None = None,
        *,
        actor: str | None = None,
        max_places_per_search: int = DEFAULT_MAX_PER_SEARCH,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        poll_interval_s: float = 5.0,
        run_deadline_s: float = 600.0,
    ):
        self._token = token or require_env("APIFY_TOKEN")
        self._actor = actor or optional_env("APIFY_MAPS_ACTOR") or DEFAULT_ACTOR
        self.max_places_per_search = max_places_per_search
        self._client = client or new_client()
        self._sleep = sleep
        self._poll = poll_interval_s
        self._deadline = run_deadline_s

    def _call(self, method: str, path: str, **kw) -> httpx.Response:
        # Token por header, nunca en la URL (las URLs acaban en logs).
        return request_with_retry(
            self._client, method, f"{API}{path}", sleep=self._sleep,
            headers={"Authorization": f"Bearer {self._token}"}, **kw,
        )  # fmt: skip

    def search(self, queries: list[str], *, country_code: str, max_places: int) -> list[RawPlace]:
        per_search = max(1, min(self.max_places_per_search, max_places))
        payload = {
            "searchStringsArray": queries,
            "maxCrawledPlacesPerSearch": per_search,
            "countryCode": country_code.lower(),
            "language": "es",
            "scrapeContacts": False,
        }
        try:
            run = self._call("POST", f"/acts/{self._actor}/runs", json=payload).json()["data"]
            run_id, dataset_id = run["id"], run["defaultDatasetId"]
            waited = 0.0
            while run.get("status") not in ("SUCCEEDED",):
                if run.get("status") in ("FAILED", "ABORTED", "TIMED-OUT"):
                    raise ProviderError(f"Apify run terminó en {run.get('status')}")
                if waited >= self._deadline:
                    raise ProviderError("Apify: tiempo de espera agotado")
                self._sleep(self._poll)
                waited += self._poll
                run = self._call("GET", f"/actor-runs/{run_id}").json()["data"]
            items = self._call(
                "GET", f"/datasets/{dataset_id}/items",
                params={"format": "json", "clean": "true", "limit": max_places},
            ).json()  # fmt: skip
        except HTTPFailure as exc:
            raise ProviderError(f"Apify falló: {exc}") from exc
        except (KeyError, ValueError, TypeError) as exc:
            raise ProviderError("Apify devolvió una respuesta inesperada") from exc
        return self.parse_items(items)[:max_places]

    @staticmethod
    def parse_items(items: list[dict]) -> list[RawPlace]:
        places: list[RawPlace] = []
        for it in items:
            pid = it.get("placeId")
            if not pid or not it.get("title"):
                continue
            places.append(
                RawPlace(
                    place_id=pid,
                    name=it["title"],
                    address=it.get("address"),
                    city=it.get("city"),
                    zone=it.get("neighborhood"),
                    website=it.get("website"),
                    phone=it.get("phone") or it.get("phoneUnformatted"),
                    category=it.get("categoryName"),
                    maps_url=it.get("url"),
                )
            )
        return places
