"""Reintentos exponenciales con timeout estricto para clientes HTTP."""

from __future__ import annotations

import random
import time
from collections.abc import Callable

import httpx

DEFAULT_TIMEOUT_S = 30.0
RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


class HTTPFailure(RuntimeError):
    """Falló una petición tras agotar los reintentos. Nunca incluye URL ni cuerpo."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def new_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        timeout=DEFAULT_TIMEOUT_S, transport=transport, follow_redirects=False
    )


def request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    retries: int = 3,
    base_delay_s: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    **kwargs,
) -> httpx.Response:
    last_status: int | None = None
    for attempt in range(retries + 1):
        try:
            resp = client.request(method, url, **kwargs)
            if resp.status_code not in RETRYABLE_STATUS:
                if resp.is_success:
                    return resp
                raise HTTPFailure(f"HTTP {resp.status_code}", resp.status_code)
            last_status = resp.status_code
        except (httpx.TimeoutException, httpx.TransportError):
            last_status = None
        if attempt < retries:
            sleep(base_delay_s * (2**attempt) + random.uniform(0, 0.25))  # nosec B311 (jitter, no criptográfico)
    detail = f"HTTP {last_status}" if last_status else "error de red/timeout"
    raise HTTPFailure(f"Reintentos agotados ({detail})", last_status)
