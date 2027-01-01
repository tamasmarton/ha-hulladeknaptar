"""The script that makes a calendar file, on made-up calendars in the layouts of MOHU Budapest and DTkH."""

from datetime import date
import importlib.util
from pathlib import Path

import pytest

from custom_components.hulladeknaptar.calendar_file import TownCalendar

SCRIPT = Path(__file__).parent.parent / "tools/calendars/convert.py"
spec = importlib.util.spec_from_file_location("convert", SCRIPT)
convert = importlib.util.module_from_spec(spec)
spec.loader.exec_module(convert)

THURSDAY = "7, 21 4, 18 4, 18 1, 15, 29 13, 27 10, 24 8, 22 5, 19 2, 16, 30 14, 28 11, 25 9, 23"
FRIDAY = "8, 22 5, 19 5, 19 2, 16, 30 14, 28 11, 25 9, 23 6, 20 3, 17 1, 15, 29 12, 26 10, 24"
TEXT = f"""2027. évi hulladéknaptár - Mintaváros
A januári / februári zöldhulladékgyűjtés során kizárólag a fenyőfákat szállítjuk el.
Településrész Hulladék típusa Január Február Március Április Május Június Július Augusztus Szeptember Október November December
szelektív {THURSDAY}
zöldhulladék     {THURSDAY}
szelektív {FRIDAY}
zöldhulladék {FRIDAY}
2027. évi hulladéknaptár - Mintaváros
MINTAVÁROS I. körzet - vegyes hulladék SZERDA
Fő utca - Bajcsy-
Zsilinszky utca - Hosszú
utca - Tó utca ( Fő utca - Kis utca közötti
rész) - Kati-major
minden hét
SZERDA
MINTAVÁROS - szelektív hulladék CSÜTÖRTÖK (Szelektív 1.)
Fő utca - Kati-major
MINTAVÁROS - szelektív hulladék PÉNTEK (Szelektív 2.)
Hosszú utca
- Tó utca
a hulladéknaptárban
"""


def test_convert():
    calendar = TownCalendar.from_text(convert.dump(convert.parse_mohu_budapest(TEXT)))
    assert (calendar.town, calendar.year) == ("Mintaváros", 2027)
    general, recycling = calendar.zonings
    assert general.districts[0].name == "I. körzet (szerda)"
    assert general.districts[0].streets == {
        "Fő utca": None, "Bajcsy-Zsilinszky utca": None, "Hosszú utca": None,
        "Tó utca": "Fő utca - Kis utca közötti rész", "Kati-major": None,
    }  # fmt: skip
    first, second = recycling.districts
    assert (first.name, list(first.streets)) == ("Szelektív 1. (csütörtök)", ["Fő utca", "Kati-major"])
    assert (second.name, list(second.streets)) == ("Szelektív 2. (péntek)", ["Hosszú utca", "Tó utca"])
    assert {d.month for d in first.days["fenyo"]} == {1, 2}
    assert min(first.days["zold"]).month == 3
    assert convert.target(calendar).parts[-2:] == ("2027", "mintavaros.yaml")


def test_remarks():
    text = TEXT.replace("Szelektív 1.)\nFő utca", "Szelektív 1.)\nFö utca")
    calendar = TownCalendar.from_text(convert.dump(convert.parse_mohu_budapest(text)))
    assert "'Fő utca' is in 'Vegyes hulladék' but not in 'Szelektív és zöldhulladék' (the same as 'Fö utca'?)" in convert.remarks(
        calendar
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("évi hulladéknaptár", "évi naptár"),
        (f"szelektív {THURSDAY}", f"szelektív {THURSDAY[:-6]}"),  # a month is missing
        (f"szelektív {THURSDAY}", f"szelektív 8{THURSDAY[1:]}"),  # a day is not a Thursday
        (f"szelektív {FRIDAY}\n", ""),
        ("MINTAVÁROS I. körzet - vegyes hulladék SZERDA", ""),
        ("CSÜTÖRTÖK (Szelektív 1.)", "HÉTFŐ (Szelektív 1.)"),
    ],
)
def test_not_understood(old, new):
    with pytest.raises(convert.NotUnderstood):
        convert.parse_mohu_budapest(TEXT.replace(old, new))


