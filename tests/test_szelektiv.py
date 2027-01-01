"""The calendars of Szelektív Nonprofit Kft."""

from datetime import date, datetime
from http import HTTPStatus

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hulladeknaptar.const import (
    CALENDAR_URL,
    DEFAULT_OPTIONS,
    DOMAIN,
    RETRY_INTERVAL,
    SZELEKTIV_LIST,
    SZELEKTIV_TOWN,
    URL,
)
from custom_components.hulladeknaptar.schedule import InvalidFile, Place, YearFile
from custom_components.hulladeknaptar.szelektiv import Item, parse, parse_calendars, parse_towns, read_pdf
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.helpers import entity_registry as er

from .szelektiv_pdf import GARDEN, SORTED, pdf, texts
from .test_bill import FILE_ID, upload  # noqa: F401 - a fixture

LIST = """<main><a href="/">Főoldal</a>
<a href="https://szelektivkft.hu/telepules/zsakfalva-1234" data-settlement-name="Zsákfalva"><strong>Zsákfalva</strong></a>
<a href="https://szelektivkft.hu/telepules/egyfalva" data-settlement-name="Egyfalva"><strong>Egyfalva</strong></a></main>"""
TOWN = SZELEKTIV_TOWN.format(slug="egyfalva")
FILE = "https://szelektivkft.hu/megtekintes/{}"


def _page(**calendars):
    links = "".join(
        f'<a class="document-link" href="{FILE.format(number)}"><span>Egyfalva – {year[1:]}. évi hulladéknaptár</span></a>'
        for year, number in calendars.items()
    )
    return f'<main><a href="{FILE.format(389)}"><span>Lakossági árak</span></a>{links}</main>'


def _items(**changes):
    return [Item(*piece) for piece in texts(**changes)]


@pytest.fixture(autouse=True)
def szelektiv_list(aioclient_mock):
    """Each test has its own list. VERTIKAL has nothing, except where a test asks for its file first."""


@pytest.fixture
def no_vertikal(aioclient_mock):
    """Egyfalva is in the file of VERTIKAL too."""
    for year in (2026, 2027, 2028):
        aioclient_mock.get(URL.format(year=year), status=HTTPStatus.NOT_FOUND)


@pytest.fixture
def site(aioclient_mock):
    aioclient_mock.get(SZELEKTIV_LIST, text=LIST)
    aioclient_mock.get(TOWN, text=_page(y2027=970, y2025=27))
    aioclient_mock.get(FILE.format(970), content=pdf(texts()))
    return aioclient_mock


@pytest.fixture
def town(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Egyfalva",
        data={"town": "Egyfalva", "street": None, "district": None, "provider": "szelektiv", "slug": "egyfalva"},
        options=DEFAULT_OPTIONS,
        entry_id="egy",
    )
    entry.add_to_hass(hass)
    return entry


def test_pdf():
    days = YearFile(parse(read_pdf(pdf(texts())), "Egyfalva", 2027), 2027).days(Place("Egyfalva"))
    assert [(d.month, str(d.day)) for d in days["szelektiv"]] == list(enumerate(SORTED, 1))
    assert days["fenyo"] == [date(2027, 1, 13), date(2027, 1, 27), date(2027, 2, 10)]
    assert days["zold"][:2] == [date(2027, 3, 3), date(2027, 4, 7)]
    assert len(days["zold"]) == 10
    assert len(days["vegyes"]) == 52
    assert days["vegyes"][0] == date(2027, 1, 7)
    assert {d.weekday() for d in days["vegyes"]} == {3}


@pytest.mark.parametrize(
    ("trees", "garden", "fenyo"),
    [
        ("A januári zöldhulladékgyűjtés során kizárólag a mentes fenyőfákat szállítjuk el.", 210, [113, 127]),
        ("A januári zöldhulladékgyűjtés során elszállítjuk a kizárólag mentes fenyőfákat is.", 113, [113, 127]),
        ("", 113, []),
    ],
)
def test_trees(trees, garden, fenyo):
    days = parse(_items(trees=trees), "Egyfalva", 2027)["sch"][0]["d"]
    assert days["z"][0] == garden
    assert days["f"] == fenyo


def test_other_layout():
    """The day on a line of its own, semicolons, a remark in the row, and a comma at the end."""
    items = _items(weekday="", sorted_days=["04;18", *(f"{int(day):02}," for day in SORTED[1:])])
    items += [Item(141, 119, "Csütörtök"), Item(161.7, 163, "Fenyőfa szállítás")]
    days = parse(items, "Egyfalva", 2027)["sch"][0]["d"]
    assert days["s"][:3] == [104, 118, 222]
    assert days["v"][0] == 107


