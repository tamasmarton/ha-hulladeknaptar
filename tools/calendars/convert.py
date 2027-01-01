"""Makes a calendar file of a town from the provider's PDF or text, and checks the files.

    python tools/calendars/convert.py convert calendar.pdf     # the layouts of DTkH, and of MOHU Budapest for Pécel
    python tools/calendars/convert.py prompt calendar.pdf      # any other: a prompt for a language model of your choice
    python tools/calendars/convert.py check [file.yaml ...]    # all the files without an argument

Needs Python 3.13 or newer, and: pip install pyyaml pypdf pdfplumber
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import difflib
import importlib
from pathlib import Path
import re
import sys
from types import ModuleType

import yaml

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "custom_components" / "hulladeknaptar"
CALENDARS = PACKAGE / "calendars"
GUIDE = ROOT / "docs" / "naptar-hozzaadasa.md"


def _package_module(name: str) -> ModuleType:
    """A module of the integration without its __init__, which needs Home Assistant."""
    if "_hulladeknaptar" not in sys.modules:
        package = ModuleType("_hulladeknaptar")
        package.__path__ = [str(PACKAGE)]
        sys.modules["_hulladeknaptar"] = package
    return importlib.import_module(f"_hulladeknaptar.{name}")


calendar_file = _package_module("calendar_file")
InvalidFile = _package_module("schedule").InvalidFile
WEEKDAYS = calendar_file.WEEKDAYS

WEEKDAY = "|".join(day.upper() for day in WEEKDAYS)
TITLE = re.compile(r"(\d{4})\. évi hulladéknaptár\s*-\s*(.+)")
DTKH_TITLE = re.compile(r"(\d{4})\. évi hulladéknaptár [-–] (.+)")
MONTHS = "Január Február Március Április Május Június Július Augusztus Szeptember Október November December"
# "PÉCEL I. körzet - vegyes hulladék SZERDA", "PÉCEL - szelektív hulladék PÉNTEK (Szelektív 2.)"
HEADING = re.compile(
    rf"(?P<town>.+?)(?: (?P<name>\S+ körzet))? - (?P<kind>vegyes|szelektív) hulladék (?P<day>{WEEKDAY})(?: \((?P<label>.+)\))?"
)
# The cells next to the streets
AFTER_STREETS = re.compile(r"minden hét|a hulladéknaptárban|Vegyes hulladékgyűjtési nap")
# "Szerda", "Hétfő, Kedd, Szerda", or by parts of the town: "Gomba - Szerda Gomba Tópart - Hétfő"
DTKH_GENERAL = re.compile(r"Vegyes hulladékgyűjtési nap:(.+?)Szolgáltató elérhetősége", re.DOTALL)
DTKH_DAY = re.compile(rf"(?:(?P<part>\S.*?) - )?(?P<day>{'|'.join(WEEKDAYS)})(?:,|\s|$)\s*", re.IGNORECASE)
DTKH_KINDS = {
    "szelektív": "szelektiv",
    "szelektív hulladék": "szelektiv",
    "műanyag": "muanyag",
    "papír": "papir",
    "zöld": "zold",
    "zöldhulladék": "zold",
    "fenyőgyűjtés": "fenyo",
}
ONLY_TREES = "januári / februári zöldhulladékgyűjtés során kizárólag"
DTKH_ONLY_TREES = "januári zöldhulladékgyűjtés során kizárólag"


class NotUnderstood(Exception):
    """The text is not in the layout we know. Nothing is guessed."""


def read_text(path: Path) -> str:
    """The text of a PDF or a text file."""
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8")
    from pypdf import PdfReader

    text = "\n".join(page.extract_text() for page in PdfReader(path).pages)
    if not text.strip():
        raise NotUnderstood("the PDF has no text, it is probably a scanned picture")
    return text


def read_tables(path: Path) -> list[list[list[str]]]:
    """The tables of a PDF by their ruling lines, so that an empty month stays in its place."""
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        return [
            [[" ".join((cell or "").split()) for cell in row] for row in table]
            for page in pdf.pages
            for table in page.extract_tables()
        ]


def _row(cells: str, year: int) -> tuple[str, dict[int, list[int]]]:
    """The weekday and the days of a row of the table: "7, 21 4, 18 ..." has twelve months, and all are on one weekday."""
    months = re.split(r"(?<!,)\s+", cells.strip())
    if len(months) != 12:
        raise NotUnderstood(f"a row has {len(months)} months instead of 12: {cells}")
    try:
        days = {i: [int(n) for n in month.split(",")] for i, month in enumerate(months, 1)}
        weekdays = {date(year, month, day).weekday() for month, numbers in days.items() for day in numbers}
    except ValueError as err:
        raise NotUnderstood(f"a row has something else than days: {cells}") from err
    if len(weekdays) != 1:
        raise NotUnderstood(f"the days of a row are not on the same weekday: {cells}")
    return WEEKDAYS[weekdays.pop()], days


def _streets(lines: list[str]) -> list[str]:
    text = ""
    for line in lines:
        # A line may end inside a name with a hyphen: "Bajcsy-" + "Zsilinszky utca"
        text += line if re.search(r"\S-$", text) else f" {line}"
    text = re.sub(r"\(\s+", "(", " ".join(text.split()))
    return [street for part in re.split(r" - (?![^(]*\))", text) if (street := part.strip(" -"))]


def parse_mohu_budapest(text: str) -> dict:
    """The calendar in the layout of MOHU Budapest."""
    lines = [line for raw in text.splitlines() if (line := " ".join(raw.split()))]
    titles = {m.groups() for line in lines if (m := TITLE.fullmatch(line))}
    if len(titles) != 1 or not any(MONTHS in line for line in lines):
        raise NotUnderstood("this is not the layout of MOHU Budapest")
    year, town = int((title := titles.pop())[0]), title[1]

    rows: dict[str, dict[str, dict[int, list[int]]]] = {"szelektív": {}, "zöldhulladék": {}}
    for line in lines:
        if m := re.fullmatch(r"(szelektív|zöldhulladék) (\d.*)", line):
            weekday, days = _row(m[2], year)
            if weekday in rows[m[1]]:
                raise NotUnderstood(f"two rows of {m[1]} on {weekday}")
            rows[m[1]][weekday] = days

    general, recycling = [], []
    for i, line in enumerate(lines):
        if not (m := HEADING.fullmatch(line)):
            continue
        end = next(
            (j for j in range(i + 1, len(lines)) if AFTER_STREETS.match(lines[j]) or HEADING.fullmatch(lines[j])), len(lines)
        )
        weekday = m["day"].lower()
        name = f"{m['label'] or m['name'] or m['kind'].capitalize()} ({weekday})"
        if not (streets := _streets(lines[i + 1 : end])):
            raise NotUnderstood(f"no streets under {line}")
        if m["kind"] == "vegyes":
            general.append({"name": name, "collections": {"vegyes": {"weekly": weekday}}, "streets": streets})
            continue
        if weekday not in rows["szelektív"] or weekday not in rows["zöldhulladék"]:
            raise NotUnderstood(f"the table has no row for {line}")
        green, trees = dict(rows["zöldhulladék"][weekday]), {}
        if ONLY_TREES in " ".join(lines):
            trees = {month: green.pop(month) for month in (1, 2)}
        collections = {"szelektiv": {"dates": rows["szelektív"][weekday]}, "zold": {"dates": green}}
        if trees:
            collections["fenyo"] = {"dates": trees}
        recycling.append({"name": name, "collections": collections, "streets": streets})
    if not general or len(recycling) != len(rows["szelektív"]):
        raise NotUnderstood("the districts do not match the rows of the table")
    return {
        "town": town,
        "year": year,
        "provider": "MOHU Budapest",
        "page": "https://www.mohubudapest.hu",
        "zonings": [
            {"name": "Vegyes hulladék", "districts": general},
            {"name": "Szelektív és zöldhulladék", "districts": recycling},
        ],
    }


def _dtkh_rows(tables: list[list[list[str]]], only_trees: bool) -> dict[str, dict[str, dict]]:
    """{part of the town or weekday: {kind: {"dates": {month: [day, ...]}}}}."""
    parts: dict[str, dict[str, dict]] = {}
    part = ""
    for header, *rows in tables:
        if header[2:] != MONTHS.split():
            raise NotUnderstood(f"a table has other columns: {header}")
        for name, label, *cells in rows:
            part = name or part
            if not (kind := DTKH_KINDS.get(label.lower())):
                raise NotUnderstood(f"unknown kind of waste: {label}")
            if odd := [cell for cell in cells if not re.fullmatch(r"[\d ,.;]*", cell)]:
                raise NotUnderstood(f"{part}, {label}: something else than days: {odd[0]}")
            if kind in parts.setdefault(part, {}):
                raise NotUnderstood(f"{part}: {label} is there twice")
            dates = {i: [int(n) for n in re.findall(r"\d+", cell)] for i, cell in enumerate(cells, 1) if cell}
            if dates:
                parts[part][kind] = {"dates": dates}
    for kinds in parts.values():
        # Where the paper has its own days, "szelektív" is the rest
        if "papir" in kinds and "szelektiv" in kinds:
            kinds["muanyag"] = kinds.pop("szelektiv")
        if only_trees and (january := kinds.get("zold", {"dates": {}})["dates"].pop(1, [])):
            trees = kinds.setdefault("fenyo", {"dates": {}})["dates"]
            trees[1] = sorted({*trees.get(1, []), *january})
    return parts


def parse_dtkh(text: str, tables: list[list[list[str]]]) -> dict:
    """The calendar in the layout of DTkH."""
    titles = {(m[1], m[2]) for line in text.splitlines() if (m := DTKH_TITLE.fullmatch(" ".join(line.split())))}
    general = DTKH_GENERAL.search(text)
    if len(titles) != 1 or not general or not tables:
        raise NotUnderstood("this is not the layout of DTkH")
    year, town = titles.pop()
    listed = " ".join(general[1].split())
    if DTKH_DAY.sub("", listed):
        raise NotUnderstood(f"the days of the general waste: {listed}")
    days = [(m["part"], m["day"].lower()) for m in DTKH_DAY.finditer(listed)]
    parts = _dtkh_rows(tables, DTKH_ONLY_TREES in " ".join(text.split()))

    data: dict = {"town": town, "year": int(year), "provider": "DTkH", "page": "https://www.dtkh.hu/telepules"}
    if len(parts) == 1:
        [data["collections"]] = parts.values()
        if days == [(None, days[0][1])]:
            data["collections"] = {"vegyes": {"weekly": days[0][1]}, **data["collections"]}
            return data
        districts = [
            {"name": f"{part} ({day})" if part else day.capitalize(), "collections": {"vegyes": {"weekly": day}}}
            for part, day in days
        ]
        data["zonings"] = [{"name": "Vegyes hulladék", "districts": districts}]
        return data
    by_day = [(day.capitalize(), day) for _, day in days]
    if not (list(parts) == [part for part, _ in days] or list(parts) == [name for name, _ in by_day]):
        raise NotUnderstood(f"the parts of the town do not match: {', '.join(parts)}; {listed}")
    named = days[0][0] is not None
    data["zonings"] = [
        {
            "name": "Településrész" if named else "A vegyes hulladék napja",
            "districts": [
                {"name": f"{name} ({day})" if named else name, "collections": {"vegyes": {"weekly": day}, **parts[name]}}
                for name, day in (days if named else by_day)
            ],
        }
    ]
    return data


class _Dumper(yaml.SafeDumper):
    """Days in one line, lists indented."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        super().increase_indent(flow, False)


