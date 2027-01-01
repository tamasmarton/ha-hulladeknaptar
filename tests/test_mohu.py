"""Budaörs, from the site of MOHU Budapest."""

from dataclasses import replace
from datetime import date

from aiohttp import ClientError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hulladeknaptar.bill import Bill
from custom_components.hulladeknaptar.const import DEFAULT_OPTIONS, DOMAIN
from custom_components.hulladeknaptar.mohu import MOHU_PAGE, PARTIAL, read_days, read_streets
from custom_components.hulladeknaptar.schedule import InvalidFile
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.helpers import entity_registry as er, issue_registry as ir

PAGE = """<select class="x"><option value="Másik lista">Másik lista</option></select>
<select class="form-control" id="publicPlaces" name="publicPlace">
  <option value="false">Kérem, válasszon utcát!</option>
  <option value="Acél utca" >Acél utca</option><option value="Ady E. utca" >Ady E. utca</option>
  <option value="K&eacute;k k&ouml;z">Kék köz</option><option value="Acél utca">Acél utca</option>
  <option value="Tó utca">Tó utca</option><option value="Zöld utca">Zöld utca</option>
</select>"""
ICON = '<i class="fas fa-trash fa-lg mr-2"></i>'
REMINDERS = {k: v for k, v in DEFAULT_OPTIONS.items() if k != "targets"}


def answer(**days):
    """The site's answer: d20270107="Kommunális Zöld"."""
    rows = "".join(
        f"""<tr><td>Nap</td>
            <td>{day[1:5]}.{day[5:7]}.{day[7:]}</td>
            <td>{" ".join(f'<div class="x">{ICON}{name}</div>' for name in names.split())}</td></tr>"""
        for day, names in days.items()
    )
    return {PARTIAL: f"<table>{rows}</table>"}


WEEKS = answer(
    d20261228="", d20261231="Kommunális Szelektív", d20270101="", d20270107="Kommunális Zöld", d20270114="Kommunális Szelektív"
)
UNKNOWN = {PARTIAL: '<div class="col-12 mt-4"><div>Nincs adat</div></div>'}


@pytest.fixture(autouse=True)
def _now(freezer):
    freezer.move_to("2026-12-30 12:00:00+01:00")


@pytest.fixture
def place(hass):
    """A street of the town."""
    data = {"source": "mohu", "town": "Budaörs", "street": "Acél utca", "districts": []}
    entry = MockConfigEntry(domain=DOMAIN, title="Budaörs, Acél utca", data=data, options=DEFAULT_OPTIONS, entry_id="bo")
    entry.add_to_hass(hass)
    return entry


async def _setup(hass, entry):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _state(hass, key):
    return hass.states.get(er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"bo_{key}"))


def _answers(aioclient_mock, **kwargs):
    aioclient_mock.clear_requests()
    aioclient_mock.post(MOHU_PAGE, **kwargs)


def test_read_streets():
    assert read_streets(PAGE) == ["Acél utca", "Ady E. utca", "Kék köz", "Tó utca", "Zöld utca"]
    with pytest.raises(InvalidFile):
        read_streets("<html>Karbantartás</html>")


def test_read_days(caplog):
    days = read_days(answer(d20270107="Kommunális Zöld", d20270108="", d20270109="Fenyőfa Szelektív"))
    assert days == {date(2027, 1, 7): ["vegyes", "zold"], date(2027, 1, 8): [], date(2027, 1, 9): ["szelektiv"]}
    assert "Fenyőfa" in caplog.text
    assert read_days(UNKNOWN) == {}


@pytest.mark.parametrize(
    "data",
    [None, [], {}, {PARTIAL: None}, {PARTIAL: "<p>Hiba</p>"}, answer(d20271301="Zöld"), answer(d20270107="", d20270108="")],
)
def test_unknown_format(data):
    with pytest.raises(InvalidFile):
        read_days(data)


