"""A town from a calendar file in Home Assistant, next to VERTIKAL's."""

import json
from pathlib import Path
import re

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.hulladeknaptar.const import CALENDAR_URL, DEFAULT_OPTIONS, DOMAIN, KINDS, URL
from custom_components.hulladeknaptar.reminder import TEXT
from custom_components.hulladeknaptar.schedule import Place
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er, issue_registry as ir

from .conftest import LOCAL_FILE

REMINDERS = {k: v for k, v in DEFAULT_OPTIONS.items() if k != "targets"}
ROOT = Path(__file__).parent.parent / "custom_components/hulladeknaptar"


@pytest.fixture(autouse=True)
def _now(freezer):
    freezer.move_to("2027-01-05 12:00:00+01:00")


@pytest.fixture
def place(hass, local):
    """A street that decides everything."""
    data = {"source": "local", "town": "Körzetes", "street": "Fő utca", "districts": []}
    entry = MockConfigEntry(domain=DOMAIN, title="Körzetes, Fő utca", data=data, options=DEFAULT_OPTIONS, entry_id="kor")
    entry.add_to_hass(hass)
    return entry


def address(year):
    """Where the file of the town is in the repository."""
    return CALENDAR_URL.format(year=year, name="korzetes")


def _publish(aioclient_mock, year, **kwargs):
    aioclient_mock.clear_requests()
    aioclient_mock.get(address(year), **kwargs)
    for other in {2027, 2028} - {year}:
        aioclient_mock.get(address(other), status=404)


async def _start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def _next(hass, result, data):
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def _setup(hass, entry):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _entity_id(hass, key, platform="sensor"):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"kor_{key}")


def _state_of(hass, key):
    return hass.states.get(_entity_id(hass, key)).state


def _issue(hass, key):
    return ir.async_get(hass).async_get_issue(DOMAIN, f"{key}_kor")


async def test_towns_of_both_sources(hass, source, local):
    result = await _start(hass)
    assert not result["errors"]
    [selector] = result["data_schema"].schema.values()
    assert [option["value"] for option in selector.config["options"]] == ["Budaörs", "Egyfalva", "Körzetes", "Másfalva", "Utcás"]


async def test_online_source_wins(hass, source, local):
    local.write_text(LOCAL_FILE.replace("town: Körzetes", "town: Egyfalva"), encoding="utf-8")
    result = await _next(hass, await _start(hass), {"town": "Egyfalva"})
    result = await _next(hass, result, REMINDERS)
    assert result["data"] == {"town": "Egyfalva", "street": None, "district": None}


async def test_street_decides(hass, source, local):
    result = await _next(hass, await _start(hass), {"town": "Körzetes"})
    assert result["step_id"] == "street_or_district"
    result = await _next(hass, result, {"street": "Nincs utca"})
    assert result["errors"] == {"street": "not_in_list"}
    result = await _next(hass, result, {"street": "Fő utca"})
    assert result["step_id"] == "reminders"
    result = await _next(hass, result, REMINDERS)
    assert result["title"] == "Körzetes, Fő utca"
    assert result["data"] == {"source": "local", "town": "Körzetes", "street": "Fő utca", "districts": []}


async def test_without_street(hass, source, local):
    """One question for each zoning."""
    result = await _next(hass, await _start(hass), {"town": "Körzetes"})
    result = await _next(hass, result, {})
    assert result["step_id"] == "district"
    assert result["description_placeholders"] == {"about": "Körzetes – Vegyes"}
    result = await _next(hass, result, {})
    assert result["errors"] == {"district": "not_in_list"}
    result = await _next(hass, result, {"district": "II. (csütörtök)"})
    assert result["description_placeholders"] == {"about": "Körzetes – Papír és műanyag"}
    result = await _next(hass, result, {"district": "Dél"})
    result = await _next(hass, result, REMINDERS)
    assert result["title"] == "Körzetes"
    assert result["data"]["districts"] == ["II. (csütörtök)", "Dél"]


async def test_same_place_twice(hass, source, local):
    for expected in (FlowResultType.CREATE_ENTRY, FlowResultType.ABORT):
        result = await _next(hass, await _start(hass), {"town": "Körzetes"})
        result = await _next(hass, result, {"street": "Fő utca"})
        if result["type"] is FlowResultType.FORM:
            result = await _next(hass, result, REMINDERS)
        assert result["type"] is expected


async def test_setup_without_vertikal(hass, aioclient_mock, local):
    """The towns with a file can be added while the site is down."""
    aioclient_mock.get(URL.format(year=2027), exc=TimeoutError)
    result = await _start(hass)
    assert result["errors"] == {"base": "unavailable"}
    result = await _next(hass, result, {"town": "Körzetes"})
    assert result["step_id"] == "street_or_district"


