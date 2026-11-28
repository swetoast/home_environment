"""What each device is doing and why (an enum state), with the numbers behind it."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeEnvironmentConfigEntry
from .const import AC_STATES, CONF_AC, CONF_FAN, CONF_PURIFIER, FAN_STATES, PURIFIER_STATES
from .entity import HomeEnvironmentEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    entities = []
    if c.conf.get(CONF_AC):
        entities.append(Decision(c, "air_conditioner", AC_STATES, "ac"))
    if c.conf.get(CONF_PURIFIER):
        entities.append(Decision(c, "air_purifier", PURIFIER_STATES, "purifier"))
    if c.conf.get(CONF_FAN):
        entities.append(Decision(c, "bedroom_fan", FAN_STATES, "fan"))
    if c.monitored():
        entities.append(SensorDropouts(c, "sensor_dropouts"))
    async_add_entities(entities)


class Decision(HomeEnvironmentEntity, SensorEntity):
    _platform = "sensor"
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, controller, key: str, options: list[str], field: str) -> None:
        super().__init__(controller, key)
        self._attr_options = options
        self._field = field

    @property
    def native_value(self) -> str:
        return getattr(self.controller.plan, self._field)

    @property
    def extra_state_attributes(self) -> dict:
        c, r, p = self.controller, self.controller.readings, self.controller.plan
        manual = c.manual_until.get({"ac": CONF_AC, "purifier": CONF_PURIFIER, "fan": CONF_FAN}[self._field])
        attrs = {"manual_until": manual.isoformat() if manual else None,
                 "owned": c.owned.get({"ac": CONF_AC, "purifier": CONF_PURIFIER, "fan": CONF_FAN}[self._field])}
        if self._field == "ac":
            attrs |= {"temperature": r.living, "temperature_source": c.living_source, "bedroom_temperature": r.bedroom,
                      "control_temperature": p.data.get("control_temperature"), "humidity": r.humidity,
                      "outdoor_temperature": r.outdoor, "start_at": p.data.get("ac_start"), "stop_at": p.data.get("ac_stop"),
                      "setpoint": p.ac_setpoint, "mode": p.ac_mode, "forecast_high": r.forecast_high,
                      "precool_from": p.data.get("precool_from"), "cooling_rate": p.data.get("cool_rate"),
                      "night": p.data.get("night"), "home": r.home, "vented": r.vented}
        elif self._field == "purifier":
            attrs |= {"pm25": r.pm25, "percentage": p.purifier_pct, "night": p.data.get("night")}
        else:
            attrs |= {"temperature": r.bedroom, "pm25": r.pm25, "home": r.home}
        if p.thunder:
            attrs |= {"thunder_reason": p.thunder_reason}
        return attrs



class SensorDropouts(HomeEnvironmentEntity, SensorEntity):
    """How often the engine's sensors dropped out in the last 24 hours (unavailable, or quiet past the
    stale time), with each sensor's 24 h / 7 day count, minutes since it reported and its battery."""
    _platform = "sensor"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "dropouts"

    @property
    def native_value(self) -> int:
        return sum(v["last_24h"] for v in self.controller.sensor_health().values())

    @property
    def extra_state_attributes(self) -> dict:
        health = self.controller.sensor_health()
        worst = max(health.items(), key=lambda kv: (kv[1]["last_24h"], kv[1]["last_7d"]), default=(None, {}))
        return {"sensors": health, "worst": worst[0] if worst[1].get("last_7d") else None}