DTKH = """2027. évi hulladéknaptár – Mintafalva
Vegyes hulladékgyűjtési nap: {days}
Szolgáltató elérhetősége: www.dtkh.hu
"""
HEADER = ["Településrész", "Hulladék típusa", *convert.MONTHS.split()]
PAPER = ["", "papír", *["7"] * 2, *[""] * 10]
OTHER = ["", "szelektív", *["21"] * 2, *[""] * 10]
GREEN = ["", "zöldhulladék", "", "", "4, 18", *[""] * 9]


def _dtkh(days, *rows):
    data = convert.parse_dtkh(DTKH.format(days=days), [[HEADER, *rows]])
    return TownCalendar.from_text(convert.dump(data))


def test_dtkh_town():
    calendar = _dtkh("Kedd", ["Mintafalva", *OTHER[1:]], GREEN)
    assert (calendar.town, calendar.provider) == ("Mintafalva", "DTkH")
    [zoning] = calendar.zonings
    days = zoning.districts[0].days
    assert list(days) == ["vegyes", "szelektiv", "zold"]
    assert days["vegyes"][0] == date(2027, 1, 5)
    assert days["zold"] == [date(2027, 3, 4), date(2027, 3, 18)]  # the empty months stay in their place


def test_dtkh_only_trees_in_january():
    text = DTKH.format(days="Kedd") + "A januári zöldhulladékgyűjtés során kizárólag a fenyőfákat szállítjuk el."
    rows = [["Mintafalva", "zöldhulladék", "14", "11", *[""] * 10], ["", "fenyőgyűjtés", "14, 28", *[""] * 11]]
    collections = convert.parse_dtkh(text, [[HEADER, *rows]])["collections"]
    assert collections["zold"] == {"dates": {2: [11]}}
    assert collections["fenyo"] == {"dates": {1: [14, 28]}}


def test_dtkh_paper_apart():
    calendar = _dtkh("Kedd", ["Mintafalva", *PAPER[1:]], OTHER)
    assert calendar.zonings[0].districts[0].days["muanyag"][0] == date(2027, 1, 21)


def test_dtkh_by_weekday():
    [zoning] = _dtkh("Kedd, Szerda", ["Kedd", *OTHER[1:]], ["Szerda", *GREEN[1:]]).zonings
    assert [(d.name, list(d.days)) for d in zoning.districts] == [
        ("Kedd", ["vegyes", "szelektiv"]),
        ("Szerda", ["vegyes", "zold"]),
    ]


def test_dtkh_by_part():
    [zoning] = _dtkh("Mintafalva - Kedd Tópart - Hétfő", ["Mintafalva", *OTHER[1:]], ["Tópart", *GREEN[1:]]).zonings
    assert [d.name for d in zoning.districts] == ["Mintafalva (kedd)", "Tópart (hétfő)"]


def test_dtkh_only_the_general_waste_differs():
    town, general = _dtkh("Kedd, Szerda", ["Mintafalva", *OTHER[1:]]).zonings
    assert list(town.districts[0].days) == ["szelektiv"]
    assert [d.name for d in general.districts] == ["Kedd", "Szerda"]


@pytest.mark.parametrize(
    ("days", "rows"),
    [
        ("Kedd vagy szerda", [["Mintafalva", *OTHER[1:]]]),
        ("Kedd, Szerda", [["Kedd", *OTHER[1:]], ["Péntek", *OTHER[1:]]]),
        ("Kedd", [["Mintafalva", "üveg", *OTHER[2:]]]),
        ("Kedd", [["Mintafalva", *OTHER[1:-1], "hetente"]]),
        ("Kedd", [["Mintafalva", *OTHER[1:]], OTHER]),
    ],
)
def test_dtkh_not_understood(days, rows):
    with pytest.raises(convert.NotUnderstood):
        _dtkh(days, *rows)


def test_irregular():
    days = [date(2027, 1, 7), date(2027, 1, 21), date(2027, 2, 4), date(2027, 2, 18)]
    assert convert.irregular(days) == []
    assert convert.irregular([*days[:3], date(2027, 2, 17)]) == [date(2027, 2, 17)]
    assert convert.irregular([*days, date(2027, 2, 25)]) == [date(2027, 2, 25)]
