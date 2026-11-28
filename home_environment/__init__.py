"""Home Environment: a small engine for the home's air, built on measured data.

Cools with the portable AC (only while its exhaust is fitted), cleans particle spikes with the
purifier and the bedroom's HEPA fan, keeps the bedroom comfortable in summer, and says when to air
out (the only thing that clears VOC and CO2 here). Entities give the decision and the numbers
behind it; the cards put it into words.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .controller import Controller

type HomeEnvironmentConfigEntry = ConfigEntry[Controller]
PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SWITCH, Platform.EVENT)


async def async_setup_entry(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry) -> None:
    # Sensors added in later versions (the storm sensors) are filled in once where they can be found,
    # so an older entry gets them without a reconfigure. Anything already set is left as it is.
    from .config_flow import _suggest
    from .const import CONF_STORM_ETA, CONF_STORM_THREAT, CONF_STRIKE_DISTANCE
    found = {k: v for k, v in _suggest(hass).items() if k in (CONF_STRIKE_DISTANCE, CONF_STORM_ETA, CONF_STORM_THREAT) and k not in entry.data}
    if found:
        hass.config_entries.async_update_entry(entry, data={**entry.data, **found})
    controller = Controller(hass, entry)
    entry.runtime_data = controller
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await controller.async_start()


async def async_unload_entry(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry) -> None:
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.async_stop()