@pytest.mark.parametrize(
    "items",
    [
        [],
        _items(town="Másfalva"),
        _items(year=2026),
        _items(weekday="hétfő, kedd"),
        _items(weekday="hétfő") + [Item(232, 133.4, ", péntek")],
        _items(weekday=""),
        _items(sorted_days=["31", "31", *SORTED[2:]]),  # no such day
        _items(sorted_days=["1822", *SORTED[1:]]),
        _items(sorted_days=["18*", *SORTED[1:]]),
        _items(sorted_days=["22,18", *SORTED[1:]]),
        _items(sorted_days=[*SORTED[1:], SORTED[0]]),  # under the wrong months
        _items(garden=[None] * 6 + GARDEN[6:]),
        _items() + [Item(105.4, 150, "szelektív 2. körzet")],
        _items() + [Item(182, 198, "20")],  # may be one number in two pieces
        [i for i in _items() if i.text != "Május"],
    ],
)
def test_refused(items):
    with pytest.raises(InvalidFile):
        parse(items, "Egyfalva", 2027)


@pytest.mark.parametrize("content", [b"", b"<html>", b"%PDF-1.7 broken"])
def test_not_pdf(content):
    with pytest.raises(InvalidFile):
        read_pdf(content)


def test_pages():
    assert parse_towns(LIST) == {"Zsákfalva": "zsakfalva-1234", "Egyfalva": "egyfalva"}
    other = '<a href="https://example.com/megtekintes/1">2027. évi hulladéknaptár</a>'
    assert parse_calendars(_page(y2027=970, y2026=202) + other) == {2027: [FILE.format(970)], 2026: [FILE.format(202)]}


async def _choose(hass, town):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"town": town})


