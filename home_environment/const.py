"""Home Environment: constants and the defaults measured in the home (27 Nov 2026).

Measured (recorder, 7-27 Nov 2026, and the July 2025 backup):
- Bedroom VOC: median 145 ppb, p90 276, over 300 on 17 occasions in 20 days, peaks clear in about
  3 hours on their own. Neither the purifier (40 min at 100 %) nor the HEPA fan (45 min) moved it.
- Bedroom CO2: median 660 ppm, nights about 870, never above 970.
- Kitchen PM2.5: median 1 ug/m3, p98 3; one cooking spike to 32 cleared in 24 minutes.
- Summer: the AC cools the living room about 0.5 C an hour at 0.9-1.2 kW (dry mode draws the same
  1.3 kW); indoors passes 25-27 C by late afternoon on warm days.
"""
from __future__ import annotations

DOMAIN = "home_environment"
TICK_SECONDS = 60
DEBOUNCE_SECONDS = 5

# Config (the entities)
CONF_NAME = "name"
CONF_LIVING_TEMP = "living_temperature"
CONF_BEDROOM_TEMP = "bedroom_temperature"
CONF_LIVING_HUMIDITY = "living_humidity"
CONF_LIVING_BACKUP = "living_backup"          # backup temperatures, in order
CONF_BED_PRESENCE = "bedroom_presence"
CONF_POLLEN = "pollen_sensors"
CONF_OUTDOOR_AQI = "outdoor_aqi"
CONF_STRIKE_DISTANCE = "strike_distance"      # closest lightning strike, km
CONF_STORM_ETA = "storm_eta"                  # estimated arrival of a storm, min
CONF_STORM_THREAT = "storm_threat"            # storm threat score, %
CONF_VOC = "voc_sensor"
CONF_CO2 = "co2_sensor"
CONF_PM25 = "pm25_sensor"
CONF_WEATHER = "weather"
CONF_PERSONS = "persons"
CONF_AC = "air_conditioner"
CONF_PURIFIER = "air_purifier"
CONF_FAN = "bedroom_fan"

# Options (the thresholds)
OPT_COOL_START = "cool_start"
OPT_COOL_STOP = "cool_stop"
OPT_NIGHT_SETPOINT = "night_setpoint"
OPT_PRECOOL_FORECAST = "precool_forecast"
OPT_PRECOOL_EARLIEST = "precool_earliest"
OPT_PRECOOL_BY = "precool_by"
OPT_EVENING_FROM = "evening_from"
OPT_EVENING_TARGET = "evening_target"
OPT_FREE_DELTA = "free_delta"
OPT_FREE_WAIT = "free_wait"
OPT_POLLEN_MAX = "pollen_max"
OPT_AQI_MAX = "aqi_max"
OPT_STALE_MINUTES = "stale_minutes"
OPT_STORM_KM = "storm_km"
OPT_STORM_ETA = "storm_eta_minutes"
OPT_STORM_THREAT = "storm_threat_pct"
OPT_STORM_CLEAR = "storm_clear_minutes"
OPT_AWAY_MAX = "away_max"
OPT_AC_MIN_ON = "ac_min_on"
OPT_AC_MIN_OFF = "ac_min_off"
OPT_DRY_START = "dry_start"
OPT_DRY_STOP = "dry_stop"
OPT_AC_FAN_ON = "ac_fan_on"
OPT_AC_FAN_OFF = "ac_fan_off"
OPT_PM_START = "pm_start"
OPT_PM_MEDIUM = "pm_medium"
OPT_PM_HIGH = "pm_high"
OPT_PM_CLEAR = "pm_clear"
OPT_PM_CLEAR_MINUTES = "pm_clear_minutes"
OPT_FAN_ON = "fan_on"
OPT_FAN_OFF = "fan_off"
OPT_VOC_AIR_OUT = "voc_air_out"
OPT_VOC_MINUTES = "voc_minutes"
OPT_VOC_CLEAR = "voc_clear"
OPT_CO2_AIR_OUT = "co2_air_out"
OPT_CO2_CLEAR = "co2_clear"
OPT_NIGHT_START = "night_start"
OPT_NIGHT_END = "night_end"
OPT_MANUAL_HOLD = "manual_hold"

