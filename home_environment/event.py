"""Activity: one event each time the engine starts or stops a device, the air-out advice changes,
or you take a device over by hand (and when it's handed back)."""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeEnvironmentConfigEntry
from .const import EVENT_TYPES
from .entity import HomeEnvironmentEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([ActivityEvent(entry.runtime_data)])


class ActivityEvent(HomeEnvironmentEntity, EventEntity):
    """Fired from what actually happened, never synthesised on a timer."""
    _attr_event_types = EVENT_TYPES
    _platform = "event"

    def __init__(self, controller) -> None:
        super().__init__(controller, "activity")

    async def async_added_to_hass(self) -> None:
        # Events only: the regular listener would rewrite the last event on every tick.
        self.async_on_remove(self.controller.async_add_event_listener(self._handle))

    @callback
    def _handle(self, event_type: str, data: dict) -> None:
        self._trigger_event(event_type, {k: v for k, v in data.items() if v is not None})
        self.async_write_ha_state()
