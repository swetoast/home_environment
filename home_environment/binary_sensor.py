"""Air out: on when a window should be opened: cooler outside than a warm home, or bedroom VOC
high for a while, or CO2 high; not while pollen or the outdoor air is bad."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeEnvironmentConfigEntry
from .const import CONF_CO2, CONF_STORM_ETA, CONF_STORM_THREAT, CONF_STRIKE_DISTANCE, CONF_VOC, CONF_WEATHER
from .entity import HomeEnvironmentEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    entities = []
    if c.conf.get(CONF_VOC) or c.conf.get(CONF_CO2) or c.conf.get(CONF_WEATHER):
        entities.append(AirOut(c, "air_out"))
    if c.conf.get(CONF_STRIKE_DISTANCE) or c.conf.get(CONF_STORM_ETA) or c.conf.get(CONF_STORM_THREAT):
        entities.append(ThunderProtection(c, "thunder_protection"))
    async_add_entities(entities)


class AirOut(HomeEnvironmentEntity, BinarySensorEntity):
    _platform = "binary_sensor"

    @property
    def is_on(self) -> bool:
        return self.controller.plan.air_out

    @property
    def extra_state_attributes(self) -> dict:
        r, p = self.controller.readings, self.controller.plan
        return {"reason": p.air_out_reason, "minutes": p.air_out_minutes, "voc": r.voc, "co2": r.co2,
                "indoor_temperature": r.living, "outdoor_temperature": r.outdoor, "pollen": r.pollen,
                "outdoor_aqi": r.outdoor_aqi, "outside_ok": p.data.get("outside_ok"),
                "voc_high_minutes": p.data.get("voc_high_minutes", 0)}


class ThunderProtection(HomeEnvironmentEntity, BinarySensorEntity):
    """On while a storm is close: the devices are off and nothing starts (30 min after the last close strike)."""
    _platform = "binary_sensor"
    _attr_device_class = BinarySensorDeviceClass.SAFETY

    @property
    def is_on(self) -> bool:
        return self.controller.plan.thunder

    @property
    def extra_state_attributes(self) -> dict:
        r, p = self.controller.readings, self.controller.plan
        return {"reason": p.thunder_reason if p.thunder else None, "strike_km": r.strike_km, "storm_eta": r.storm_eta,
                "storm_threat": r.storm_threat, "minutes_left": p.data.get("storm_minutes_left") if p.thunder else None}