DEFAULTS: dict = {
    OPT_COOL_START: 25.0, OPT_COOL_STOP: 24.0, OPT_NIGHT_SETPOINT: 25.0,
    OPT_PRECOOL_FORECAST: 25.0, OPT_AWAY_MAX: 28.0,
    # Pre-cool: reach the target by late afternoon (when indoors peaked in 2025), starting as early
    # as the learned cooling rate needs (hourly data: often only 0.1-0.16 C an hour on hot days).
    OPT_PRECOOL_EARLIEST: "10:00:00", OPT_PRECOOL_BY: "17:00:00",
    # Bedroom before bed: summer nights sat at 25.8 C (median) in the bedroom.
    OPT_EVENING_FROM: "21:00:00", OPT_EVENING_TARGET: 23.5,
    # Air out instead of cooling: 94 % of warm hours in 2025 were 2 C or more cooler outside.
    OPT_FREE_DELTA: 2.0, OPT_FREE_WAIT: 60,
    OPT_POLLEN_MAX: 30.0, OPT_AQI_MAX: 60.0,        # grains/m3; European AQI (60 = poor)
    OPT_STALE_MINUTES: 30,                          # the living room sensor went missing 150 times in 20 days
    # Thunder: July 2025 had strikes 3.7 and 5.1 km away; storms within 20 km lasted 2-28 min.
    # Off within 15 km, 20 min from arriving or 70 % threat; back 30 min after the last near strike (30-30 rule).
    OPT_STORM_KM: 15.0, OPT_STORM_ETA: 20, OPT_STORM_THREAT: 70.0, OPT_STORM_CLEAR: 30,
    OPT_AC_MIN_ON: 20, OPT_AC_MIN_OFF: 10,
    OPT_DRY_START: 60.0, OPT_DRY_STOP: 55.0,      # summer 2025 never passed 59 % (0 hours at 55 % or more)
    OPT_AC_FAN_ON: 24.0, OPT_AC_FAN_OFF: 23.5,   # fan only: about 50 W, no exhaust needed
    OPT_PM_START: 5.0, OPT_PM_MEDIUM: 12.0, OPT_PM_HIGH: 25.0, OPT_PM_CLEAR: 2.0, OPT_PM_CLEAR_MINUTES: 10,
    OPT_FAN_ON: 24.0, OPT_FAN_OFF: 23.5,
    OPT_VOC_AIR_OUT: 300.0, OPT_VOC_MINUTES: 30, OPT_VOC_CLEAR: 220.0,
    OPT_CO2_AIR_OUT: 1000.0, OPT_CO2_CLEAR: 900.0,
    OPT_NIGHT_START: "22:00:00", OPT_NIGHT_END: "07:00:00",
    OPT_MANUAL_HOLD: 120,
}

# Decisions (sensor states; the card words them)
AC_STATES = ["off", "cooling", "precool", "night", "away_guard", "evening", "air_out_first", "thunder", "drying", "circulating", "min_run", "rest", "not_vented", "manual", "paused", "no_data"]
PURIFIER_STATES = ["off", "low", "medium", "high", "clearing", "thunder", "manual", "paused", "no_data"]
FAN_STATES = ["off", "comfort", "particles", "thunder", "manual", "paused"]

# Activity events: fired from what actually happened, never on a timer
EVENT_TYPES = [
    "cooling_started", "drying_started", "fan_only_started", "ac_stopped",
    "purifier_started", "purifier_speed_changed", "purifier_stopped",
    "bedroom_fan_started", "bedroom_fan_stopped",
    "air_out_started", "air_out_cleared",
    "taken_over_by_hand", "handed_back",
    "thunder_protection_started", "thunder_protection_ended",
]