async def test_entities(hass, aioclient_mock, place):
    """Only the kinds of the town, and a request only for its own file."""
    await _setup(hass, place)
    state = hass.states.get(_entity_id(hass, "next"))
    assert state.state == "2027-01-06"
    assert state.attributes["kinds"] == ["vegyes", "papir"]
    assert state.attributes["dates"] == {
        "vegyes": "2027-01-06", "papir": "2027-01-06", "muanyag": "2027-01-13", "fenyo": "2027-01-08",
    }  # fmt: skip
    assert state.attributes["source_available"] is True
    assert state.attributes["attribution"] == "Minta Kft."
    assert _entity_id(hass, "muanyag")
    assert not any(_entity_id(hass, key) for key in ("szelektiv", "uveg", "zold", "last_sync"))
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [address(2027)]
    assert not _issue(hass, "runs_out")


async def test_runs_out(hass, place, local, freezer):
    freezer.move_to("2027-12-10 12:00:00+01:00")
    await _setup(hass, place)
    assert not _issue(hass, "runs_out")
    freezer.move_to("2027-12-20 12:00:00+01:00")
    await place.runtime_data.async_refresh()
    issue = _issue(hass, "runs_out")
    assert issue.translation_placeholders == {"place": "Körzetes, Fő utca", "page": "https://example.com/naptar"}


async def test_next_year(hass, place, local, freezer):
    """Next year's file joins this year's; one without the street is reported and the known days stay."""
    freezer.move_to("2027-12-28 12:00:00+01:00")
    path = local.parent.parent / "2028" / local.name
    path.parent.mkdir()
    path.write_text(LOCAL_FILE.replace("2027", "2028").replace("{1: [7]}, dates: {1: [9]}", "{1: [6]}"), encoding="utf-8")
    await _setup(hass, place)
    assert hass.states.get(_entity_id(hass, "vegyes")).state == "2027-12-29"
    assert hass.states.get(_entity_id(hass, "papir")).state == "2028-01-06"
    assert not _issue(hass, "runs_out")


async def test_next_year_is_downloaded(hass, aioclient_mock, place, freezer, hass_storage):
    """It is used without a new version, kept over a restart, and only downloaded again when it changes."""
    freezer.move_to("2027-12-20 12:00:00+01:00")
    await _setup(hass, place)
    assert _issue(hass, "runs_out")
    text = LOCAL_FILE.replace("2027", "2028").replace("{1: [7]}, dates: {1: [9]}", "{1: [6]}")
    _publish(aioclient_mock, 2028, text=text, headers={"ETag": '"a"'})
    freezer.move_to("2027-12-21 12:00:00+01:00")
    await place.runtime_data.async_refresh()
    assert not _issue(hass, "runs_out")
    assert _state_of(hass, "papir") == "2028-01-06"
    assert list(hass_storage["hulladeknaptar.calendars"]["data"]) == [address(2028)]

    await hass.config_entries.async_unload(place.entry_id)
    hass.data.pop("hulladeknaptar.local")
    hass_storage.pop("hulladeknaptar.kor")
    _publish(aioclient_mock, 2028, status=304)
    await _setup(hass, place)
    assert _state_of(hass, "papir") == "2028-01-06"
    assert [call[3].get("If-None-Match") for call in aioclient_mock.mock_calls] == [None, '"a"']


async def test_correction_is_downloaded(hass, aioclient_mock, place):
    """The file of the repository is used in place of the one in the folder."""
    _publish(aioclient_mock, 2027, text=LOCAL_FILE.replace("weekly: szerda", "weekly: péntek"))
    await _setup(hass, place)
    assert _state_of(hass, "vegyes") == "2027-01-08"


@pytest.mark.parametrize(
    "answer",
    [
        {"exc": TimeoutError()},
        {"status": 500},
        {"text": "<html>"},
        {"text": LOCAL_FILE.replace("town: Körzetes", "town: Más")},
        {"text": LOCAL_FILE.replace("year: 2027", "year: 2026")},
        {"content": b"\xff\xfe"},
    ],
)
async def test_bad_download(hass, aioclient_mock, place, answer, hass_storage):
    """The known file stays, and nobody is alarmed on the card."""
    _publish(aioclient_mock, 2027, **answer)
    await _setup(hass, place)
    state = hass.states.get(_entity_id(hass, "next"))
    assert (state.state, state.attributes["source_available"]) == ("2027-01-06", True)
    assert "hulladeknaptar.calendars" not in hass_storage


