"""Waste collection days of Hungarian towns, with reminders and a card."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PROVIDER_SZELEKTIV
from .coordinator import HulladekConfigEntry, HulladekCoordinator, bill_store, store
from .local import LOCAL, async_get_local
from .reminder import async_setup_reminders
from .schedule import VERTIKAL, Place
from .source import KEY, async_get_source
from .szelektiv import SzelektivSource

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.CALENDAR, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card and load it on every page."""
    await hass.http.async_register_static_paths([StaticPathConfig(f"/{DOMAIN}", str(Path(__file__).parent / "frontend"), True)])
    version = (await async_get_integration(hass, DOMAIN)).version
    add_extra_js_url(hass, f"/{DOMAIN}/load.js?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HulladekConfigEntry) -> bool:
    """Set up a place."""
    coordinator = HulladekCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def new_day(now: datetime) -> None:
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_time_change(hass, new_day, 0, 0, 0))
    async_setup_reminders(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HulladekConfigEntry) -> bool:
    """Unload a place."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: HulladekConfigEntry) -> None:
    """Remove what is left of a place."""
    await store(hass, entry.entry_id).async_remove()
    await bill_store(hass, entry.entry_id).async_remove()
    place = Place.from_data(entry.data)
    others = [Place.from_data(other.data) for other in hass.config_entries.async_entries(DOMAIN)]
    if all(other.source != VERTIKAL for other in others):
        await async_get_source(hass).async_remove()
        hass.data.pop(KEY)
    if place.source == LOCAL and all((other.source, other.town) != (LOCAL, place.town) for other in others):
        await async_get_local(hass).async_forget(place.town)
    if place.source == PROVIDER_SZELEKTIV:
        await SzelektivSource(hass).async_forget(place)
    for issue in ("place_not_found", "runs_out"):
        ir.async_delete_issue(hass, DOMAIN, f"{issue}_{entry.entry_id}")
