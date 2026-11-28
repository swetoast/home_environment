"""Set up in the UI: the sensors and devices; the thresholds in the options."""
from __future__ import annotations

from typing import Any

import probatio
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, selector

from .const import (
    CONF_AC, CONF_BED_PRESENCE, CONF_BEDROOM_TEMP, CONF_CO2, CONF_FAN, CONF_LIVING_BACKUP,
    CONF_LIVING_HUMIDITY, CONF_LIVING_TEMP, CONF_OUTDOOR_AQI, CONF_POLLEN, CONF_STORM_ETA, CONF_STORM_THREAT,
    CONF_STRIKE_DISTANCE, CONF_NAME, CONF_PERSONS, CONF_PM25,
    CONF_PURIFIER, CONF_VOC, CONF_WEATHER, DEFAULTS, DOMAIN, OPT_AC_MIN_OFF, OPT_AC_MIN_ON, OPT_AWAY_MAX,
    OPT_AC_FAN_OFF, OPT_AC_FAN_ON, OPT_DRY_START, OPT_DRY_STOP, OPT_CO2_AIR_OUT, OPT_CO2_CLEAR, OPT_COOL_START, OPT_COOL_STOP, OPT_FAN_OFF, OPT_FAN_ON, OPT_MANUAL_HOLD,
    OPT_NIGHT_END, OPT_NIGHT_SETPOINT, OPT_NIGHT_START, OPT_PM_CLEAR, OPT_PM_CLEAR_MINUTES, OPT_PM_HIGH,
    OPT_PM_MEDIUM, OPT_PM_START, OPT_PRECOOL_FORECAST, OPT_PRECOOL_EARLIEST, OPT_PRECOOL_BY, OPT_EVENING_FROM, OPT_EVENING_TARGET,
    OPT_FREE_DELTA, OPT_FREE_WAIT, OPT_POLLEN_MAX, OPT_AQI_MAX, OPT_STALE_MINUTES, OPT_STORM_CLEAR, OPT_STORM_ETA,
    OPT_STORM_KM, OPT_STORM_THREAT, OPT_VOC_AIR_OUT, OPT_VOC_CLEAR,
    OPT_VOC_MINUTES,
)


def _sensor(device_class: str) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class=device_class))


_FIELDS = {
    CONF_LIVING_TEMP: _sensor("temperature"),
    CONF_LIVING_BACKUP: selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="temperature", multiple=True)),
    CONF_LIVING_HUMIDITY: _sensor("humidity"),
    CONF_BEDROOM_TEMP: _sensor("temperature"),
    CONF_VOC: selector.EntitySelector(selector.EntitySelectorConfig(filter=[
        {"domain": "sensor", "device_class": "volatile_organic_compounds_parts"},
        {"domain": "sensor", "device_class": "volatile_organic_compounds"}])),
    CONF_CO2: _sensor("carbon_dioxide"),
    CONF_PM25: _sensor("pm25"),
    CONF_BED_PRESENCE: selector.EntitySelector(selector.EntitySelectorConfig(domain=["binary_sensor", "input_boolean"])),
    CONF_WEATHER: selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
    CONF_POLLEN: selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", multiple=True)),
    CONF_OUTDOOR_AQI: _sensor("aqi"),
    CONF_STRIKE_DISTANCE: _sensor("distance"),
    CONF_STORM_ETA: selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
    CONF_STORM_THREAT: selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
    CONF_PERSONS: selector.EntitySelector(selector.EntitySelectorConfig(domain="person", multiple=True)),
    CONF_AC: selector.EntitySelector(selector.EntitySelectorConfig(domain="climate")),
    CONF_PURIFIER: selector.EntitySelector(selector.EntitySelectorConfig(domain="fan")),
    CONF_FAN: selector.EntitySelector(selector.EntitySelectorConfig(domain=["fan", "switch"])),
}


def _suggest(hass: HomeAssistant) -> dict:
    """Pre-fill from the old Environment Engine room, if there is one (same home, same devices)."""
    out: dict[str, Any] = {}
    for entry in hass.config_entries.async_entries("environment_engine"):
        d = entry.data
        first = lambda k: (d.get(k) or [None])[0] if isinstance(d.get(k), list) else d.get(k)  # noqa: E731
        if d.get("entry_type") == "room":
            out |= {CONF_AC: first("climate_entity"), CONF_PURIFIER: first("purifier_entity"), CONF_FAN: first("fan_entity"),
                    CONF_CO2: first("co2_sensor"), CONF_VOC: first("voc_sensor"), CONF_PERSONS: d.get("occupancy_entity") or []}
            pm = d.get("pm25_sensor") or []
            out[CONF_PM25] = next((p for p in pm if "2_5" in p), pm[0] if pm else None)
        elif d.get("entry_type") == "global":
            out[CONF_WEATHER] = first("weather_entity")
            out[CONF_POLLEN] = d.get("outdoor_pollen_sensor") or []
    # Lightning Analytics, when it's there: the closest strike, a storm's arrival and its threat score.
    # From the entity registry: at startup their states may not exist yet.
    registered = list(er.async_get(hass).entities) + hass.states.async_entity_ids("sensor")
    for key, suffix in ((CONF_STRIKE_DISTANCE, "lightning_analytics_closest_distance"),
                        (CONF_STORM_ETA, "lightning_analytics_estimated_arrival"), (CONF_STORM_THREAT, "lightning_analytics_threat_score")):
        out.setdefault(key, next((e for e in registered if e.startswith("sensor.") and e.endswith(suffix)), None))
    reg = er.async_get(hass)
    return {k: v for k, v in out.items() if v and (isinstance(v, list) or hass.states.get(v) or reg.async_get(v))}