async def test_config_flow(hass, source, aioclient_mock):
    """The site is asked for the streets only when the town is chosen."""
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert not any(str(call[1]) == MOHU_PAGE for call in aioclient_mock.mock_calls)
    aioclient_mock.get(MOHU_PAGE, exc=TimeoutError())
    result = await flow.async_configure(result["flow_id"], {"town": "Budaörs"})
    assert (result["step_id"], result["errors"]) == ("user", {"base": "cannot_connect"})
    aioclient_mock.clear_requests()
    aioclient_mock.get(MOHU_PAGE, text=PAGE)
    result = await flow.async_configure(result["flow_id"], {"town": "Budaörs"})
    assert result["step_id"] == "street"
    result = await flow.async_configure(result["flow_id"], {"street": "Nincs utca"})
    assert result["errors"] == {"street": "not_in_list"}
    result = await flow.async_configure(result["flow_id"], {"street": "Kék köz"})
    aioclient_mock.post(MOHU_PAGE, json=WEEKS)
    result = await flow.async_configure(result["flow_id"], REMINDERS)
    assert result["title"] == "Budaörs, Kék köz"
    assert result["data"] == {"source": "mohu", "town": "Budaörs", "street": "Kék köz", "districts": []}


async def test_sensors(hass, aioclient_mock, place):
    aioclient_mock.post(MOHU_PAGE, json=WEEKS)
    await _setup(hass, place)
    [call] = aioclient_mock.mock_calls
    assert call[2] == {"publicPlace": "Acél utca"}
    state = _state(hass, "next")
    assert state.state == "2026-12-31"
    assert state.attributes["dates"] == {"vegyes": "2026-12-31", "szelektiv": "2026-12-31", "zold": "2027-01-07"}
    assert state.attributes["attribution"] == "MOHU Budapest"
    assert _state(hass, "last_sync").state != "unknown"


async def test_window_moves(hass, aioclient_mock, place, freezer):
    """The days that are gone from the site are kept, the coming ones are replaced, over New Year too."""
    aioclient_mock.post(MOHU_PAGE, json=WEEKS)
    await _setup(hass, place)
    freezer.move_to("2027-01-12 12:00:00+01:00")
    _answers(aioclient_mock, json=answer(d20270111="", d20270115="Kommunális", d20270122="Kommunális"))
    await place.runtime_data.async_refresh()
    assert place.runtime_data.data["vegyes"] == [
        date(2026, 12, 31), date(2027, 1, 7), date(2027, 1, 15), date(2027, 1, 22),
    ]  # fmt: skip
    assert place.runtime_data.data["szelektiv"] == [date(2026, 12, 31)]


@pytest.mark.parametrize("failure", [{"exc": ClientError()}, {"exc": TimeoutError()}, {"status": 500}, {"text": "<html>"}])
async def test_site_lost(hass, aioclient_mock, place, failure):
    """The known days stay, also after a restart."""
    aioclient_mock.post(MOHU_PAGE, json=WEEKS)
    await _setup(hass, place)
    _answers(aioclient_mock, **failure)
    await place.runtime_data.async_refresh()
    assert _state(hass, "next").attributes["source_available"] is False
    await hass.config_entries.async_reload(place.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "next").state == "2026-12-31"
    assert not ir.async_get(hass).async_get_issue(DOMAIN, "place_not_found_bo")


async def test_first_start_without_the_site(hass, aioclient_mock, place):
    aioclient_mock.post(MOHU_PAGE, exc=TimeoutError())
    await _setup(hass, place)
    assert place.state is ConfigEntryState.SETUP_RETRY


async def test_street_disappears(hass, aioclient_mock, place):
    aioclient_mock.post(MOHU_PAGE, json=WEEKS)
    await _setup(hass, place)
    _answers(aioclient_mock, json=UNKNOWN)
    await place.runtime_data.async_refresh()
    assert ir.async_get(hass).async_get_issue(DOMAIN, "place_not_found_bo")
    assert _state(hass, "next").state == "2026-12-31"


async def test_bill_does_not_count_a_part_of_the_quarter(hass, aioclient_mock, place, freezer):
    """The few known weeks would give a much too low bill."""
    freezer.move_to("2027-01-12 12:00:00+01:00")
    aioclient_mock.post(MOHU_PAGE, json=answer(d20270114="Kommunális"))
    await _setup(hass, place)
    bill = Bill(
        start=date(2026, 10, 1), end=date(2026, 12, 31), issued=date(2027, 1, 5), due=date(2027, 2, 7),
        litres=120, count=13, unit_price="375.00", vat=27, gross=6191, payable=6191,
    )  # fmt: skip
    place.runtime_data.bills = [bill]
    period = place.runtime_data.bill_summary["period"]
    assert (period["count"], period["expected"]) == (None, None)
    place.runtime_data.bills = [replace(bill, calendar_year=2027, weekday=3)]
    assert place.runtime_data.bill_summary["period"]["count"] == 12