async def test_setup_from_an_old_file(hass, source, aioclient_mock, local, freezer):
    """In the new year the folder may only have last year's file."""
    freezer.move_to("2028-01-05 12:00:00+01:00")
    result = await _next(hass, await _start(hass), {"town": "Körzetes"})
    assert (result["step_id"], result["errors"]) == ("user", {"base": "cannot_connect"})
    freezer.move_to("2028-01-05 14:00:00+01:00")
    text = LOCAL_FILE.replace("2027", "2028").replace("{1: [7]}, dates: {1: [9]}", "{1: [6]}").replace("Fő utca", "Új utca")
    _publish(aioclient_mock, 2028, text=text)
    result = await _next(hass, result, {"town": "Körzetes"})
    assert result["step_id"] == "street_or_district"
    [selector] = result["data_schema"].schema.values()
    assert "Új utca" in [option["value"] for option in selector.config["options"]]


async def test_downloads_go_with_the_last_place(hass, aioclient_mock, place, hass_storage):
    _publish(aioclient_mock, 2027, text=LOCAL_FILE)
    await _setup(hass, place)
    assert "hulladeknaptar.calendars" in hass_storage
    await hass.config_entries.async_remove(place.entry_id)
    assert "hulladeknaptar.calendars" not in hass_storage


async def test_out_by(hass, source, local, freezer):
    """The time of the town is offered for the reminder, and shown everywhere."""
    local.write_text(LOCAL_FILE.replace("collections:\n  fenyo", 'out_by: "4:00"\ncollections:\n  fenyo'), encoding="utf-8")
    result = await _next(hass, await _start(hass), {"town": "Körzetes"})
    result = await _next(hass, result, {"street": "Fő utca"})
    assert result["description_placeholders"] == {"out_by": "4:00"}
    offered = {str(key): (key.description or {}).get("suggested_value") for key in result["data_schema"].schema}
    assert (offered["evening"], offered["evening_time"]) == (True, "19:00:00")
    assert (offered["morning"], offered["morning_time"]) == (False, "03:45:00")
    result = await _next(hass, result, {**REMINDERS, "morning_time": "03:45:00"})
    await hass.async_block_till_done()
    entry = result["result"]
    state = hass.states.get(er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_next"))
    assert state.attributes["out_by"] == "4:00"
    freezer.move_to("2027-01-05 19:00:00+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    [shown] = hass.data["persistent_notification"].values()
    assert shown["message"] == "Put it out tonight: it has to be out by 4:00."
    options = hass.config_entries.options
    form = await options.async_configure((await options.async_init(entry.entry_id))["flow_id"], {"next_step_id": "reminders"})
    assert form["description_placeholders"] == {"out_by": "4:00"}


async def test_street_disappears(hass, place, local, freezer):
    await _setup(hass, place)
    await hass.config_entries.async_unload(place.entry_id)
    hass.data.pop("hulladeknaptar.local")
    local.write_text(LOCAL_FILE.replace("Fő utca", "Új utca"), encoding="utf-8")
    await _setup(hass, place)
    assert _issue(hass, "place_not_found")
    assert hass.states.get(_entity_id(hass, "next")).state == "2027-01-06"


async def test_broken_file(hass, source, local, caplog):
    (local.parent / "rossz.yaml").write_text("town: Rossz", encoding="utf-8")
    [selector] = (await _start(hass))["data_schema"].schema.values()
    assert "Rossz" not in [option["value"] for option in selector.config["options"]]
    assert "2027/rossz.yaml is not usable" in caplog.text


async def test_file_is_gone(hass, place, local):
    local.unlink()
    await _setup(hass, place)
    assert place.state is ConfigEntryState.LOADED
    assert hass.states.get(_entity_id(hass, "next")).state == "unknown"
    assert _issue(hass, "runs_out")


async def test_remove_last_vertikal_place(hass, source, entry, place, hass_storage):
    """The copy of VERTIKAL's file goes with its last place, the other source stays."""
    await _setup(hass, entry)
    assert "hulladeknaptar.source" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    assert "hulladeknaptar.source" not in hass_storage
    assert "hulladeknaptar.kor" in hass_storage
    assert place.state is ConfigEntryState.LOADED


@pytest.mark.parametrize(
    "data",
    [
        {"town": "A", "street": None, "district": None},
        {"town": "A", "street": "B", "district": "C"},
        {"source": "local", "town": "A", "street": None, "districts": ["C", "D"]},
    ],
)
def test_place_data(data):
    assert Place.from_data(data).as_data() == data


def test_every_kind_has_its_texts():
    icons = json.loads((ROOT / "icons.json").read_text())["entity"]["sensor"]
    card = (ROOT / "frontend/hulladeknaptar-card.js").read_text()
    on_card = re.findall(r"^  (\w+): \{ icon:", card, re.M)
    assert on_card == list(KINDS)
    for language in ("hu", "en"):
        names = json.loads((ROOT / f"translations/{language}.json").read_text())["entity"]["sensor"]
        assert set(KINDS) <= names.keys() & icons.keys() & TEXT[language].keys()
