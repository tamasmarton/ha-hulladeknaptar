"""The calendar files of the towns: the format, and the ones that come with the integration."""

from datetime import date
from pathlib import Path

import pytest

from custom_components.hulladeknaptar.calendar_file import TownCalendar
from custom_components.hulladeknaptar.schedule import InvalidFile, Place, PlaceNotFound

from .conftest import LOCAL_FILE

FOLDER = Path(__file__).parent.parent / "custom_components/hulladeknaptar/calendars"
FILES = sorted(FOLDER.glob("*/*"))
HEAD = "town: Falu\nyear: 2027\nprovider: Minta\npage: https://example.com\n"
CALENDAR = TownCalendar.from_text(LOCAL_FILE)


def _place(street=None, *districts):
    return Place("Körzetes", street, districts, "local")


def test_simple_town():
    calendar = TownCalendar.from_text(HEAD + "collections: {vegyes: {weekly: kedd}, papir: {dates: {2: [4], 1: [21, 7]}}}")
    assert calendar.streets("Falu") == []
    assert calendar.questions("Falu", None) == []
    days = calendar.days(Place("Falu", source="local"))
    assert list(days) == ["vegyes", "papir"]
    assert len(days["vegyes"]) == 52
    assert days["papir"] == [date(2027, 1, 7), date(2027, 1, 21), date(2027, 2, 4)]


def test_every_week_of_a_long_year():
    calendar = TownCalendar.from_text(HEAD + "collections: {vegyes: {weekly: péntek}}")
    days = calendar.days(Place("Falu"))["vegyes"]
    assert (len(days), days[0], days[-1]) == (53, date(2027, 1, 1), date(2027, 12, 31))


def test_except_and_extra_day():
    assert CALENDAR.days(_place("Ág utca"))["vegyes"][:2] == [date(2027, 1, 9), date(2027, 1, 14)]


def test_streets_are_in_hungarian_order():
    assert CALENDAR.streets("Körzetes") == ["Ág utca", "Fő utca", "Hosszú utca", "Kettős utca", "Tó utca"]


@pytest.mark.parametrize(
    ("street", "asked"),
    [
        ("Fő utca", []),  # the same district everywhere
        ("Hosszú utca", [["Észak: 1. szakasz", "Dél: 2. szakasz"]]),
        ("Kettős utca", [["Észak", "Dél"]]),
        ("Tó utca", [["I. (szerda): páros oldal", "II. (csütörtök)"]]),  # nothing is known of the other side
        (None, [["I. (szerda)", "II. (csütörtök)"], ["Észak", "Dél"]]),
    ],
)
def test_questions(street, asked):
    assert [list(q.districts.values()) for q in CALENDAR.questions("Körzetes", street)] == asked


def test_days_by_street_and_district():
    assert CALENDAR.days(_place("Fő utca"))["papir"] == [date(2027, 1, 6)]
    assert CALENDAR.days(_place("Hosszú utca", "Észak"))["papir"] == [date(2027, 1, 7)]
    days = CALENDAR.days(_place(None, "II. (csütörtök)", "Dél"))
    assert (days["vegyes"][0], days["papir"], days["fenyo"]) == (date(2027, 1, 9), [date(2027, 1, 6)], [date(2027, 1, 8)])
    # What was chosen earlier does not matter once the street decides
    assert CALENDAR.days(_place("Fő utca", "Észak")) == CALENDAR.days(_place("Fő utca"))


@pytest.mark.parametrize("place", [_place(), _place("Nincs"), _place("Hosszú utca"), _place("Hosszú utca", "Megszűnt")])
def test_not_found(place):
    with pytest.raises(PlaceNotFound):
        CALENDAR.days(place)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "expected keys and values"),
        (LOCAL_FILE + 'out_by: "25:00"', "expected a time"),
        (LOCAL_FILE + "out_by: 4:00", "out_by: expected a non-empty str"),  # YAML reads it as a number without quotes
        ("a: [", "not a valid YAML"),
        (HEAD, "neither collections nor zonings"),
        (HEAD + "colections: {}", "unknown key: colections"),
        (HEAD + "town: Másik", "'town' is there twice"),
        (HEAD + "collections: {vegyes: {weekly: kedd}, lom: {weekly: kedd}}", "unknown kind: lom"),
        (HEAD + "collections: {vegyes: {weekly: Kedd}}", "weekly: Kedd"),
        (HEAD + "collections: {vegyes: {dates: {2: [29]}}}", "month 2, day 29"),
        (HEAD + "collections: {vegyes: {dates: {január: [7]}}}", "month január"),
        (HEAD + "collections: {vegyes: {dates: {1: [7, 7]}}}", "twice: 2027-01-07"),
        (HEAD + "collections: {vegyes: {dates: {1: 7}}}", "expected a list"),
        (HEAD + "collections: {vegyes: {dates: {1: []}}}", "no days"),
        (HEAD + "collections: {vegyes: {weekly: kedd, except: {1: [6]}}}", "not a collection day anyway"),
        (HEAD.replace("https://", "") + "collections: {vegyes: {weekly: kedd}}", "web address"),
        (LOCAL_FILE.replace("name: Dél", "name: I. (szerda)"), "more than one district has this name"),
        (LOCAL_FILE.replace("{fenyo:", "{vegyes:").replace("fenyo:", "vegyes:"), "in more than one zoning: vegyes"),
    ],
)
def test_invalid(text, message):
    with pytest.raises(InvalidFile, match=message):
        TownCalendar.from_text(text)


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.name}")
def test_the_files(path):
    calendar = TownCalendar.from_text(path.read_text(encoding="utf-8"))
    assert path.suffix == ".yaml"
    assert path.parent.name == str(calendar.year)


def test_one_file_for_a_town_and_year():
    towns = [(c.town, c.year) for path in FILES for c in [TownCalendar.from_text(path.read_text(encoding="utf-8"))]]
    assert len(set(towns)) == len(towns)


def test_pecel():
    """Checked by hand against the provider's PDF."""
    calendar = TownCalendar.from_text((FOLDER / "2027/pecel.yaml").read_text(encoding="utf-8"))

    def days(street, *districts):
        return calendar.days(Place("Pécel", street, districts, "local"))

    ady = days("Ady Endre utca")
    assert ady["vegyes"][0] == date(2027, 1, 6)
    assert ady["szelektiv"][:3] == [date(2027, 1, 7), date(2027, 1, 21), date(2027, 2, 4)]
    assert ady["fenyo"] == [date(2027, 1, 14), date(2027, 1, 28), date(2027, 2, 11), date(2027, 2, 25)]
    assert ady["zold"][0] == date(2027, 3, 11)
    pesti = days("Pesti út")
    assert (pesti["vegyes"][0], pesti["szelektiv"][0], pesti["fenyo"][0]) == (
        date(2027, 1, 6), date(2027, 1, 8), date(2027, 1, 1),
    )  # fmt: skip
    assert (days("Tulipán utca")["vegyes"][0], days("Tulipán utca")["szelektiv"][0]) == (date(2027, 1, 7), date(2027, 1, 7))
    assert (days("Bem utca")["vegyes"][0], days("Bem utca")["szelektiv"][0]) == (date(2027, 1, 7), date(2027, 1, 8))
    [question] = calendar.questions("Pécel", "József Attila utca")
    assert list(question.districts) == ["Szelektív 1. (csütörtök)", "Szelektív 2. (péntek)"]
