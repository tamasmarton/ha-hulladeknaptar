"""The towns whose calendar is a file: calendars/<year>/<town>.yaml.

The files come with the integration. Those of the towns in use are also looked for in its repository, so a new or a corrected
one arrives without a new version.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .calendar_file import TownCalendar, file_name
from .const import CALENDAR_URL, DOMAIN, LOGGER, OUT_BY, RETRY_INTERVAL
from .schedule import InvalidFile, Place

LOCAL = "local"
KEY: HassKey[LocalSource] = HassKey(f"{DOMAIN}.{LOCAL}")
FOLDER = Path(__file__).parent / "calendars"


def read_folder(folder: Path) -> dict[str, dict[int, TownCalendar]]:
    """The usable calendars by town and year. Slow: not for the event loop."""
    found: dict[str, dict[int, TownCalendar]] = {}
    for path in sorted(folder.glob("*/*.yaml")):
        try:
            calendar = TownCalendar.from_text(path.read_text(encoding="utf-8"))
        except (InvalidFile, OSError, UnicodeDecodeError) as err:
            LOGGER.error("The calendar %s/%s is not usable: %s", path.parent.name, path.name, err)
        else:
            found.setdefault(calendar.town, {})[calendar.year] = calendar
    return found


class LocalSource:
    """The files of the integration, read once, and the newer ones of the towns in use."""

    key = LOCAL
    name = ""
    slug = None
    kinds = ()
    available = True
    last_sync = None
    online = False
    rolling = False
    first_day = None

    def __init__(self, hass: HomeAssistant) -> None:
        """Start without the files; they are read at the first use."""
        self._hass = hass
        self._lock = asyncio.Lock()
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.calendars")
        self._towns: dict[str, dict[int, TownCalendar]] | None = None
        self._saved: dict[str, dict[str, Any]] = {}  # address: the town, the year, the text and the ETag of a downloaded file
        self._checked: dict[str, datetime] = {}
        self._reached = True

    async def async_check(self, place: Place | None = None) -> None:
        """Read the files, and see if the place's town has a newer one."""
        async with self._lock:
            await self._load()
            if place:
                await self._check_town(place.town)

    async def async_prepare(self, town: str) -> str | None:
        """See if there is a newer file. An old one is not enough."""
        async with self._lock:
            await self._check_town(town)
        return None if self._years(town) else "cannot_connect"

    async def async_forget(self, town: str) -> None:
        """Delete the downloaded files of a town that is not in use any more."""
        async with self._lock:
            await self._load()
            self._checked.pop(town, None)
            self._saved = {url: item for url, item in self._saved.items() if item["town"] != town}
            await (self._store.async_save(self._saved) if self._saved else self._store.async_remove())

    async def _load(self) -> None:
        if self._towns is not None:
            return
        saved = await self._store.async_load() or {}
        self._towns = await self._hass.async_add_executor_job(read_folder, FOLDER)
        for url, item in saved.items():
            try:
                await self._use(item["town"], item["year"], item["text"])
            except InvalidFile as err:  # written by a version that read it differently: download it again
                LOGGER.warning("The saved calendar of %s is not usable: %s", item["town"], err)
            else:
                self._saved[url] = item

    async def _use(self, town: str, year: int, text: str) -> None:
        """Take a downloaded file in place of the one in the folder."""
        calendar = await self._hass.async_add_executor_job(TownCalendar.from_text, text)
        if (calendar.town, calendar.year) != (town, year):
            raise InvalidFile(f"it is about {calendar.town}, {calendar.year}")
        self._towns = self._towns or {}
        self._towns.setdefault(town, {})[year] = calendar

    async def _check_town(self, town: str) -> None:
        """Look for the files of this year, and in December of the next. Without an answer the known ones stay."""
        now = dt_util.utcnow()
        if town in self._checked and now - self._checked[town] < RETRY_INTERVAL:
            return
        self._checked[town] = now
        today = dt_util.now().date()
        kept = {url: item for url, item in self._saved.items() if item["year"] >= today.year}
        changed, self._saved = len(kept) < len(self._saved), kept
        for year in [today.year] + ([today.year + 1] if today.month == 12 else []):
            try:
                changed |= await self._download(town, year)
            except (ClientError, TimeoutError, UnicodeDecodeError) as err:
                if self._reached:
                    LOGGER.warning("Cannot look for newer calendars: %s", str(err) or type(err).__name__)
                self._reached = False
                break
            except InvalidFile as err:
                LOGGER.warning("The new calendar of %s, %s is not usable: %s", town, year, err)
            else:
                self._reached = True
        if changed:
            await self._store.async_save(self._saved)

    async def _download(self, town: str, year: int) -> bool:
        """Get a file if it changed. True when there is a new one."""
        url = CALENDAR_URL.format(year=year, name=file_name(town))
        saved = self._saved.get(url)
        headers = {"If-None-Match": saved["etag"]} if saved and saved["etag"] else {}
        async with async_get_clientsession(self._hass).get(url, headers=headers, timeout=ClientTimeout(total=30)) as response:
            if response.status in (HTTPStatus.NOT_MODIFIED, HTTPStatus.NOT_FOUND):  # not found: not published yet
                return False
            response.raise_for_status()
            text, etag = await response.text(encoding="utf-8"), response.headers.get("ETag")
        await self._use(town, year, text)
        self._saved[url] = {"town": town, "year": year, "text": text, "etag": etag}
        return True

    def _years(self, town: str) -> dict[int, TownCalendar]:
        this_year = dt_util.now().year
        return {year: calendar for year, calendar in (self._towns or {}).get(town, {}).items() if year >= this_year}

    def towns(self) -> dict[str, TownCalendar]:
        """The newest calendar of each town. An old one too: a new one is looked for when the town is chosen."""
        return {town: years[max(years)] for town, years in (self._towns or {}).items()}

    def years(self, place: Place) -> dict[int, TownCalendar]:
        """The calendars that should have the place."""
        return self._years(place.town)

    def credit(self, place: Place) -> tuple[str, str]:
        """Who publishes the days, and where. From an old calendar too, until there is a new one."""
        years = (self._towns or {}).get(place.town)
        return (years[max(years)].provider, years[max(years)].page) if years else ("", "")

    def out_by(self, place: Place) -> str:
        """When the bins have to be out: this year's, or the newest there is."""
        years = (self._towns or {}).get(place.town)
        return (years.get(dt_util.now().year) or years[max(years)]).out_by if years else OUT_BY


@callback
def async_get_local(hass: HomeAssistant) -> LocalSource:
    """The one local source of this Home Assistant."""
    return hass.data.setdefault(KEY, LocalSource(hass))
