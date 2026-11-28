"""Diagnostics: readings, the plan, memory, options and the last commands."""
from __future__ import annotations

from homeassistant.core import HomeAssistant

from . import HomeEnvironmentConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: HomeEnvironmentConfigEntry) -> dict:
    return {"config": dict(entry.data), **entry.runtime_data.diagnostics()}
