"""Entities, reminders and what happens without the provider's site."""

from datetime import datetime
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from custom_components.hulladeknaptar.const import DEFAULT_OPTIONS, RETRY_INTERVAL, URL
from custom_components.hulladeknaptar.source import KEY
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er, issue_registry as ir

from .conftest import DATA


async def _setup(hass, entry, freezer, now):
    freezer.move_to(now)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _state(hass, key, platform="sensor"):
    return hass.states.get(er.async_get(hass).async_get_entity_id(platform, "hulladeknaptar", f"egy_{key}"))


async def _tick(hass, freezer, now):
    freezer.move_to(now)
    async_fire_time_changed(hass, datetime.fromisoformat(now))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_sensors_and_midnight(hass, source, entry, freezer):
    await _setup(hass, entry, freezer, "2027-01-04 23:00:00+01:00")
    state = _state(hass, "next")
    assert state.state == "2027-01-05"
    assert state.attributes["days_left"] == 1
    assert state.attributes["kinds"] == ["vegyes", "szelektiv"]
    assert state.attributes["dates"] == {
        "vegyes": "2027-01-05", "szelektiv": "2027-01-05", "zold": "2027-03-05", "fenyo": "2027-01-08",
    }  # fmt: skip
    await _tick(hass, freezer, "2027-01-05 00:00:00+01:00")
    assert _state(hass, "next").attributes["days_left"] == 0
    await _tick(hass, freezer, "2027-01-06 00:00:00+01:00")
    assert _state(hass, "next").state == "2027-01-08"
    assert _state(hass, "vegyes").state == "2027-01-12"


async def test_no_days_left(hass, source, entry, freezer):
    await _setup(hass, entry, freezer, "2027-06-01 12:00:00+02:00")
    assert _state(hass, "next").state == "unknown"
    assert _state(hass, "next").attributes["kinds"] == []


@pytest.mark.parametrize(
    ("start", "at", "title"),
    [
        ("2027-01-04 17:00:00+01:00", "2027-01-04 19:00:00+01:00", "Holnap viszik: vegyes, szelektív"),
        ("2027-01-05 04:00:00+01:00", "2027-01-05 04:45:00+01:00", "Ma viszik: vegyes, szelektív"),
        ("2027-01-05 17:00:00+01:00", "2027-01-05 19:00:00+01:00", None),
        ("2027-01-06 04:00:00+01:00", "2027-01-06 04:45:00+01:00", None),
    ],
)
async def test_reminders(hass, source, entry, freezer, start, at, title):
    hass.config.language = "hu"
    hass.config_entries.async_update_entry(entry, options={**DEFAULT_OPTIONS, "morning": True, "targets": ["notify.phone"]})
    calls = async_mock_service(hass, "notify", "send_message")
    await _setup(hass, entry, freezer, start)
    await _tick(hass, freezer, at)
    assert [(c.data["entity_id"], c.data["title"]) for c in calls] == ([("notify.phone", title)] if title else [])


async def test_reminder_without_device(hass, source, entry, freezer):
    await _setup(hass, entry, freezer, "2027-01-04 17:00:00+01:00")
    await _tick(hass, freezer, "2027-01-04 19:00:00+01:00")
    shown = hass.data["persistent_notification"]
    assert [n["title"] for n in shown.values()] == ["Collected tomorrow: general waste, recycling"]


async def test_no_reminder_in_the_morning_by_default(hass, source, entry, freezer):
    await _setup(hass, entry, freezer, "2027-01-05 04:00:00+01:00")
    await _tick(hass, freezer, "2027-01-05 04:45:00+01:00")
    assert not hass.data.get("persistent_notification")


async def test_reminder_switched_off(hass, source, entry, freezer):
    hass.config_entries.async_update_entry(entry, options={**DEFAULT_OPTIONS, "evening": False})
    await _setup(hass, entry, freezer, "2027-01-04 17:00:00+01:00")
    await _tick(hass, freezer, "2027-01-04 19:00:00+01:00")
    assert not hass.data.get("persistent_notification")


async def test_calendar(hass, source, entry, freezer):
    await _setup(hass, entry, freezer, "2027-01-04 12:00:00+01:00")
    calendar = _state(hass, "collections", "calendar")
    found = await hass.services.async_call(
        "calendar", "get_events",
        {"entity_id": calendar.entity_id, "start_date_time": "2027-01-05 00:00:00", "end_date_time": "2027-01-08 00:00:00"},
        blocking=True, return_response=True,
    )  # fmt: skip
    events = found[calendar.entity_id]["events"]
    assert [(e["start"], e["end"], e["summary"]) for e in events] == [("2027-01-05", "2027-01-06", "General waste, recycling")]


