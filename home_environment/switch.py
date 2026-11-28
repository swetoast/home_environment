"""Automatic control on/off, and whether the AC's exhaust is fitted (cooling needs it)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeEnvironmentConfigEntry
from .const import CONF_AC
from .entity import HomeEnvironmentEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    entities = [FlagSwitch(c, "automatic", "auto", None)]
    if c.conf.get(CONF_AC):
        entities.append(FlagSwitch(c, "exhaust_vented", "vented", EntityCategory.CONFIG))
    async_add_entities(entities)


class FlagSwitch(HomeEnvironmentEntity, SwitchEntity):
    _platform = "switch"

    def __init__(self, controller, key: str, field: str, category: EntityCategory | None) -> None:
        super().__init__(controller, key)
        self._field = field
        self._attr_entity_category = category

    @property
    def is_on(self) -> bool:
        return getattr(self.controller, self._field)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.controller.async_set(**{self._field: True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.controller.async_set(**{self._field: False})
