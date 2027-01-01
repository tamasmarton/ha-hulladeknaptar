"""Where the calendars come from. A new online source is a class with these members and a line in SOURCES."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from datetime import date, datetime
from typing import Protocol

from homeassistant.core import HomeAssistant, callback

from .const import PROVIDER_SZELEKTIV
from .local import LOCAL, async_get_local
from .mohu import MOHU, MohuSource
from .schedule import VERTIKAL, Place, YearCalendar
from .source import async_get_source
from .szelektiv import SzelektivSource


class CalendarSource(Protocol):
    """A source of calendars. Its places may share it."""

    key: str
    name: str  # who publishes the calendars; empty when it depends on the town
    slug: str | None  # the address of the town's page, for the place to keep; known when the town is prepared
    kinds: Collection[str]  # those that every place of the source has, even in a year without a day
    online: bool  # False when new days only come with a new version of the integration
    available: bool
    last_sync: datetime | None

    rolling: bool  # True when only the coming weeks are published, not whole years
    first_day: date | None  # the first day published by a rolling source; the earlier known ones are kept

    async def async_check(self, place: Place | None = None) -> None:
        """See if there is anything new, for the place if there is one. Never fails: `available` tells whether it went well."""

    async def async_prepare(self, town: str) -> str | None:
        """Get what is still missing for the setup of the town. What went wrong, as the key of a message; None if nothing."""

    def towns(self) -> Mapping[str, YearCalendar]:
        """The towns to choose from, each with the calendar to set it up by."""

    def years(self, place: Place) -> Mapping[int, YearCalendar]:
        """The calendars that should have the place."""

    def credit(self, place: Place) -> tuple[str, str]:
        """Who publishes the days, and where."""

    def out_by(self, place: Place) -> str:
        """When the bins have to be out on the day of the collection, like 5:00."""


# When a town is in more than one, the first one that can tell its days is used
SOURCES: dict[str, Callable[[HomeAssistant], CalendarSource]] = {
    VERTIKAL: async_get_source,
    MOHU: MohuSource,
    PROVIDER_SZELEKTIV: SzelektivSource,
    LOCAL: async_get_local,
}


@callback
def async_get(hass: HomeAssistant, key: str) -> CalendarSource:
    """A source by its key."""
    return SOURCES[key](hass)
