"""The next collection, and the next day of each kind."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import HulladekConfigEntry
from .entity import HulladekEntity
from .schedule import next_of_kind

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: HulladekConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors."""
    coordinator = entry.runtime_data
    kinds = [KindSensor(coordinator, kind) for kind in coordinator.data]
    async_add_entities([NextSensor(coordinator, "next"), *kinds])
    if coordinator.source.online:
        async_add_entities([SyncSensor(coordinator, "last_sync")])
    # Only for those who upload their bills
    if coordinator.bills:
        async_add_entities([BillSensor(coordinator, "bill")])
    elif entity_id := (registry := er.async_get(hass)).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_bill"):
        registry.async_remove(entity_id)


class NextSensor(HulladekEntity, SensorEntity):
    """The next day anything is taken. The card reads its attributes."""

    _attr_device_class = SensorDeviceClass.DATE

    @property
    def native_value(self) -> date | None:
        """The day."""
        pickup = self.coordinator.next_pickup
        return pickup.day if pickup else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """What is taken, in how many days, and the next day of each kind."""
        today, pickup = dt_util.now().date(), self.coordinator.next_pickup
        dates = {kind: next_of_kind(self.coordinator.data, kind, today) for kind in self.coordinator.data}
        return {
            "days_left": (pickup.day - today).days if pickup else None,
            "kinds": pickup.kinds if pickup else [],
            "dates": {kind: day.isoformat() for kind, day in dates.items() if day},
            "out_by": self.coordinator.source.out_by(self.coordinator.place),
            "source_available": self.coordinator.source.available,
            "last_sync": self.coordinator.source.last_sync,
        }


class KindSensor(HulladekEntity, SensorEntity):
    """The next day of a kind."""

    _attr_device_class = SensorDeviceClass.DATE

    @property
    def native_value(self) -> date | None:
        """The day."""
        return next_of_kind(self.coordinator.data, self._attr_translation_key, dt_util.now().date())


class BillSensor(HulladekEntity, SensorEntity):
    """The expected bill of the current period. The card reads its attributes."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "HUF"
    _attr_suggested_display_precision = 0

    @property
    def native_value(self) -> int | None:
        """The amount to pay."""
        summary = self.coordinator.bill_summary
        return summary["period"]["expected"] if summary and summary["period"] else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The period, the periods waiting for their bill, and the last bills."""
        return self.coordinator.bill_summary or {}


class SyncSensor(HulladekEntity, SensorEntity):
    """When the provider's site last confirmed or changed our copy."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> datetime | None:
        """The time."""
        return self.coordinator.source.last_sync
