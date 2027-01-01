"""The days of a place, and VERTIKAL's yearly file: what is in it and how a place is looked up.

{"year": 2027,
 "towns": [{"n": town, "s": district index} or {"n": town, "u": [[street, [district index, ...]], ...]}],
 "sch": [{"k": district name, "d": {"v" | "s" | "z" | "f": [month * 100 + day, ...]}}]}
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from .const import (
    CONF_DISTRICT,
    CONF_DISTRICTS,
    CONF_PROVIDER,
    CONF_SLUG,
    CONF_SOURCE,
    CONF_STREET,
    CONF_TOWN,
    KINDS,
    PROVIDER_SZELEKTIV,
    VERTIKAL_KINDS,
)

type Days = dict[str, list[date]]


class InvalidFile(Exception):
    """The file is not in the format we know."""


class PlaceNotFound(Exception):
    """The file does not have the town, the street or the district."""


VERTIKAL = "vertikal"


@dataclass(frozen=True, slots=True)
class Place:
    """Where the bins are.

    The street is None where the town has a single calendar, or where it is not on the list. The districts are only those the
    street does not decide.
    """

    town: str
    street: str | None = None
    districts: tuple[str, ...] = ()
    source: str = VERTIKAL
    slug: str | None = None  # the address of the town's page, where the source needs it

    @property
    def name(self) -> str:
        """Name for people."""
        return f"{self.town}, {self.street}" if self.street else self.town

    @property
    def unique_id(self) -> str:
        """The same place cannot be added twice."""
        if self.source == VERTIKAL:
            return "|".join((self.town, self.street or "", *(self.districts or ("",))))
        if self.source == PROVIDER_SZELEKTIV:
            return f"{PROVIDER_SZELEKTIV}|{self.slug}"
        return "|".join((self.source, self.town, self.street or "", *self.districts))

    def as_data(self) -> dict[str, Any]:
        """For the config entry. The places of VERTIKAL and Szelektív keep the format they had before there were more sources."""
        if self.source in (VERTIKAL, PROVIDER_SZELEKTIV):
            district = self.districts[0] if self.districts else None
            data = {CONF_TOWN: self.town, CONF_STREET: self.street, CONF_DISTRICT: district}
            return data | ({CONF_PROVIDER: self.source, CONF_SLUG: self.slug} if self.slug else {})
        return {
            CONF_SOURCE: self.source,
            CONF_TOWN: self.town,
            CONF_STREET: self.street,
            CONF_DISTRICTS: list(self.districts),
        }

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> Place:
        """From the config entry."""
        district = data.get(CONF_DISTRICT)
        districts = tuple(data.get(CONF_DISTRICTS) or ([district] if district else []))
        source = data.get(CONF_SOURCE) or data.get(CONF_PROVIDER) or VERTIKAL
        return cls(data[CONF_TOWN], data.get(CONF_STREET), districts, source, data.get(CONF_SLUG))


@dataclass(frozen=True, slots=True)
class Question:
    """What the street does not decide: the districts to choose from, by name, and how to show each."""

    about: str
    districts: dict[str, str]


class YearCalendar(Protocol):
    """One year of one or more towns, whatever it is read from."""

    street_required: bool

    def streets(self, town: str) -> list[str]:
        """Streets of a town; empty where they do not matter or are not known."""

    def questions(self, town: str, street: str | None) -> list[Question]:
        """What is still to be asked, once the street is known."""

    def days(self, place: Place) -> Days:
        """The collection days of a place, for the kinds that are collected there. Raises PlaceNotFound."""


class YearFile:
    """One year of VERTIKAL's calendar."""

    street_required = True

    def __init__(self, data: Any, year: int) -> None:
        """Check the shape of the file and index it."""
        try:
            if data["year"] != year:
                raise InvalidFile(f"the file of {year} is about {data['year']}")
            self.year = year
            self._towns: dict[str, int | dict[str, list[int]]] = {
                t["n"]: {street: list(ids) for street, ids in t["u"]} if "u" in t else int(t["s"]) for t in data["towns"]
            }
            self._districts: list[tuple[str, Days]] = [
                (s.get("k", ""), {kind: self._dates(s["d"].get(key, [])) for kind, key in VERTIKAL_KINDS.items()})
                for s in data["sch"]
            ]
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise InvalidFile(f"unknown format: {err!r}") from err

    def _dates(self, numbers: list[int]) -> list[date]:
        return sorted(date(self.year, n // 100, n % 100) for n in numbers)

    @property
    def towns(self) -> list[str]:
        """All the towns."""
        return list(self._towns)

    def streets(self, town: str) -> list[str]:
        """Streets of a town; empty where the whole town has the same days."""
        entry = self._towns.get(town)
        return list(entry) if isinstance(entry, dict) else []

    def districts(self, town: str, street: str) -> list[str]:
        """Districts of a street: more than one where, for example, the blocks of flats have other days."""
        entry = self._towns.get(town)
        ids = entry.get(street, []) if isinstance(entry, dict) else []
        return [self._districts[i][0] for i in ids]

    def questions(self, town: str, street: str | None) -> list[Question]:
        """The district, in the few streets with more than one."""
        districts = self.districts(town, street) if street else []
        return [Question(f"{town}, {street}", {d: d for d in districts})] if len(districts) > 1 else []

    def days(self, place: Place) -> Days:
        """The collection days of a place."""
        entry = self._towns.get(place.town)
        if entry is None:
            raise PlaceNotFound(place.name)
        if isinstance(entry, int):
            ids = [entry]
        elif place.street is None or place.street not in entry:
            raise PlaceNotFound(place.name)
        else:
            ids = entry[place.street]
            if len(ids) > 1:
                ids = [i for i in ids if self._districts[i][0] in place.districts]
        try:
            if len(ids) != 1 or ids[0] < 0:
                raise PlaceNotFound(place.name)
            return self._districts[ids[0]][1]
        except IndexError as err:
            raise PlaceNotFound(place.name) from err


@dataclass(frozen=True, slots=True)
class Pickup:
    """A day something is taken."""

    day: date
    kinds: list[str]


def next_of_kind(days: Days, kind: str, today: date) -> date | None:
    """The next day of a kind; today counts."""
    return next((d for d in days.get(kind, []) if d >= today), None)


def pickups(days: Days, start: date, end: date | None = None) -> list[Pickup]:
    """The collections from start until end (exclusive)."""
    found = sorted({d for dates in days.values() for d in dates if d >= start and (end is None or d < end)})
    return [Pickup(d, [k for k in KINDS if d in days.get(k, [])]) for d in found]
