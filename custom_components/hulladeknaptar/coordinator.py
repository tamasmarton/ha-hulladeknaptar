"""Keeps the days of one place."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .bill import Bill, summary
from .const import DOMAIN, KINDS, LOGGER, RETRY_INTERVAL, UPDATE_INTERVAL
from .providers import async_get
from .schedule import Days, Pickup, Place, PlaceNotFound, pickups

# Days left in a file of the integration when its user is told that there is no newer one
RUNS_OUT = timedelta(days=14)

type HulladekConfigEntry = ConfigEntry[HulladekCoordinator]


def store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """The days of a place, for when a newer file does not have it any more."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


def bill_store(hass: HomeAssistant, entry_id: str) -> Store[list[dict[str, Any]]]:
    """The uploaded bills of a place."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.bills")


async def async_load_bills(hass: HomeAssistant, entry_id: str) -> list[Bill]:
    """The uploaded bills of a place, by period."""
    return [Bill.from_dict(bill) for bill in await bill_store(hass, entry_id).async_load() or []]


async def async_save_bills(hass: HomeAssistant, entry_id: str, bills: list[Bill]) -> None:
    """Keep these bills."""
    await bill_store(hass, entry_id).async_save([bill.as_dict() for bill in bills])


class HulladekCoordinator(DataUpdateCoordinator[Days]):
    """Days of every kind, sorted."""

    config_entry: HulladekConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HulladekConfigEntry) -> None:
        """Set up the place from the entry."""
        super().__init__(hass, LOGGER, config_entry=entry, name=entry.title, update_interval=UPDATE_INTERVAL)
        self.place = Place.from_data(entry.data)
        self.source = async_get(hass, self.place.source)
        self._store = store(hass, entry.entry_id)
        self._years: dict[int, Days] = {}
        self.bills: list[Bill] = []

    async def _async_setup(self) -> None:
        saved = await self._store.async_load() or {}
        self._years = {
            int(year): {kind: [date.fromisoformat(d) for d in dates] for kind, dates in days.items()}
            for year, days in saved.items()
        }
        self.bills = await async_load_bills(self.hass, self.config_entry.entry_id)

    async def _async_update_data(self) -> Days:
        await self.source.async_check(self.place)
        self.update_interval = UPDATE_INTERVAL if self.source.available else RETRY_INTERVAL
        this_year = dt_util.now().year
        missing = False
        for year, file in self.source.years(self.place).items():
            try:
                days = file.days(self.place)
            except PlaceNotFound:  # keep the days we have
                missing = True
            else:
                self._years[year] = self._with_earlier(days, self._years.get(year, {}))
        # Last year's days are for the bill of its last quarter, which comes in January
        self._years = {year: days for year, days in self._years.items() if year >= this_year - 1}
        if not self._years and not self.source.available and self.source.last_sync is None:
            raise UpdateFailed("The calendar is not available and there is no saved copy")
        saved = {
            str(year): {kind: [d.isoformat() for d in dates] for kind, dates in days.items()}
            for year, days in self._years.items()
        }
        await self._store.async_save(saved)
        kinds = {*self.source.kinds, *(kind for days in self._years.values() for kind in days)}
        data = {kind: sorted(d for days in self._years.values() for d in days.get(kind, [])) for kind in KINDS if kind in kinds}
        self._report("place_not_found", missing)
        last = max((dates[-1] for dates in data.values() if dates), default=date.min)
        self._report("runs_out", not self.source.online and not missing and last < dt_util.now().date() + RUNS_OUT)
        return data

    def _with_earlier(self, days: Days, known: Days) -> Days:
        """Keep the days that are not published any more, where only the coming ones are."""
        if not (first := self.source.first_day):
            return days
        return {
            kind: [*(d for d in known.get(kind, []) if d < first), *days.get(kind, [])]
            for kind in KINDS
            if kind in days or kind in known
        }

    def _report(self, key: str, wrong: bool) -> None:
        """Show or withdraw a repair."""
        issue = f"{key}_{self.config_entry.entry_id}"
        if not wrong:
            ir.async_delete_issue(self.hass, DOMAIN, issue)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=key,
            translation_placeholders={"place": self.place.name, "page": self.source.credit(self.place)[1]},
        )

    @property
    def bill_summary(self) -> dict[str, Any] | None:
        """The coming bill and the known ones; None without a bill."""
        # A few weeks are not enough to count the collections of a quarter: then the weekday on the bill tells them
        days = {} if self.source.rolling else self.data
        return summary(self.bills, days, dt_util.now().date())

    @property
    def next_pickup(self) -> Pickup | None:
        """The next collection; today counts until midnight."""
        found = pickups(self.data, dt_util.now().date())
        return found[0] if found else None
