"""The controller: reads the home, asks the logic, drives the devices.

Never fights you: it only switches off what it switched on itself, and a device you change by
hand is left alone for a while (manual hold).
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable
import statistics
from dataclasses import asdict
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Context, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import logic
from .const import (
    CONF_AC, CONF_BED_PRESENCE, CONF_BEDROOM_TEMP, CONF_CO2, CONF_FAN, CONF_LIVING_BACKUP,
    CONF_LIVING_HUMIDITY, CONF_LIVING_TEMP, CONF_OUTDOOR_AQI, CONF_PERSONS, CONF_PM25, CONF_POLLEN, CONF_PURIFIER,
    CONF_STORM_ETA, CONF_STORM_THREAT, CONF_STRIKE_DISTANCE,
    CONF_VOC, CONF_WEATHER, DEBOUNCE_SECONDS, DEFAULTS, DOMAIN, EVENT_TYPES, OPT_MANUAL_HOLD, OPT_STALE_MINUTES, TICK_SECONDS,
)

_LOGGER = logging.getLogger(__name__)
_BAD = {STATE_UNAVAILABLE, STATE_UNKNOWN, "", None}
DEVICES = (CONF_AC, CONF_PURIFIER, CONF_FAN)


class Controller:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self.conf = {**entry.data}
        self.opts = {**DEFAULTS, **entry.options}
        self.auto = True
        self.vented = False
        self.mem = logic.Memory()
        self.owned: dict[str, bool] = {d: False for d in DEVICES}       # turned on by us
        self.manual_until: dict[str, datetime | None] = {d: None for d in DEVICES}
        self.plan = logic.Plan()
        self.readings = logic.Readings()
        self.last_action: dict[str, str] = {}
        self._contexts: list[str] = []                                 # our own service calls
        self._forecast: tuple[datetime, float | None] | None = None
        self._listeners: list[Callable[[], None]] = []
        self._event_listeners: list[Callable[[str, dict], None]] = []
        self._unsubs: list[Callable[[], None]] = []
        self._debounce: Callable[[], None] | None = None
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._voc: deque[tuple[str, float]] = deque(maxlen=3)        # (reported at, value): median of 3
        self.living_source: str | None = None
        self.dropouts: dict[str, list[str]] = {}                     # entity -> ISO times it dropped out (7 days)
        self._silent: set[str] = set()                                # gone quiet, already counted
        self._started = dt_util.now()                                 # dropouts don't count while HA starts up

    # ---- life cycle -------------------------------------------------------------------------
    async def async_start(self) -> None:
        saved = await self._store.async_load() or {}
        self.auto = saved.get("auto", True)
        self.vented = saved.get("vented", False)
        self.owned.update(saved.get("owned", {}))
        if saved.get("ac_changed"):
            self.mem.ac_changed = dt_util.parse_datetime(saved["ac_changed"])
        self.mem.cool_rate = saved.get("cool_rate", self.mem.cool_rate)
        # Counts from before 1.4.2 included the startup flicker of every restart: start those over once.
        self.dropouts = saved.get("dropouts", {}) if saved.get("dropouts_v") == 2 else {}
        watched = [self.conf[k] for k in (CONF_LIVING_TEMP, CONF_LIVING_HUMIDITY, CONF_BEDROOM_TEMP, CONF_VOC, CONF_CO2,
                                          CONF_PM25, CONF_BED_PRESENCE) if self.conf.get(k)]
        watched += list(self.conf.get(CONF_PERSONS) or [])
        self._unsubs.append(async_track_state_change_event(self.hass, self.monitored(), self._on_monitored))
        devices = [self.conf[d] for d in DEVICES if self.conf.get(d)]
        self._unsubs += [
            async_track_state_change_event(self.hass, watched, self._on_input),
            async_track_state_change_event(self.hass, devices, self._on_device),
            async_track_time_interval(self.hass, self._tick, timedelta(seconds=TICK_SECONDS)),
        ]
        await self.async_run()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        if self._debounce:
            self._debounce()
        await self._save()

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def async_add_event_listener(self, fire: Callable[[str, dict], None]) -> Callable[[], None]:
        self._event_listeners.append(fire)
        return lambda: self._event_listeners.remove(fire)

    @callback
    def _fire(self, event_type: str, **data: Any) -> None:
        if event_type not in EVENT_TYPES:
            return
        for fire in list(self._event_listeners):
            fire(event_type, data)

    async def async_set(self, **values: Any) -> None:
        for key, value in values.items():
            setattr(self, key, value)
        await self._save()
        await self.async_run()

    async def _save(self) -> None:
        await self._store.async_save(self._payload())

    def _payload(self) -> dict:
        return ({
            "auto": self.auto, "vented": self.vented, "owned": self.owned,
            "ac_changed": self.mem.ac_changed.isoformat() if self.mem.ac_changed else None,
            "cool_rate": self.mem.cool_rate, "dropouts": self.dropouts, "dropouts_v": 2,
        })


    # ---- sensor health ----------------------------------------------------------------------
    def monitored(self) -> list[str]:
        """Every sensor the engine reads (its health is counted)."""
        keys = (CONF_LIVING_TEMP, CONF_LIVING_HUMIDITY, CONF_BEDROOM_TEMP, CONF_VOC, CONF_CO2, CONF_PM25, CONF_BED_PRESENCE)
        ids = [self.conf[k] for k in keys if self.conf.get(k)] + list(self.conf.get(CONF_LIVING_BACKUP) or [])
        return list(dict.fromkeys(ids))

    def _dropout(self, entity: str, now: datetime) -> None:
        cutoff = (now - timedelta(days=7)).isoformat()
        times = [t for t in self.dropouts.get(entity, []) if t >= cutoff]
        times.append(now.isoformat())
        self.dropouts[entity] = times[-500:]

    @callback
    def _on_monitored(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        entity = event.data["entity_id"]
        if new is not None and new.state not in _BAD:
            self._silent.discard(entity)
        if dt_util.now() - self._started < timedelta(minutes=10):
            return                    # starting up: sensors come and go while their integrations load
        if new is not None and new.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) and old is not None and old.state not in _BAD \
                and entity not in self._silent:
            self._dropout(entity, dt_util.now())
            self._silent.add(entity)

    def _check_silent(self, now: datetime) -> None:
        """A sensor that hasn't reported for the stale time counts as one dropout (once per gap)."""
        limit = timedelta(minutes=self.opts[OPT_STALE_MINUTES])
        if now - self._started < max(limit, timedelta(minutes=10)):
            return
        for entity in self.monitored():
            state = self.hass.states.get(entity)
            if state is None or entity in self._silent:
                continue
            if state.state not in _BAD and dt_util.utcnow() - state.last_reported > limit:
                self._dropout(entity, now)
                self._silent.add(entity)

    def sensor_health(self) -> dict:
        now = dt_util.now()
        day = (now - timedelta(days=1)).isoformat()
        ent_reg, dev_reg = er.async_get(self.hass), dr.async_get(self.hass)
        out = {}
        for entity in self.monitored():
            times = self.dropouts.get(entity, [])
            state = self.hass.states.get(entity)
            battery = None
            entry = ent_reg.async_get(entity)
            if entry and entry.device_id:
                for other in er.async_entries_for_device(ent_reg, entry.device_id):
                    st = self.hass.states.get(other.entity_id)
                    if st and st.attributes.get("device_class") == "battery" and other.domain == "sensor":
                        try:
                            battery = float(st.state)
                        except ValueError:
                            pass
                        break
            out[entity] = {
                "last_24h": sum(1 for t in times if t >= day), "last_7d": len(times),
                "minutes_since_report": round((dt_util.utcnow() - state.last_reported).total_seconds() / 60) if state else None,
                "battery": battery,
            }
        return out

    # ---- events -----------------------------------------------------------------------------
    async def _tick(self, _now=None) -> None:
        await self.async_run()
        self._store.async_delay_save(self._payload, 600)   # the learned cooling rate

    @callback
    def _on_input(self, event: Event[EventStateChangedData]) -> None:
        if self._debounce:
            self._debounce()
        self._debounce = async_call_later(self.hass, DEBOUNCE_SECONDS, self._debounced)

    async def _debounced(self, _now=None) -> None:
        self._debounce = None
        await self.async_run()

    @callback
    def _on_device(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or old is None or new.state in _BAD or old.state in _BAD:
            return
        key = next(d for d in DEVICES if self.conf.get(d) == event.data["entity_id"])
        if key == CONF_AC and (old.state in ("cool", "dry")) != (new.state in ("cool", "dry")):   # the compressor started or stopped
            self.mem.ac_changed = dt_util.now()
        changed = old.state != new.state or (key == CONF_PURIFIER and old.attributes.get("percentage") != new.attributes.get("percentage")) \
            or (key == CONF_AC and old.attributes.get("temperature") != new.attributes.get("temperature"))
        if changed and event.context.id not in self._contexts:
            # Changed by hand (app, remote, the device's own buttons): leave it alone for a while.
            if not self.manual_until[key]:
                self._fire("taken_over_by_hand", device=key, state=new.state, percentage=new.attributes.get("percentage"))
            self.manual_until[key] = dt_util.now() + timedelta(minutes=self.opts[OPT_MANUAL_HOLD])
            self.owned[key] = False
            self.hass.async_create_task(self._save())
            self._notify()

    # ---- readings ---------------------------------------------------------------------------
    def _value(self, entity: str | None, stale: bool = False) -> float | None:
        state = self.hass.states.get(entity or "")
        if not state or state.state in _BAD:
            return None
        if stale and dt_util.utcnow() - state.last_reported > timedelta(minutes=self.opts[OPT_STALE_MINUTES]):
            return None        # not heard from: the Nedis living room sensor drops out for up to 90 min
        try:
            return float(state.state)
        except ValueError:
            return None

    def _num(self, key: str, stale: bool = False) -> float | None:
        return self._value(self.conf.get(key), stale)

    def _living(self) -> float | None:
        """The living room temperature, or the first backup that's fresh; remembers which it used."""
        for entity in [self.conf.get(CONF_LIVING_TEMP), *(self.conf.get(CONF_LIVING_BACKUP) or [])]:
            value = self._value(entity, stale=True)
            if value is not None:
                self.living_source = entity
                return value
        self.living_source = None
        return None

    def _voc_median(self) -> float | None:
        """Median of the last three VOC reports: one 6-minute spike can't start an air-out."""
        state = self.hass.states.get(self.conf.get(CONF_VOC) or "")
        value = self._value(self.conf.get(CONF_VOC), stale=True)
        if value is None or state is None:
            return None
        stamp = state.last_reported.isoformat()
        if not self._voc or self._voc[-1][0] != stamp:
            self._voc.append((stamp, value))
        return statistics.median(v for _, v in self._voc)

    def _state(self, key: str) -> str | None:
        state = self.hass.states.get(self.conf.get(key) or "")
        return state.state if state else None

    async def _forecast_high(self) -> float | None:
        entity = self.conf.get(CONF_WEATHER)
        if not entity:
            return None
        now = dt_util.now()
        if self._forecast and now - self._forecast[0] < timedelta(hours=1):
            return self._forecast[1]
        high = None
        try:
            result = await self.hass.services.async_call("weather", "get_forecasts", {"type": "daily"},
                                                         target={"entity_id": entity}, blocking=True, return_response=True)
            days = (result or {}).get(entity, {}).get("forecast") or []
            today = next((d for d in days if dt_util.parse_datetime(d.get("datetime", "")) and
                          dt_util.as_local(dt_util.parse_datetime(d["datetime"])).date() == now.date()), days[0] if days else None)
            high = float(today["temperature"]) if today and today.get("temperature") is not None else None
        except Exception as err:  # noqa: BLE001 - the forecast is a nice-to-have
            _LOGGER.debug("No forecast from %s: %s", entity, err)
        self._forecast = (now, high)
        return high

    async def _read(self) -> logic.Readings:
        persons = self.conf.get(CONF_PERSONS) or []
        home = not persons or any(self.hass.states.get(p) and self.hass.states.get(p).state == "home" for p in persons)
        bed = self.hass.states.get(self.conf.get(CONF_BED_PRESENCE) or "")
        weather = self.hass.states.get(self.conf.get(CONF_WEATHER) or "")
        try:
            outdoor = float(weather.attributes.get("temperature")) if weather and weather.attributes.get("temperature") is not None else None
        except (TypeError, ValueError):
            outdoor = None
        pollen = [v for v in (self._value(e) for e in self.conf.get(CONF_POLLEN) or []) if v is not None]
        strike = self._num(CONF_STRIKE_DISTANCE)
        eta, threat = self._num(CONF_STORM_ETA), self._num(CONF_STORM_THREAT)
        return logic.Readings(
            living=self._living(), humidity=self._num(CONF_LIVING_HUMIDITY, True), bedroom=self._num(CONF_BEDROOM_TEMP, True),
            voc=self._voc_median(), co2=self._num(CONF_CO2, True), pm25=self._num(CONF_PM25, True),
            outdoor=outdoor, pollen=max(pollen) if pollen else None, outdoor_aqi=self._num(CONF_OUTDOOR_AQI),
            strike_km=strike, storm_eta=eta, storm_threat=threat,
            in_bed=None if not bed or bed.state in _BAD else bed.state == "on",
            forecast_high=await self._forecast_high(),
            home=home, vented=self.vented, ac_mode=self._state(CONF_AC) or "off",
            purifier_on=self._state(CONF_PURIFIER) == "on", fan_on=self._state(CONF_FAN) == "on",
        )

    # ---- the run ----------------------------------------------------------------------------
    async def async_run(self) -> None:
        now = dt_util.now()
        self.readings = r = await self._read()
        plan = logic.decide(r, self.mem, self.opts, now)
        for key in DEVICES:
            if self.manual_until[key] and now >= self.manual_until[key]:
                self.manual_until[key] = None
                self._fire("handed_back", device=key)
        self._check_silent(now)
        if plan.thunder and not self.plan.thunder:
            # Thunder: whatever runs goes off now (ours or not); after that nothing starts, and a
            # device you switch back on by hand is left to you.
            self._fire("thunder_protection_started", reason=plan.thunder_reason, strike_km=r.strike_km,
                       storm_eta=r.storm_eta, storm_threat=r.storm_threat)
            for key, domain, service, data in ((CONF_AC, "climate", "set_hvac_mode", {"hvac_mode": "off"}),
                                               (CONF_PURIFIER, "fan", "turn_off", {}), (CONF_FAN, "fan", "turn_off", {})):
                if self.conf.get(key) and self._state(key) not in (None, "off", *_BAD):
                    await self._call(domain, service, self.conf[key], **data)
                    self.owned[key] = False
                    self.manual_until[key] = None
            await self._save()
        elif self.plan.thunder and not plan.thunder:
            self._fire("thunder_protection_ended", strike_km=r.strike_km)
        held = {k: bool(self.manual_until[k]) for k in DEVICES}
        if self.conf.get(CONF_AC):
            await self._drive_ac(plan, held[CONF_AC], r)
        if self.conf.get(CONF_PURIFIER):
            await self._drive_purifier(plan, held[CONF_PURIFIER], r)
        if self.conf.get(CONF_FAN):
            await self._drive_fan(plan, held[CONF_FAN], r)
        if plan.air_out != self.plan.air_out or (plan.air_out and plan.air_out_reason != self.plan.air_out_reason):
            self._fire("air_out_started" if plan.air_out else "air_out_cleared", reason=plan.air_out_reason or self.plan.air_out_reason,
                       minutes=plan.air_out_minutes, voc=r.voc, co2=r.co2, indoor_temperature=r.living, outdoor_temperature=r.outdoor)
        self.plan = plan
        self._notify()

    def _label(self, plan_state: str, held: bool) -> str:
        return "manual" if held else plan_state if self.auto else "paused"

    async def _call(self, domain: str, service: str, entity: str, **data: Any) -> None:
        context = Context()
        self._contexts = (self._contexts + [context.id])[-20:]
        self.last_action[entity] = f"{domain}.{service} {data or ''}".strip()
        await self.hass.services.async_call(domain, service, {"entity_id": entity, **data}, blocking=True, context=context)

    async def _drive_ac(self, plan: logic.Plan, held: bool, r: logic.Readings) -> None:
        entity = self.conf[CONF_AC]
        plan.ac = self._label(plan.ac, held)
        if held or not self.auto or plan.ac == "no_data":
            return
        if plan.ac_mode != "off":
            if r.ac_mode != plan.ac_mode and (r.ac_mode == "off" or self.owned[CONF_AC]):
                await self._call("climate", "set_hvac_mode", entity, hvac_mode=plan.ac_mode)
                self.owned[CONF_AC] = True
                await self._save()
                self._fire({"cool": "cooling_started", "dry": "drying_started", "fan_only": "fan_only_started"}[plan.ac_mode],
                           reason=plan.ac, temperature=plan.data.get("control_temperature"), humidity=r.humidity,
                           setpoint=plan.ac_setpoint if plan.ac_mode == "cool" else None, outdoor_temperature=r.outdoor)
            state = self.hass.states.get(entity)
            if (plan.ac_mode == "cool" and self.owned[CONF_AC] and plan.ac_setpoint is not None and state
                    and state.attributes.get("temperature") != plan.ac_setpoint):
                await self._call("climate", "set_temperature", entity, temperature=plan.ac_setpoint)
        elif r.ac_mode != "off" and self.owned[CONF_AC]:
            await self._call("climate", "set_hvac_mode", entity, hvac_mode="off")
            self.owned[CONF_AC] = False
            await self._save()
            self._fire("ac_stopped", reason=plan.ac, previous_mode=r.ac_mode, temperature=r.living, humidity=r.humidity)

    async def _drive_purifier(self, plan: logic.Plan, held: bool, r: logic.Readings) -> None:
        entity = self.conf[CONF_PURIFIER]
        if plan.purifier == "clearing" and not self.owned[CONF_PURIFIER]:
            plan.purifier, plan.purifier_pct = "off", 0          # running, but not ours: we only clear what we started
        plan.purifier = self._label(plan.purifier, held)
        if held or not self.auto or plan.purifier == "no_data":
            return
        if plan.purifier_pct:
            state = self.hass.states.get(entity)
            if not r.purifier_on or (state and state.attributes.get("percentage") != plan.purifier_pct):
                if not r.purifier_on:
                    self.owned[CONF_PURIFIER] = True
                    await self._save()
                if self.owned[CONF_PURIFIER]:
                    await self._call("fan", "turn_on", entity, percentage=plan.purifier_pct)
                    self._fire("purifier_speed_changed" if r.purifier_on else "purifier_started",
                               reason=plan.purifier, percentage=plan.purifier_pct, pm25=r.pm25)
        elif r.purifier_on and self.owned[CONF_PURIFIER]:
            await self._call("fan", "turn_off", entity)
            self.owned[CONF_PURIFIER] = False
            await self._save()
            self._fire("purifier_stopped", pm25=r.pm25)

    async def _drive_fan(self, plan: logic.Plan, held: bool, r: logic.Readings) -> None:
        entity = self.conf[CONF_FAN]
        plan.fan = self._label(plan.fan, held)
        if held or not self.auto:
            return
        if plan.fan_on and not r.fan_on:
            await self._call("fan", "turn_on", entity)
            self.owned[CONF_FAN] = True
            await self._save()
            self._fire("bedroom_fan_started", reason=plan.fan, temperature=r.bedroom, pm25=r.pm25)
        elif not plan.fan_on and r.fan_on and self.owned[CONF_FAN]:
            await self._call("fan", "turn_off", entity)
            self.owned[CONF_FAN] = False
            await self._save()
            self._fire("bedroom_fan_stopped", temperature=r.bedroom, pm25=r.pm25)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    def diagnostics(self) -> dict:
        return {
            "auto": self.auto, "vented": self.vented, "owned": self.owned,
            "manual_until": {k: v.isoformat() if v else None for k, v in self.manual_until.items()},
            "readings": asdict(self.readings), "plan": asdict(self.plan), "options": self.opts,
            "memory": {k: (v.isoformat() if isinstance(v, datetime) else str(v) if isinstance(v, tuple) else v) for k, v in asdict(self.mem).items()},
            "living_source": self.living_source, "sensor_health": self.sensor_health(),
            "last_action": self.last_action,
        }
