"""HubSpot as the commercial board: stages go out, a person's edits come back.

HubSpot is where the partners look and move the funnel; Sellbird's database
stays the engine that sends. Two directions, both small:

- Out: every ``lead.created`` / ``stage.changed`` event becomes one write of
  ``hubspot.stage_property`` on the contact with that email (updated if it
  exists, created if not). What was last written is remembered, so the same
  stage is never written twice.
- Back: before the next email goes out, each linked person with something
  queued is read from HubSpot. A value in ``hubspot.stop_values`` that
  Sellbird did not write itself is a person's edit (the deal was moved on by
  hand), and it cancels that person's queued emails.

Nothing is sent to anyone from here, and nothing outside the one property is
ever changed on a contact.
"""

from __future__ import annotations

import logging
import os

from sellbird.integrations.hubspot import HubSpotClient, HubSpotError

logger = logging.getLogger("sellbird.hubspot")
EVENT_TYPES = ("lead.created", "stage.changed")


def hubspot_on(config) -> bool:
    cfg = getattr(config, "hubspot", None)
    return bool(cfg and cfg.enabled and (os.environ.get("HUBSPOT_TOKEN") or "").strip())


def _norm(value) -> str:
    return "".join(ch for ch in str(value or "").upper().replace(" ", "_") if ch.isalnum() or ch == "_")


def stage_value(config, stage: str) -> str:
    return config.hubspot.stage_map.get(stage or "new", "")


def is_manual_stop(config, value: str, last_written: str) -> bool:
    """A stop value that is not the one Sellbird itself wrote."""
    stops = {_norm(v) for v in config.hubspot.stop_values}
    return _norm(value) in stops and _norm(value) != _norm(last_written)


async def pause_person(state, prospect_id: str, value: str) -> int:
    cancelled = await state.cancel_pending_outbox_for_prospect(prospect_id, reason="hubspot_manual_stop")
    await state.hs_link_set(prospect_id, paused=1, pause_reason="hubspot:" + _norm(value)[:40])
    await state.log_action("hubspot_manual_stop", "hubspot", {"prospect_id": prospect_id, "cancelled": cancelled})
    return cancelled


async def push_events(state, config, client) -> dict:
    report = {"written": 0, "created": 0, "skipped": 0}
    cursor = await state.hs_state_get("events_cursor")
    for ev in await state.events_after(cursor, EVENT_TYPES):
        person = (ev["data"] or {}).get("person") or {}
        email, pid = (person.get("email") or "").strip(), person.get("id") or ""
        value = stage_value(config, person.get("stage") or "new")
        link = await state.hs_link_get(pid) if pid else None
        if not (email and pid and value) or (link and link["last_written"] == value and link["hubspot_id"]):
            report["skipped"] += 1
        else:
            hs_id, what = await client.upsert_contact(
                email, {config.hubspot.stage_property: value}, [config.hubspot.stage_property])
            await state.hs_link_set(pid, hubspot_id=hs_id, last_written=value)
            report["written"] += 1
            report["created"] += what == "created"
        await state.hs_state_set("events_cursor", ev["created_at"])
    return report


async def pull_stops(state, config, client) -> dict:
    report = {"checked": 0, "stopped": 0}
    for link in await state.hs_linked_with_queue():
        if link["paused"]:
            await state.cancel_pending_outbox_for_prospect(link["prospect_id"], reason="hubspot_manual_stop")
            continue
        report["checked"] += 1
        value = await client.get_property(link["hubspot_id"], config.hubspot.stage_property)
        if is_manual_stop(config, value, link["last_written"]):
            await pause_person(state, link["prospect_id"], value)
            report["stopped"] += 1
    return report


async def on_property_change(state, config, hubspot_id: str, prop: str, value: str) -> str:
    """A HubSpot webhook said a property changed. Returns what was done."""
    if prop != config.hubspot.stage_property:
        return "ignored"
    link = await state.hs_link_by_hubspot_id(str(hubspot_id))
    if not link:
        return "unknown_contact"
    if is_manual_stop(config, value, link["last_written"]):
        await pause_person(state, link["prospect_id"], value)
        return "paused"
    if link["paused"] and _norm(value) not in {_norm(v) for v in config.hubspot.stop_values}:
        await state.hs_link_set(link["prospect_id"], paused=0, pause_reason="")
        return "resumed"
    return "noop"


async def tick(state, config, client: HubSpotClient | None = None) -> dict:
    """Read first (a manual stop must win over anything queued), then write."""
    if not hubspot_on(config):
        return {}
    client = client or HubSpotClient.from_env(config.hubspot.requests_per_second)
    out: dict = {}
    try:
        out.update(await pull_stops(state, config, client))
        out.update(await push_events(state, config, client))
    except HubSpotError as e:
        logger.warning("HubSpot: %s", e)
        out["error"] = str(e)
    return out


def status(config) -> dict:
    cfg = config.hubspot
    return {"enabled": bool(cfg.enabled), "token_set": bool((os.environ.get("HUBSPOT_TOKEN") or "").strip()),
            "secret_set": bool((os.environ.get("HUBSPOT_APP_SECRET") or "").strip()),
            "stage_property": cfg.stage_property, "stop_values": list(cfg.stop_values)}
