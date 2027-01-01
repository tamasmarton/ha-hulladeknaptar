"""Budaörs: MOHU Budapest's site tells the days of one street at a time, for about five weeks ahead."""

from __future__ import annotations

from datetime import date, datetime
from html import unescape
import re
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import LOGGER, OUT_BY
from .schedule import Days, InvalidFile, Place, PlaceNotFound, Question

MOHU = "mohu"
TOWN = "Budaörs"
MOHU_PAGE = "https://mohubudapest.hu/hulladeknaptar-budaors"
PARTIAL = "ajax/budaorsResults"
HEADERS = {
    "X-OCTOBER-REQUEST-HANDLER": "onSearch",
    "X-OCTOBER-REQUEST-PARTIALS": PARTIAL,
    "X-Requested-With": "XMLHttpRequest",
}
SERVICES = {"Kommunális": "vegyes", "Szelektív": "szelektiv", "Zöld": "zold"}
TIMEOUT = ClientTimeout(total=30)

_SELECT = re.compile(r'<select[^>]*\bid="publicPlaces".*?</select>', re.DOTALL)
_OPTION = re.compile(r'<option\s+value="([^"]*)"')
_ROW = re.compile(r"<td>\s*(\d{4})\.(\d\d)\.(\d\d)\.?\s*</td>\s*<td>(.*?)</td>", re.DOTALL)
_SERVICE = re.compile(r"<div[^>]*>(.*?)</div>", re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def read_streets(page: str) -> list[str]:
    """The streets of the search form."""
    form = _SELECT.search(page)
    streets = [unescape(value).strip() for value in _OPTION.findall(form[0])] if form else []
    if not (found := list(dict.fromkeys(s for s in streets if s and s != "false"))):
        raise InvalidFile("no streets on the page")
    return found


def read_days(data: Any) -> dict[date, list[str]]:
    """Every listed day with what is taken then; empty when the site does not know the street."""
    try:
        text = data[PARTIAL]
        days = {date(int(y), int(m), int(d)): _kinds(cell) for y, m, d, cell in _ROW.findall(text)}
    except (KeyError, TypeError, ValueError) as err:
        raise InvalidFile(f"unknown format: {err!r}") from err
    if not days and "Nincs adat" not in text:
        raise InvalidFile("unknown format: no days")
    if days and not any(days.values()):  # no street is without a collection for weeks: do not drop the known days
        raise InvalidFile("no collections on any day")
    return days


def _kinds(cell: str) -> list[str]:
    labels = [unescape(_TAG.sub("", service)).strip() for service in _SERVICE.findall(cell)]
    if unknown := [label for label in labels if label not in SERVICES]:
        LOGGER.warning("Unknown collection in the calendar of %s: %s", TOWN, ", ".join(unknown))
    return [SERVICES[label] for label in labels if label in SERVICES]


class MohuCalendar:
    """The streets of the town for the setup, or the listed days of one street in one year."""

    street_required = True

    def __init__(self, listed: dict[date, list[str]] | None = None) -> None:
        """Keep the days."""
        self.names: list[str] = []
        self._listed = listed or {}

    def streets(self, town: str) -> list[str]:
        """The streets, once they are loaded."""
        return self.names

    def questions(self, town: str, street: str | None) -> list[Question]:
        """The street decides everything."""
        return []

    def days(self, place: Place) -> Days:
        """The listed days of the street."""
        if not self._listed:
            raise PlaceNotFound(place.name)
        return {kind: sorted(d for d, kinds in self._listed.items() if kind in kinds) for kind in SERVICES.values()}


class MohuSource:
    """Not shared: each place asks for its own street."""

    key = MOHU
    name = "MOHU Budapest"
    slug = None
    kinds = tuple(SERVICES.values())
    online = True
    rolling = True

    def __init__(self, hass: HomeAssistant) -> None:
        """Start without days; the coordinator of the place keeps them."""
        self._hass = hass
        self._calendar = MohuCalendar()
        self._listed: dict[date, list[str]] = {}
        self.available = True
        self.last_sync: datetime | None = None

    async def async_check(self, place: Place | None = None) -> None:
        """Ask for the days of the place. Without one there is nothing to ask."""
        if place is None:
            return
        try:
            session = async_get_clientsession(self._hass)
            form = {"publicPlace": place.street or ""}
            async with session.post(MOHU_PAGE, data=form, headers=HEADERS, timeout=TIMEOUT) as response:
                response.raise_for_status()
                self._listed = read_days(await response.json(content_type=None))
        except (ClientError, TimeoutError, ValueError, InvalidFile) as err:
            if self.available:
                LOGGER.warning(
                    "The calendar of %s is not available, using the saved days: %s", TOWN, str(err) or type(err).__name__
                )
            self.available = False
        else:
            self.available = True
            self.last_sync = dt_util.utcnow()

    async def async_prepare(self, town: str) -> str | None:
        """Load the streets."""
        try:
            async with async_get_clientsession(self._hass).get(MOHU_PAGE, timeout=TIMEOUT) as response:
                response.raise_for_status()
                self._calendar.names = read_streets(await response.text())
        except (ClientError, TimeoutError, ValueError, InvalidFile) as err:
            LOGGER.warning("The streets of %s are not available: %s", TOWN, str(err) or type(err).__name__)
            return "cannot_connect"
        return None

    def towns(self) -> dict[str, MohuCalendar]:
        """The only one; its streets are loaded when it is chosen."""
        return {TOWN: self._calendar}

    @property
    def first_day(self) -> date | None:
        """Where the listed days start; those before it are not on the site any more."""
        return min(self._listed, default=None)

    def years(self, place: Place) -> dict[int, MohuCalendar]:
        """The listed days by year; an empty calendar when the site does not know the street."""
        if self.last_sync is None:
            return {}
        years = {day.year for day in self._listed} or {dt_util.now().year}
        return {y: MohuCalendar({day: kinds for day, kinds in self._listed.items() if day.year == y}) for y in years}

    def credit(self, place: Place) -> tuple[str, str]:
        """Who publishes the days, and where."""
        return self.name, MOHU_PAGE

    def out_by(self, place: Place) -> str:
        """The same everywhere."""
        return OUT_BY