async def test_setup(hass, no_vertikal, site, freezer, hass_storage):
    freezer.move_to("2026-12-31 08:00:00+01:00")
    result = await _choose(hass, "Egyfalva")
    assert result["step_id"] == "reminders"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {k: v for k, v in DEFAULT_OPTIONS.items() if k != "targets"}
    )
    await hass.async_block_till_done()
    assert result["title"] == "Egyfalva"
    assert result["data"]["slug"] == "egyfalva"
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    state = hass.states.get(er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_next"))
    assert state.state == "2027-01-07"
    assert state.attributes["kinds"] == ["vegyes"]
    assert state.attributes["dates"]["fenyo"] == "2027-01-13"
    assert state.attributes["attribution"] == "Szelektív Nonprofit Kft."
    assert state.attributes["source_available"] is True
    assert (await _choose(hass, "Egyfalva"))["reason"] == "already_configured"
    await hass.config_entries.async_remove(entry.entry_id)
    assert not [key for key in hass_storage if key.startswith(DOMAIN)]


@pytest.mark.parametrize(
    ("page", "content", "error"),
    [
        ({"text": _page(y2025=27)}, b"", "no_calendar"),
        ({"text": _page(y2027=970)}, pdf(texts(weekday="hétfő, kedd")), "not_understood"),
        ({"status": 500}, b"", "cannot_connect"),
    ],
    ids=["no_calendar", "not_understood", "not_reachable"],
)
async def test_no_usable_calendar(hass, no_vertikal, aioclient_mock, freezer, hass_storage, page, content, error):
    freezer.move_to("2027-01-02 12:00:00+01:00")
    aioclient_mock.get(SZELEKTIV_LIST, text=LIST)
    aioclient_mock.get(TOWN, **page)
    aioclient_mock.get(FILE.format(970), content=content)
    assert (await _choose(hass, "Egyfalva"))["errors"] == {"base": error}
    assert not [key for key in hass_storage if key.startswith(f"{DOMAIN}.szelektiv")]


async def test_no_list(hass, source, aioclient_mock, freezer):
    """The towns of the others can still be chosen."""
    freezer.move_to("2027-01-02 12:00:00+01:00")
    aioclient_mock.get(SZELEKTIV_LIST, exc=TimeoutError)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["errors"] == {"base": "unavailable"}
    assert result["description_placeholders"]["missing"] == "Szelektív Nonprofit Kft."
    assert (await _choose(hass, "Egyfalva"))["step_id"] == "reminders"


@pytest.mark.parametrize(
    ("page", "content", "used"),
    [
        ({"text": _page(y2027=970)}, pdf(texts()), {"provider": "szelektiv", "slug": "egyfalva"}),
        ({"text": _page(y2027=970)}, pdf(texts(weekday="hétfő, kedd")), {"source": "local"}),
        ({"text": _page()}, b"", {"source": "local"}),
        ({"exc": TimeoutError}, b"", {"source": "local"}),
    ],
    ids=["understood", "not_understood", "no_calendar", "not_reachable"],
)
async def test_file_in_place_of_the_site(hass, no_vertikal, aioclient_mock, calendars, freezer, page, content, used):
    """A town that has a file too: the file is for when the site cannot tell the days."""
    freezer.move_to("2027-01-02 12:00:00+01:00")
    (calendars / "2027").mkdir()
    (calendars / "2027" / "egyfalva.yaml").write_text(
        "town: Egyfalva\nyear: 2027\nprovider: Minta\npage: https://example.com\ncollections: {vegyes: {weekly: kedd}}\n",
        encoding="utf-8",
    )
    aioclient_mock.get(CALENDAR_URL.format(year=2027, name="egyfalva"), status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(SZELEKTIV_LIST, text=LIST)
    aioclient_mock.get(TOWN, **page)
    aioclient_mock.get(FILE.format(970), content=content)
    result = await _choose(hass, "Egyfalva")
    assert result["step_id"] == "reminders"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {k: v for k, v in DEFAULT_OPTIONS.items() if k != "targets"}
    )
    assert result["data"].items() >= used.items()
    await hass.async_block_till_done()
    assert result["result"].state is ConfigEntryState.LOADED


def test_place_of_an_earlier_version(town):
    """What the version with the menu of the providers saved is still read, and written the same way."""
    place = Place.from_data(town.data)
    assert (place.source, place.slug) == ("szelektiv", "egyfalva")
    assert place.as_data() == town.data
    assert place.unique_id == "szelektiv|egyfalva"


async def test_updates(hass, site, town, freezer):
    """The PDF is downloaded again when its address changes or after a week; a bad one does not replace the good copy."""

    def downloads():
        return [str(call[1]).rpartition("/")[2] for call in site.mock_calls if "/megtekintes/" in str(call[1])]

    async def refresh(now):
        freezer.move_to(now)
        await town.runtime_data.async_refresh()

    freezer.move_to("2027-01-04 12:00:00+01:00")
    await hass.config_entries.async_setup(town.entry_id)
    await refresh("2027-01-05 00:00:00+01:00")
    assert downloads() == ["970"]
    assert town.runtime_data.source.last_sync == datetime.fromisoformat("2027-01-05 00:00:00+01:00")
    await refresh("2027-01-12 00:00:00+01:00")
    assert downloads() == ["970", "970"]

    site.clear_requests()
    site.get(TOWN, text=_page(y2027=971))
    site.get(FILE.format(971), content=b"broken")
    for hour in (12, 13):
        await refresh(f"2027-01-12 {hour}:00:00+01:00")
        assert downloads() == ["971"]
        assert town.runtime_data.source.available is False
        assert town.runtime_data.update_interval == RETRY_INTERVAL
        assert town.runtime_data.next_pickup.day == date(2027, 1, 13)

    site.clear_requests()
    site.get(TOWN, text=_page(y2027=972))
    site.get(FILE.format(972), content=pdf(texts(weekday="kedd")))
    await refresh("2027-01-12 14:00:00+01:00")
    assert town.runtime_data.source.available is True
    assert town.runtime_data.next_pickup.day == date(2027, 1, 12)


async def test_both_providers(hass, source, site, entry, freezer, hass_storage):
    """Removing the last place of VERTIKAL Group removes only its own copy."""
    freezer.move_to("2027-01-04 12:00:00+01:00")
    other = MockConfigEntry(
        domain=DOMAIN, title="Egyfalva", options=DEFAULT_OPTIONS, entry_id="masik",
        data={"town": "Egyfalva", "street": None, "district": None, "provider": "szelektiv", "slug": "egyfalva"},
    )  # fmt: skip
    other.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.next_pickup.day == date(2027, 1, 5)
    assert other.runtime_data.next_pickup.day == date(2027, 1, 7)
    await hass.config_entries.async_remove(entry.entry_id)
    assert sorted(key for key in hass_storage if key.startswith(DOMAIN)) == [f"{DOMAIN}.masik", f"{DOMAIN}.szelektiv.egyfalva"]


async def test_bill(hass, site, town, freezer, upload):  # noqa: F811
    """The bills work here too: the coming one is counted from the weekly days."""
    freezer.move_to("2027-02-01 12:00:00+01:00")
    assert await hass.config_entries.async_setup(town.entry_id)
    options = hass.config_entries.options
    flow = (await options.async_init(town.entry_id))["flow_id"]
    await options.async_configure(flow, {"next_step_id": "bill"})
    assert (await options.async_configure(flow, {"bill": FILE_ID}))["step_id"] == "confirm"
    await options.async_configure(flow, {})
    await hass.async_block_till_done()
    state = hass.states.get(er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "egy_bill"))
    assert state.state == "5715"  # the 12 Thursdays of the first quarter, 375 Ft each, and VAT
    assert state.attributes["period"]["done"] == 4
    assert state.attributes["last_bill"]["gross"] == 6191