@pytest.mark.parametrize(
    "answer", [{"status": 403}, {"status": 404}, {"status": 500}, {"exc": TimeoutError}, {"text": "<html>Blocked</html>"}]
)
async def test_source_lost(hass, source, entry, freezer, answer):
    """The saved copy is used, also after a restart, and the time of the last good check stays."""
    await _setup(hass, entry, freezer, "2027-01-04 12:00:00+01:00")
    assert _state(hass, "next").attributes["source_available"] is True
    source.clear_requests()
    source.get(URL.format(year=2027), **answer)
    freezer.move_to("2027-01-04 13:00:00+01:00")
    await entry.runtime_data.async_refresh()
    for _ in range(2):
        attributes = _state(hass, "next").attributes
        assert attributes["source_available"] is False
        assert attributes["last_sync"] == datetime.fromisoformat("2027-01-04 12:00:00+01:00")
        assert attributes["kinds"] == ["vegyes", "szelektiv"]
        assert entry.runtime_data.update_interval == RETRY_INTERVAL
        await hass.config_entries.async_unload(entry.entry_id)
        hass.data.pop(KEY)
        await _setup(hass, entry, freezer, "2027-01-04 14:00:00+01:00")
    source.clear_requests()
    source.get(URL.format(year=2027), json=DATA)
    freezer.move_to("2027-01-04 15:00:00+01:00")
    await entry.runtime_data.async_refresh()
    assert _state(hass, "next").attributes["source_available"] is True
    assert _state(hass, "last_sync").state == "2027-01-04T14:00:00+00:00"


async def test_not_modified(hass, aioclient_mock, entry, freezer, hass_storage):
    """The whole file is saved, and only a changed one is downloaded again."""
    aioclient_mock.get(URL.format(year=2027), json=DATA, headers={"ETag": '"1"'})
    await _setup(hass, entry, freezer, "2027-01-04 12:00:00+01:00")
    assert hass_storage["hulladeknaptar.source"]["data"]["files"]["2027"]["data"] == DATA
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL.format(year=2027), status=304)
    freezer.move_to("2027-01-05 00:00:00+01:00")
    await entry.runtime_data.async_refresh()
    assert aioclient_mock.mock_calls[-1][3]["If-None-Match"] == '"1"'
    assert _state(hass, "next").attributes["source_available"] is True
    assert _state(hass, "last_sync").state == "2027-01-04T23:00:00+00:00"
    changed = {**DATA, "sch": [{"k": "Falu", "d": {"v": [106]}}, DATA["sch"][1]]}
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL.format(year=2027), json=changed)
    freezer.move_to("2027-01-05 12:00:00+01:00")
    await entry.runtime_data.async_refresh()
    assert _state(hass, "next").state == "2027-01-06"


async def test_first_start_without_the_site(hass, aioclient_mock, entry, freezer):
    aioclient_mock.get(URL.format(year=2027), status=500)
    await _setup(hass, entry, freezer, "2027-01-04 12:00:00+01:00")
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_new_year(hass, source, entry, freezer):
    """In December the next file joins; one without the place is reported and the known days stay."""
    await _setup(hass, entry, freezer, "2026-12-29 12:00:00+01:00")
    assert _state(hass, "next").attributes["days_left"] == 7
    source.clear_requests()
    source.get(URL.format(year=2026), status=404)
    source.get(URL.format(year=2027), json={**DATA, "towns": DATA["towns"][1:]})
    freezer.move_to("2026-12-30 12:00:00+01:00")
    await entry.runtime_data.async_refresh()
    assert _state(hass, "next").state == "2027-01-05"
    assert ir.async_get(hass).async_get_issue("hulladeknaptar", "place_not_found_egy")


async def test_card_is_served(hass, source, entry, freezer, hass_client_no_auth, _integration):
    await _setup(hass, entry, freezer, "2027-01-04 12:00:00+01:00")
    url = _integration.call_args.args[1]
    client = await hass_client_no_auth()
    response = await client.get(url)
    assert "hulladeknaptar-card.js" in await response.text()
    response = await client.get(url.replace("load.js", "hulladeknaptar-card.js"))
    assert "customElements.define" in await response.text()


async def test_remove(hass, source, entry, freezer, hass_storage):
    await _setup(hass, entry, freezer, "2027-01-04 12:00:00+01:00")
    assert "hulladeknaptar.egy" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    assert not [key for key in hass_storage if key.startswith("hulladeknaptar")]


def test_pictures():
    folder = Path(__file__).parent.parent / "custom_components/hulladeknaptar/frontend/img"
    parts = ("auto", "vegyes", "szelektiv", "zold", "fenyo")
    assert {p.name for p in folder.iterdir()} == {f"{part}-{mode}.webp" for part in parts for mode in ("day", "night")}
