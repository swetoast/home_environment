"""Shared device and update wiring."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .controller import Controller


class HomeEnvironmentEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _platform: str = ""          # set per platform class; entity IDs read <platform>.home_environment_<key>

    def __init__(self, controller: Controller, key: str) -> None:
        self.controller = controller
        entry = controller.entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"{self._platform}.home_environment_{key}"   # suggested ID: easy to find in tools
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title,
                                            manufacturer="Home Environment", model="Engine")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.controller.async_add_listener(self.async_write_ha_state))