_Dumper.add_representer(
    list, lambda dumper, data: dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=isinstance(data[0], int))
)


def dump(data: dict) -> str:
    """The text of the file."""
    # Copied days would become YAML anchors
    _Dumper.ignore_aliases = lambda self, data: True
    return yaml.dump(data, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000)


def target(calendar) -> Path:
    """Where the file belongs."""
    return CALENDARS / str(calendar.year) / f"{calendar_file.file_name(calendar.town)}.yaml"


def irregular(days: list[date]) -> list[date]:
    """The days that break the rhythm of the others: another weekday, or not every second, fourth week. Maybe a typing error."""
    weekday = Counter(day.weekday() for day in days).most_common(1)[0][0]
    found = [day for day in days if day.weekday() != weekday]
    regular = [day for day in days if day not in found]
    gaps = [(after - before).days for before, after in zip(regular, regular[1:], strict=False)]
    if gaps:
        usual = Counter(gaps).most_common(1)[0][0]
        found += [day for day, gap in zip(regular[1:], gaps, strict=True) if gap % usual and usual % gap == 0]
    return sorted(found)


def remarks(calendar) -> list[str]:
    """What is allowed but suspicious: irregular days, and streets that one zoning has and another does not, usually a
    different spelling."""
    found = []
    for zoning in calendar.zonings:
        for district in zoning.districts:
            for kind, dates in district.days.items():
                if kind != "fenyo" and (odd := irregular(dates)):
                    found.append(f"{district.name or calendar.town}: {kind}: irregular: {', '.join(map(str, odd))}")
    named = [(z, {s for d in z.districts for s in d.streets}) for z in calendar.zonings]
    named = [(z, streets) for z, streets in named if streets]
    for zoning, streets in named:
        for other, others in named:
            for street in sorted(streets - others, key=calendar_file.sort_key):
                near = difflib.get_close_matches(street, others - streets, 1, 0.8)
                hint = f" (the same as {near[0]!r}?)" if near else ""
                found.append(f"{street!r} is in {zoning.name!r} but not in {other.name!r}{hint}")
    return found


