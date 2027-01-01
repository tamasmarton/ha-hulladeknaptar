"""The reminders: on the evening before and in the morning."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components import persistent_notification
from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN, SERVICE_SEND_MESSAGE
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceNotFound
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    CONF_EVENING,
    CONF_EVENING_TIME,
    CONF_MORNING,
    CONF_MORNING_TIME,
    CONF_TARGETS,
    DEFAULT_OPTIONS,
    DOMAIN,
    LOGGER,
)
from .coordinator import HulladekConfigEntry

TEXT = {
    "hu": {
        "vegyes": "vegyes",
        "szelektiv": "szelektív",
        "papir": "papír",
        "muanyag": "műanyag",
        "uveg": "üveg",
        "zold": "zöldhulladék",
        "fenyo": "fenyőfa",
        "evening": ("Holnap viszik: {kinds}", "Tedd ki ma este, legkésőbb reggel {out_by}-ig kint kell lennie."),
        "morning": ("Ma viszik: {kinds}", "Ha még nincs kint, most tedd ki: {out_by}-ig kint kell lennie."),
    },
    "en": {
        "vegyes": "general waste",
        "szelektiv": "recycling",
        "papir": "paper",
        "muanyag": "plastic",
        "uveg": "glass",
        "zold": "garden waste",
        "fenyo": "Christmas tree",
        "evening": ("Collected tomorrow: {kinds}", "Put it out tonight: it has to be out by {out_by}."),
        "morning": ("Collected today: {kinds}", "Put it out now if it is not out yet: it has to be out by {out_by}."),
    },
}


@callback
def async_setup_reminders(hass: HomeAssistant, entry: HulladekConfigEntry) -> None:
    """Start the clocks that are switched on; they stop with the entry."""
    options = {**DEFAULT_OPTIONS, **entry.options}

    def start(which: str, at: str, days_ahead: int) -> None:
        time = dt_util.parse_time(at)
        if time is None:
            return

        async def remind(now: datetime) -> None:
            pickup = entry.runtime_data.next_pickup
            if pickup and (pickup.day - dt_util.now().date()).days == days_ahead:
                await async_remind(hass, entry, which, pickup.kinds)

        entry.async_on_unload(async_track_time_change(hass, remind, time.hour, time.minute, time.second))

    if options[CONF_EVENING]:
        start("evening", options[CONF_EVENING_TIME], 1)
    if options[CONF_MORNING]:
        start("morning", options[CONF_MORNING_TIME], 0)


async def async_remind(hass: HomeAssistant, entry: HulladekConfigEntry, which: str, kinds: list[str]) -> None:
    """Send to every chosen device; without one, or if none took it, show it in Home Assistant."""
    text = TEXT["hu" if hass.config.language.startswith("hu") else "en"]
    title, message = text[which]
    coordinator = entry.runtime_data
    title = title.format(kinds=", ".join(text[k] for k in kinds))
    message = message.format(out_by=coordinator.source.out_by(coordinator.place))
    sent = False
    for target in entry.options.get(CONF_TARGETS, []):
        try:
            await hass.services.async_call(
                NOTIFY_DOMAIN,
                SERVICE_SEND_MESSAGE,
                {ATTR_ENTITY_ID: target, "title": title, "message": message},
                blocking=True,
            )
            sent = True
        except (HomeAssistantError, ServiceNotFound) as err:
            LOGGER.warning("No reminder to %s: %s", target, err)
    if not sent:
        persistent_notification.async_create(hass, message, title, f"{DOMAIN}_{entry.entry_id}")
