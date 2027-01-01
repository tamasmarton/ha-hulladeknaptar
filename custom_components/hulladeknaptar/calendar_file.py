"""The calendar of a town in a text file: calendars/<year>/<town>.yaml. The format is described in docs/naptar-hozzaadasa.md.

Strict on purpose: a mistyped key or an impossible day is refused with a message for the one who writes the file. It does not
need Home Assistant, so tools/calendars/convert.py checks the files with the same code.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from datetime import date, timedelta
import re
from typing import Any
import unicodedata

import yaml

from .const import KINDS, OUT_BY
from .schedule import Days, InvalidFile, Place, PlaceNotFound, Question

WEEKDAYS = ["hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap"]
TIME = re.compile(r"(1?\d|2[0-3]):[0-5]\d")
SECTION = re.compile(r"(.+?)\s*\((.+)\)")


class _Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):  # the fast one, where there is one
    """Refuses a key that is there twice; YAML would silently keep the last one."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        """Read a mapping."""
        keys = [self.construct_object(key, deep=True) for key, _ in node.value]
        if twice := [key for i, key in enumerate(keys) if key in keys[:i]]:
            raise InvalidFile(f"line {node.start_mark.line + 1}: {twice[0]!r} is there twice")
        return super().construct_mapping(node, deep)


@dataclass(frozen=True, slots=True)
class District:
    """A part of the town with its own days. The value of a street is the section that belongs here; None for all of it."""

    name: str
    days: Days
    streets: dict[str, str | None]


@dataclass(frozen=True, slots=True)
class Zoning:
    """A way the town is divided for some kinds of waste. The kinds may be divided differently, each group by its own zoning."""

    name: str
    districts: list[District]

    def candidates(self, street: str | None) -> list[District]:
        """The districts a street may belong to; a single one is certain."""
        if len(self.districts) == 1:
            return self.districts
        found = [d for d in self.districts if street in d.streets]
        # Of a street that is missing, or has only a section listed, the rest may be anywhere
        if not found or (len(found) == 1 and found[0].streets[street or ""]):
            return self.districts
        return found


def _fields(data: Any, where: str, required: dict[str, type], optional: dict[str, type]) -> dict[str, Any]:
    """A mapping with only these keys."""
    if not isinstance(data, dict):
        raise InvalidFile(f"{where}: expected keys and values")
    known = required | optional
    if unknown := [str(key) for key in data if key not in known]:
        raise InvalidFile(f"{where}: unknown key: {', '.join(unknown)}")
    if missing := [key for key in required if key not in data]:
        raise InvalidFile(f"{where}: missing: {', '.join(missing)}")
    for key, value in data.items():
        if not isinstance(value, known[key]) or isinstance(value, bool) or value in ("", [], {}):
            raise InvalidFile(f"{where}: {key}: expected a non-empty {known[key].__name__}")
    return data


class TownCalendar:
    """One year of one town."""

    street_required = False

    def __init__(self, data: Any) -> None:
        """Check the content of the file and index it."""
        fields = _fields(
            data,
            "file",
            {"town": str, "year": int, "provider": str, "page": str},
            {"out_by": str, "collections": dict, "zonings": list},
        )
        self.town: str = fields["town"]
        self.year: int = fields["year"]
        self.provider: str = fields["provider"]
        self.page: str = fields["page"]
        if not 2000 <= self.year <= 2100:
            raise InvalidFile(f"file: year: {self.year}")
        if not self.page.startswith(("https://", "http://")):
            raise InvalidFile("file: page: expected a web address")
        self.out_by: str = fields.get("out_by", OUT_BY)
        if not TIME.fullmatch(self.out_by):
            raise InvalidFile(f'file: out_by: {self.out_by}: expected a time, like "4:00"')
        self.zonings: list[Zoning] = []
        if "collections" in fields:
            self.zonings.append(Zoning(self.town, [District("", self._days(fields["collections"], "file"), {})]))
        self.zonings += [self._zoning(item, f"zoning {i}") for i, item in enumerate(fields.get("zonings", []), 1)]
        if not self.zonings:
            raise InvalidFile("file: there are neither collections nor zonings")
        kinds = [kind for zoning in self.zonings for kind in {k for d in zoning.districts for k in d.days}]
        if twice := {kind for kind in kinds if kinds.count(kind) > 1}:
            raise InvalidFile(f"in more than one zoning: {', '.join(sorted(twice))}")
        names = [d.name for zoning in self.zonings for d in zoning.districts]
        if twice := {name for name in names if names.count(name) > 1}:
            raise InvalidFile(f"more than one district has this name: {', '.join(sorted(twice))}")

    @classmethod
    def from_text(cls, text: str) -> TownCalendar:
        """Read the text of a file."""
        try:
            return cls(yaml.load(text, _Loader))  # noqa: S506 - a safe loader
        except (yaml.YAMLError, ValueError, TypeError) as err:
            raise InvalidFile(f"not a valid YAML file: {err}") from err

    def _zoning(self, data: Any, where: str) -> Zoning:
        fields = _fields(data, where, {"name": str, "districts": list}, {})
        where = fields["name"]
        return Zoning(where, [self._district(item, f"{where}, district {i}") for i, item in enumerate(fields["districts"], 1)])

    def _district(self, data: Any, where: str) -> District:
        fields = _fields(data, where, {"name": str, "collections": dict}, {"streets": list})
        streets: dict[str, str | None] = {}
        for item in fields.get("streets", []):
            if not isinstance(item, str):
                raise InvalidFile(f"{fields['name']}: streets: {item!r} is not a name")
            name, section = m.groups() if (m := SECTION.fullmatch(item)) else (item, None)
            if name in streets:  # several sections of the street, or all of it
                before = streets[name]
                section = f"{before}; {section}" if before and section else None
            streets[name] = section
        return District(fields["name"], self._days(fields["collections"], fields["name"]), streets)

    def _days(self, data: dict[Any, Any], where: str) -> Days:
        if unknown := [str(kind) for kind in data if kind not in KINDS]:
            raise InvalidFile(f"{where}: unknown kind: {', '.join(unknown)} (known: {', '.join(KINDS)})")
        return {kind: self._kind_days(data[kind], f"{where}: {kind}") for kind in KINDS if kind in data}

    def _kind_days(self, data: Any, where: str) -> list[date]:
        fields = _fields(data, where, {}, {"weekly": str, "dates": dict, "except": dict})
        days: set[date] = set()
        if weekly := fields.get("weekly"):
            if weekly not in WEEKDAYS:
                raise InvalidFile(f"{where}: weekly: {weekly} (known: {', '.join(WEEKDAYS)})")
            first = date(self.year, 1, 1)
            first += timedelta(days=(WEEKDAYS.index(weekly) - first.weekday()) % 7)
            days = {d for week in range(53) if (d := first + timedelta(weeks=week)).year == self.year}
        days |= self._dates(fields.get("dates", {}), f"{where}: dates")
        without = self._dates(fields.get("except", {}), f"{where}: except")
        if unknown := without - days:
            raise InvalidFile(f"{where}: except: not a collection day anyway: {min(unknown)}")
        if not days - without:
            raise InvalidFile(f"{where}: there are no days")
        return sorted(days - without)

    def _dates(self, data: dict[Any, Any], where: str) -> set[date]:
        """{month: [day, ...]}."""
        found: set[date] = set()
        for month, numbers in data.items():
            if not isinstance(numbers, list):
                raise InvalidFile(f"{where}: {month}: expected a list of days, like [7, 21]")
            for number in numbers:
                try:
                    day = date(self.year, month, number)
                except (TypeError, ValueError) as err:
                    raise InvalidFile(f"{where}: there is no such day: month {month}, day {number}") from err
                if day in found:
                    raise InvalidFile(f"{where}: twice: {day}")
                found.add(day)
        return found

    def streets(self, town: str) -> list[str]:
        """The streets of every zoning together."""
        return sorted({s for z in self.zonings for d in z.districts for s in d.streets}, key=sort_key)

    def questions(self, town: str, street: str | None) -> list[Question]:
        """One for each zoning where the street does not decide."""
        about = f"{town}, {street}" if street else town
        return [
            Question(
                f"{about} – {zoning.name}",
                {d.name: f"{d.name}: {section}" if (section := d.streets.get(street or "")) else d.name for d in found},
            )
            for zoning in self.zonings
            if len(found := zoning.candidates(street)) > 1
        ]

    def days(self, place: Place) -> Days:
        """The days of the place's district in every zoning."""
        days: Days = {}
        for zoning in self.zonings:
            found = zoning.candidates(place.street)
            if len(found) > 1:
                found = [d for d in found if d.name in place.districts]
            if len(found) != 1:
                raise PlaceNotFound(place.name)
            days |= found[0].days
        return days


def file_name(town: str) -> str:
    """The name of a town's file, without the extension."""
    plain = unicodedata.normalize("NFKD", town.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


_BASE = str.maketrans("áéíóöőúüű", "aeiooouuu")


def sort_key(name: str) -> tuple[str, str]:
    """Close enough to the Hungarian alphabetical order: Á is next to A, not after Z."""
    return name.casefold().translate(_BASE), name