def _schema(values: dict) -> probatio.Schema:
    fields: dict = {probatio.Required(CONF_NAME, default=values.get(CONF_NAME, "Home")): str}
    for key, sel in _FIELDS.items():
        value = values.get(key)
        fields[probatio.Optional(key, description={"suggested_value": value} if value else None)] = sel
    return probatio.Schema(fields)


def _number(low, high, step, unit=None) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(min=low, max=high, step=step, mode=selector.NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


_OPTIONS = {
    OPT_COOL_START: _number(18, 32, 0.5, "°C"), OPT_COOL_STOP: _number(16, 30, 0.5, "°C"),
    OPT_NIGHT_SETPOINT: _number(18, 30, 0.5, "°C"), OPT_PRECOOL_FORECAST: _number(15, 40, 0.5, "°C"),
    OPT_PRECOOL_EARLIEST: selector.TimeSelector(), OPT_PRECOOL_BY: selector.TimeSelector(),
    OPT_EVENING_FROM: selector.TimeSelector(), OPT_EVENING_TARGET: _number(18, 30, 0.5, "°C"),
    OPT_AWAY_MAX: _number(20, 35, 0.5, "°C"),
    OPT_FREE_DELTA: _number(0.5, 10, 0.5, "°C"), OPT_FREE_WAIT: _number(0, 240, 5, "min"),
    OPT_POLLEN_MAX: _number(1, 1000, 1, "grains/m³"), OPT_AQI_MAX: _number(10, 200, 5),
    OPT_STALE_MINUTES: _number(5, 240, 5, "min"),
    OPT_STORM_KM: _number(1, 100, 1, "km"), OPT_STORM_ETA: _number(0, 120, 5, "min"),
    OPT_STORM_THREAT: _number(10, 100, 5, "%"), OPT_STORM_CLEAR: _number(5, 180, 5, "min"),
    OPT_AC_MIN_ON: _number(5, 120, 1, "min"), OPT_AC_MIN_OFF: _number(3, 60, 1, "min"),
    OPT_DRY_START: _number(40, 90, 1, "%"), OPT_DRY_STOP: _number(30, 85, 1, "%"),
    OPT_AC_FAN_ON: _number(16, 35, 0.5, "°C"), OPT_AC_FAN_OFF: _number(15, 34, 0.5, "°C"),
    OPT_PM_START: _number(1, 100, 0.5, "µg/m³"), OPT_PM_MEDIUM: _number(1, 200, 0.5, "µg/m³"),
    OPT_PM_HIGH: _number(1, 500, 0.5, "µg/m³"), OPT_PM_CLEAR: _number(0, 50, 0.5, "µg/m³"),
    OPT_PM_CLEAR_MINUTES: _number(1, 120, 1, "min"),
    OPT_FAN_ON: _number(16, 35, 0.5, "°C"), OPT_FAN_OFF: _number(15, 34, 0.5, "°C"),
    OPT_VOC_AIR_OUT: _number(50, 3000, 10, "ppb"), OPT_VOC_MINUTES: _number(0, 240, 5, "min"),
    OPT_VOC_CLEAR: _number(20, 3000, 10, "ppb"), OPT_CO2_AIR_OUT: _number(500, 5000, 50, "ppm"),
    OPT_CO2_CLEAR: _number(400, 5000, 50, "ppm"),
    OPT_NIGHT_START: selector.TimeSelector(), OPT_NIGHT_END: selector.TimeSelector(),
    OPT_MANUAL_HOLD: _number(5, 720, 5, "min"),
}


class HomeEnvironmentConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_NAME].strip().lower())
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema(_suggest(self.hass)))

    async def async_step_reconfigure(self, user_input: dict | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_reload_and_abort(entry, data=user_input, title=user_input[CONF_NAME])
        # New fields an older entry doesn't have yet are pre-filled where they can be found.
        return self.async_show_form(step_id="reconfigure", data_schema=_schema({**_suggest(self.hass), **entry.data}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return OptionsFlow()


class OptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        values = {**DEFAULTS, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=probatio.Schema(
            {probatio.Required(k, default=values[k]): sel for k, sel in _OPTIONS.items()}))
