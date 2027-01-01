"""Setup in the UI."""

import pytest

from custom_components.hulladeknaptar.const import DEFAULT_OPTIONS, DOMAIN, URL
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

REMINDERS = {k: v for k, v in DEFAULT_OPTIONS.items() if k != "targets"}


@pytest.fixture(autouse=True)
def _now(freezer):
    freezer.move_to("2027-01-02 12:00:00+01:00")


async def _start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def _next(hass, result, data):
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def test_town(hass, source):
    result = await _next(hass, await _start(hass), {"town": "Egyfalva"})
    assert result["step_id"] == "reminders"
    result = await _next(hass, result, REMINDERS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Egyfalva"
    assert result["options"] == DEFAULT_OPTIONS


async def test_street_and_district(hass, source):
    result = await _next(hass, await _start(hass), {"town": "Utcás"})
    assert result["step_id"] == "street"
    result = await _next(hass, result, {"street": "Tó"})
    assert result["errors"] == {"street": "not_in_list"}
    result = await _next(hass, result, {"street": "Tó utca"})
    assert result["step_id"] == "district"
    result = await _next(hass, result, {})
    assert result["errors"] == {"district": "not_in_list"}
    result = await _next(hass, result, {"district": "Társasházak"})
    result = await _next(hass, result, REMINDERS)
    assert result["title"] == "Utcás, Tó utca"
    assert result["data"] == {"town": "Utcás", "street": "Tó utca", "district": "Társasházak"}


async def test_only_next_year(hass, source, freezer):
    freezer.move_to("2026-12-29 12:00:00+01:00")
    assert (await _start(hass))["step_id"] == "user"


async def test_no_source(hass, aioclient_mock):
    aioclient_mock.get(URL.format(year=2027), exc=TimeoutError)
    assert (await _start(hass))["errors"] == {"base": "unavailable"}


async def test_twice(hass, source):
    for expected in (FlowResultType.CREATE_ENTRY, FlowResultType.ABORT):
        result = await _next(hass, await _start(hass), {"town": "Egyfalva"})
        if result["type"] is FlowResultType.FORM:
            result = await _next(hass, result, REMINDERS)
        assert result["type"] is expected


async def test_options(hass, source, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "reminders"})
    changed = {**REMINDERS, "morning_time": "06:00:00", "targets": ["notify.phone"]}
    result = await hass.config_entries.options.async_configure(result["flow_id"], changed)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == changed
