"""The file format."""

from datetime import date

import pytest

from custom_components.hulladeknaptar.schedule import InvalidFile, Place, PlaceNotFound, YearFile, next_of_kind, pickups

from .conftest import DATA

FILE = YearFile(DATA, 2027)


def test_lookup():
    assert FILE.towns == ["Egyfalva", "Utcás"]
    assert FILE.streets("Egyfalva") == []
    assert FILE.streets("Utcás")[:2] == ["Fő utca", "Tó utca"]
    assert FILE.districts("Utcás", "Tó utca") == ["Falu", "Társasházak"]
    assert FILE.days(Place("Utcás", "Fő utca"))["vegyes"] == [date(2027, 1, 4), date(2027, 1, 7)]
    assert FILE.days(Place("Utcás", "Tó utca", ("Falu",))) == FILE.days(Place("Egyfalva"))


@pytest.mark.parametrize(
    "place",
    [Place("Nincs"), Place("Utcás"), Place("Utcás", "Nincs"), Place("Utcás", "Tó utca"), Place("Utcás", "Tó utca", ("Más",))],
)
def test_not_found(place):
    with pytest.raises(PlaceNotFound):
        FILE.days(place)


@pytest.mark.parametrize("data", [None, [], {}, {"year": 2026, "towns": [], "sch": []}, {**DATA, "sch": [{"d": {"v": [1399]}}]}])
def test_invalid(data):
    with pytest.raises(InvalidFile):
        YearFile(data, 2027)


def test_pickups():
    days = FILE.days(Place("Egyfalva"))
    assert next_of_kind(days, "vegyes", date(2027, 1, 5)) == date(2027, 1, 5)
    assert next_of_kind(days, "fenyo", date(2027, 1, 9)) is None
    found = pickups(days, date(2027, 1, 5), date(2027, 1, 12))
    assert [(p.day.day, p.kinds) for p in found] == [(5, ["vegyes", "szelektiv"]), (8, ["fenyo"])]
