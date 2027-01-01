"""VERTIKAL's files and our copy of them on the disk, shared by all the places."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, LOGGER, OUT_BY, PAGE, URL, VERTIKAL_KINDS
from .schedule import VERTIKAL, InvalidFile, Place, YearFile

KEY: HassKey[Source] = HassKey(DOMAIN)
# Places that refresh together share one check
SHARED = timedelta(minutes=1)


class Source:
    """Checks the files and keeps the last good copy of each, so they stay usable when the provider's site is not."""

    key = VERTIKAL
    name = "VERTIKAL Group"
    slug: str | None = None
    kinds = tuple(VERTIKAL_KINDS)
    online = True
    rolling = False
    first_day = None

    def __init__(self, hass: HomeAssistant, store: str = f"{DOMAIN}.source") -> None:
        """Start without the copy; it is read at the first use."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, store)
        self._lock = asyncio.Lock()
        self._loaded = False
        self._saved: dict[str, dict[str, Any]] = {}  # year: the file and its validators
        self._checked: datetime | None = None
        self.files: dict[int, YearFile] = {}
        self.last_sync: datetime | None = None
        self.available = True
        self.answered = True  # the site answered, even if not well
        self.refused = False  # there is a file, but not one we understand

    async def async_check(self, place: Place | None = None) -> None:
        """See if there is anything new. Never fails: `available` tells whether the site answered well."""
        async with self._lock:
            await self._load()
            now = dt_util.utcnow()
            if self._checked and now - self._checked < SHARED:
                return
            today = dt_util.now().date()
            for year in [y for y in self.files if y < today.year]:
                del self.files[year], self._saved[str(year)]
            years = [today.year] + ([today.year + 1] if today.month == 12 else [])
            found, errors, refused, answered = 0, [], False, True
            for year in years:
                try:
                    found += await self._check_year(year)
                except (ClientError, TimeoutError, ValueError, InvalidFile) as err:
                    refused = refused or isinstance(err, InvalidFile)
                    answered = answered and isinstance(err, InvalidFile)
                    errors.append(f"{year}: {err or type(err).__name__}")
            available = found > 0 and not errors
            if self.available and not available:
                LOGGER.warning("The calendar is not available, using the saved copy: %s", "; ".join(errors) or "no file")
            self.available, self.refused, self.answered = available, refused, answered
            if available:
                self.last_sync = now
            self._checked = now
            await self._store.async_save(
                {"last_sync": self.last_sync.isoformat() if self.last_sync else None, "files": self._saved}
            )

    async def async_prepare(self, town: str) -> str | None:
        """Everything is read already."""
        return None

    def towns(self) -> dict[str, YearFile]:
        """By the newest file: in December a town may be new in next year's, or only that one is there."""
        newest = self.files[max(self.files)] if self.files else None
        return dict.fromkeys(newest.towns, newest) if newest else {}

    def years(self, place: Place) -> dict[int, YearFile]:
        """Every file has every town."""
        return self.files

    def credit(self, place: Place) -> tuple[str, str]:
        """Who publishes the days, and where."""
        return self.name, PAGE

    def out_by(self, place: Place) -> str:
        """The same everywhere."""
        return OUT_BY

    async def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not (saved := await self._store.async_load()):
            return
        if saved["last_sync"]:
            self.last_sync = dt_util.parse_datetime(saved["last_sync"])
        for year, item in saved["files"].items():
            try:
                self.files[int(year)] = YearFile(item["data"], int(year))
            except InvalidFile as err:  # written by a version that read it differently: download it again
                LOGGER.warning("The saved copy of %s is not usable: %s", year, err)
            else:
                self._saved[year] = item

    async def _check_year(self, year: int) -> bool:
        """Get the file if it changed. False when there is none and never was, as for next year's until it is published."""
        saved = self._saved.get(str(year))
        headers = {}
        if saved and saved["etag"]:
            headers["If-None-Match"] = saved["etag"]
        if saved and saved["last_modified"]:
            headers["If-Modified-Since"] = saved["last_modified"]
        session = async_get_clientsession(self._hass)
        async with session.get(URL.format(year=year), headers=headers, timeout=ClientTimeout(total=30)) as response:
            if response.status == HTTPStatus.NOT_MODIFIED and saved:
                return True
            if response.status == HTTPStatus.NOT_FOUND and not saved:
                return False
            response.raise_for_status()
            data = await response.json(content_type=None)
            etag, modified = response.headers.get("ETag"), response.headers.get("Last-Modified")
        file = YearFile(data, year)  # raises before the good copy is replaced
        self._keep(year, file, {"etag": etag, "last_modified": modified, "data": data})
        return True

    def _keep(self, year: int, file: YearFile, item: dict[str, Any]) -> None:
        saved = self._saved.get(str(year))
        if saved and saved["data"] != item["data"]:
            LOGGER.info("The calendar of %s changed", year)
        self.files[year] = file
        self._saved[str(year)] = item

    async def async_remove(self) -> None:
        """Delete the copy."""
        await self._store.async_remove()


@callback
def async_get_source(hass: HomeAssistant) -> Source:
    """The one source of this Home Assistant."""
    return hass.data.setdefault(KEY, Source(hass))
