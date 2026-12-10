"""Nimbleway Extract as a last-resort page reader.

Sellbird reads every site itself with ``public_http``. When a site answers
with a bot challenge, this asks Nimbleway to fetch the page from its own
network instead, so no browser is needed here. It is optional: with no
``NIMBLE_API_KEY`` it does nothing, and any failure means "no page", never an
error, so a run is never broken by it.

The URL is checked against the same public-website boundary as Sellbird's own
fetches before it leaves this machine. The key travels in a header only.
"""

import asyncio
import logging
import os

import httpx

from sellbird.public_http import UnsafeURLError, assert_public_url

logger = logging.getLogger(__name__)

ENDPOINT = "https://api.nimbleway.com/v2/extract"
TIMEOUT = 30.0
RETRIES = 2          # after the first try
MAX_BYTES = 2_000_000


def configured() -> bool:
    return bool(os.environ.get("NIMBLE_API_KEY", "").strip())


async def fallback_html(url: str, *, client: httpx.AsyncClient | None = None) -> str:
    """The page's HTML as Nimbleway fetched it, or "" for any reason it can't."""
    key = os.environ.get("NIMBLE_API_KEY", "").strip()
    if not key:
        return ""
    try:
        await assert_public_url(url)
    except UnsafeURLError:
        return ""
    own = client is None
    client = client or httpx.AsyncClient(timeout=TIMEOUT, trust_env=False)
    try:
        for attempt in range(RETRIES + 1):
            try:
                resp = await client.post(
                    ENDPOINT, headers={"Authorization": f"Bearer {key}"},
                    json={"url": url, "render": "auto", "formats": ["html"]},
                    timeout=TIMEOUT)
            except httpx.HTTPError:
                resp = None
            if resp is not None:
                if resp.status_code == 200:
                    try:
                        html = resp.json()["data"]["html"]
                    except (KeyError, TypeError, ValueError):
                        return ""
                    return html[:MAX_BYTES] if isinstance(html, str) else ""
                if resp.status_code not in (429, 500, 502, 503, 504):
                    logger.debug("Nimbleway answered %s", resp.status_code)
                    return ""
            if attempt < RETRIES:
                await asyncio.sleep(2 ** attempt)
        logger.debug("Nimbleway did not answer; keeping what Sellbird read itself")
        return ""
    finally:
        if own:
            await client.aclose()