def check(paths: list[Path]) -> bool:
    """Print what is wrong; True when the files can be used."""
    good = True
    for path in paths:
        try:
            calendar = calendar_file.TownCalendar.from_text(path.read_text(encoding="utf-8"))
            if (place := target(calendar)) != path.resolve():
                raise InvalidFile(f"the file should be {place.relative_to(ROOT)}")
        except (InvalidFile, OSError, UnicodeDecodeError) as err:
            print(f"✗ {path}: {err}")
            good = False
            continue
        print(f"✓ {path}: {calendar.town}, {calendar.year}, {len(calendar.streets(calendar.town))} streets")
        for zoning in calendar.zonings:
            for district in zoning.districts:
                days = ", ".join(f"{kind} {len(dates)}" for kind, dates in district.days.items())
                print(f"    {zoning.name} / {district.name or '-'}: {days} days")
        for remark in remarks(calendar):
            print(f"  ? {remark}")
    return good


def main() -> int:
    """Run a command."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    convert = commands.add_parser("convert", help="make a calendar file")
    convert.add_argument("file", type=Path)
    convert.add_argument("--source", help="the address of the original, for the comment in the file")
    convert.add_argument("--force", action="store_true", help="replace the file that is there")
    commands.add_parser("prompt", help="print a prompt for a language model").add_argument("file", type=Path)
    commands.add_parser("check", help="check calendar files").add_argument("files", type=Path, nargs="*")
    args = parser.parse_args()

    if args.command == "check":
        return 0 if check(args.files or sorted(CALENDARS.glob("*/*.yaml"))) else 1
    try:
        text = read_text(args.file)
        if args.command == "prompt":
            print(
                "Az alábbi leírás szerint készíts naptárfájlt a végén lévő szövegből. Csak a YAML-t add vissza. Ami a szövegből "
                "nem derül ki egyértelműen, azt ne találd ki, hanem írd YAML-megjegyzésbe.\n\n"
                f"=== LEÍRÁS ===\n{GUIDE.read_text(encoding='utf-8')}\n=== SZÖVEG ===\n{text}"
            )
            return 0
        data = parse_dtkh(text, read_tables(args.file)) if "dtkh.hu" in text else parse_mohu_budapest(text)
        result = (f"# Forrás: {args.source}\n" if args.source else "") + dump(data)
        calendar = calendar_file.TownCalendar.from_text(result)
    except (NotUnderstood, InvalidFile) as err:
        print(f"✗ {args.file}: {err}\nTry: python tools/calendars/convert.py prompt {args.file}", file=sys.stderr)
        return 1
    path = target(calendar)
    if path.exists() and not args.force:
        print(f"✗ {path} is there already; --force replaces it", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result, encoding="utf-8")
    check([path])
    return 0


if __name__ == "__main__":
    sys.exit(main())
