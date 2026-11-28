"""The decisions, as plain functions (no Home Assistant): readings + memory + options -> what each
device should do and why. The controller applies them; the replay test runs them on history."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time

from .const import (
    OPT_AC_FAN_OFF, OPT_AC_FAN_ON, OPT_AC_MIN_OFF, OPT_AC_MIN_ON, OPT_AQI_MAX, OPT_AWAY_MAX, OPT_CO2_AIR_OUT,
    OPT_CO2_CLEAR, OPT_COOL_START, OPT_COOL_STOP, OPT_DRY_START, OPT_DRY_STOP, OPT_EVENING_FROM,
    OPT_EVENING_TARGET, OPT_FAN_OFF, OPT_FAN_ON, OPT_FREE_DELTA, OPT_FREE_WAIT, OPT_NIGHT_END,
    OPT_NIGHT_SETPOINT, OPT_NIGHT_START, OPT_PM_CLEAR, OPT_PM_CLEAR_MINUTES, OPT_PM_HIGH, OPT_PM_MEDIUM,
    OPT_PM_START, OPT_POLLEN_MAX, OPT_PRECOOL_BY, OPT_PRECOOL_EARLIEST, OPT_PRECOOL_FORECAST,
    OPT_STORM_CLEAR, OPT_STORM_ETA, OPT_STORM_KM, OPT_STORM_THREAT,
    OPT_VOC_AIR_OUT, OPT_VOC_CLEAR, OPT_VOC_MINUTES,
)

DEFAULT_COOL_RATE = 0.3      # C an hour: between a run's 0.5 and the hourly 0.1-0.16 measured in 2025
WARM_RATE = 0.1              # C an hour the living room gains with the AC off on a warm day (2025)


@dataclass
class Readings:
    living: float | None = None          # living room temperature (the AC's room), backups applied
    humidity: float | None = None        # living room humidity, %
    bedroom: float | None = None         # bedroom temperature (the fan's room)
    voc: float | None = None             # bedroom VOC, ppb (median of the last 3 readings)
    co2: float | None = None             # bedroom CO2, ppm
    pm25: float | None = None            # PM2.5, ug/m3
    outdoor: float | None = None         # outdoor temperature, C
    pollen: float | None = None          # highest pollen count, grains/m3
    outdoor_aqi: float | None = None     # European AQI
    forecast_high: float | None = None   # today's forecast high, C
    strike_km: float | None = None       # closest lightning strike, km
    storm_eta: float | None = None       # minutes until a storm arrives
    storm_threat: float | None = None    # storm threat score, %
    home: bool = True                    # anyone home
    in_bed: bool | None = None           # bedroom presence (None: no sensor or unavailable)
    vented: bool = False                 # the portable AC's exhaust is fitted
    ac_mode: str = "off"                 # the AC's mode now: off, cool, dry, fan_only, ...
    purifier_on: bool = False
    fan_on: bool = False


@dataclass
class Memory:
    """What the engine remembers between ticks (the cooling rate is kept across restarts)."""
    ac_changed: datetime | None = None   # when the compressor last started or stopped
    pm_low_since: datetime | None = None
    voc_high_since: datetime | None = None
    free_since: datetime | None = None   # since when airing out would cool instead
    air_out: bool = False
    cool_rate: float = DEFAULT_COOL_RATE  # learned from real runs
    run_start: tuple[datetime, float] | None = None   # (start, temperature) of the cooling run
    storm_last: datetime | None = None   # the last time a storm was close (protection runs until 30 min after)


@dataclass
class Plan:
    ac: str = "off"                      # one of AC_STATES
    ac_mode: str = "off"                 # the mode to set: off, cool, dry or fan_only (never heat: no heating element)
    ac_setpoint: float | None = None
    purifier: str = "off"                # one of PURIFIER_STATES
    purifier_pct: int = 0
    fan: str = "off"                     # one of FAN_STATES
    fan_on: bool = False
    air_out: bool = False
    air_out_reason: str | None = None    # "cooler_outside", "voc" or "co2"
    air_out_minutes: int | None = None   # how long to air out (None: while it's cooler outside)
    thunder: bool = False                # thunder protection: devices off, nothing starts
    thunder_reason: str | None = None    # "strike", "arriving" or "threat"
    data: dict = field(default_factory=dict)


def parse_time(value, default: str) -> time:
    try:
        parts = [int(float(p)) for p in str(value or default).split(":")]
        return time(parts[0], parts[1])
    except (ValueError, IndexError):
        h, m = default.split(":")[:2]
        return time(int(h), int(m))


def in_window(now: time, start: time, end: time) -> bool:
    return start <= now < end if start <= end else (now >= start or now < end)


def _minutes(since: datetime | None, now: datetime) -> float:
    return (now - since).total_seconds() / 60 if since else 1e9


def _hours(t: time) -> float:
    return t.hour + t.minute / 60


def is_night(r: Readings, o: dict, now: datetime) -> bool:
    """Night: from going to bed (bedroom presence after 21:00) until morning; the clock without it."""
    clock = in_window(now.time(), parse_time(o[OPT_NIGHT_START], "22:00"), parse_time(o[OPT_NIGHT_END], "07:00"))
    if r.in_bed is None:
        return clock
    if in_window(now.time(), time(21, 0), time(10, 0)):
        return r.in_bed or (clock and now.time() < time(6, 0))   # asleep elsewhere: still night before 06
    return False


def outside_ok(r: Readings, o: dict) -> bool:
    """Opening a window is a good idea: no pollen or polluted air coming in."""
    return (r.pollen is None or r.pollen < o[OPT_POLLEN_MAX]) and (r.outdoor_aqi is None or r.outdoor_aqi < o[OPT_AQI_MAX])


def air_out_minutes(outdoor: float | None) -> int:
    """Cross-draught times: short when it's cold out (the room cools fast), longer when mild."""
    if outdoor is None:
        return 10
    return 5 if outdoor <= 0 else 10 if outdoor <= 10 else 15 if outdoor <= 18 else 20


def learn_cooling(mem: Memory, r: Readings, now: datetime) -> None:
    """Measure each cooling run: the temperature drop per hour, folded into the remembered rate."""
    cooling = r.ac_mode == "cool" and r.living is not None
    if cooling and mem.run_start is None:
        mem.run_start = (now, r.living)
    elif mem.run_start and (not cooling or _minutes(mem.run_start[0], now) >= 60):
        start, t0 = mem.run_start
        hours = (now - start).total_seconds() / 3600
        if hours >= 0.5 and r.living is not None:
            rate = max(0.02, min(1.5, (t0 - r.living) / hours + WARM_RATE))   # what it removed, warm-up included
            mem.cool_rate = round(0.7 * mem.cool_rate + 0.3 * rate, 3)
        mem.run_start = (now, r.living) if cooling else None


def storm_close(r: Readings, o: dict) -> str | None:
    """Why a storm counts as close: a strike nearby, one about to arrive, or a high threat."""
    if r.strike_km is not None and r.strike_km <= o[OPT_STORM_KM]:
        return "strike"
    if r.storm_eta is not None and 0 <= r.storm_eta <= o[OPT_STORM_ETA]:
        return "arriving"
    if r.storm_threat is not None and r.storm_threat >= o[OPT_STORM_THREAT]:
        return "threat"
    return None


def decide(r: Readings, mem: Memory, o: dict, now: datetime) -> Plan:
    p = Plan()
    # ---- Thunder protection: before anything else -------------------------------------------
    why = storm_close(r, o)
    if why:
        mem.storm_last = now
        p.thunder_reason = why
    p.thunder = mem.storm_last is not None and _minutes(mem.storm_last, now) < o[OPT_STORM_CLEAR]
    if not p.thunder:
        mem.storm_last = None
    night = is_night(r, o, now)
    learn_cooling(mem, r, now)
    ok_out = outside_ok(r, o)

    # ---- Air out instead of cooling: when it's warm inside and clearly cooler outside ---------
    t = r.living
    free = (t is not None and r.outdoor is not None and ok_out and r.home
            and t >= o[OPT_COOL_START] and r.outdoor <= t - o[OPT_FREE_DELTA])
    mem.free_since = (mem.free_since or now) if free else None

    # ---- Air conditioner: cool, dry (both need the exhaust fitted), or fan only --------------
    # Cool and dry run the compressor (min run / rest apply); fan only is about 50 W. It lists a
    # heat mode but has no heating element, so heat is never used.
    compressor_on = r.ac_mode in ("cool", "dry")
    held = _minutes(mem.ac_changed, now)
    h = r.humidity
    want_cool = want_dry = False
    mode = "off"
    if t is None:
        p.ac, p.ac_mode = "no_data", r.ac_mode
    else:
        control = t                                   # the temperature the cooling follows
        evening_from = parse_time(o[OPT_EVENING_FROM], "21:00")
        if r.vented:
            # Pre-cool: start as early as the learned rate needs to reach the target by late afternoon.
            target = o[OPT_COOL_STOP] - 0.5
            need_h = max(0.0, t - target) / max(0.05, mem.cool_rate - WARM_RATE)
            start_at = _hours(parse_time(o[OPT_PRECOOL_BY], "17:00")) - min(need_h, 8.0)
            precool_window = (not night and r.home and r.forecast_high is not None
                              and r.forecast_high >= o[OPT_PRECOOL_FORECAST]
                              and max(_hours(parse_time(o[OPT_PRECOOL_EARLIEST], "10:00")), start_at) <= _hours(now.time())
                              < _hours(evening_from))
            evening = not night and r.home and now.time() >= evening_from and r.bedroom is not None
            if not r.home:
                mode, start, stop = "away_guard", o[OPT_AWAY_MAX], o[OPT_AWAY_MAX] - 1.0
            elif night:
                # Overnight the bedroom is what matters (the living room AC cools it through the open door).
                control = r.bedroom if r.bedroom is not None else t
                mode, start, stop = "night", o[OPT_NIGHT_SETPOINT] + 0.5, o[OPT_NIGHT_SETPOINT] - 0.5
            elif evening:
                control = r.bedroom
                mode, start, stop = "evening", o[OPT_EVENING_TARGET] + 0.5, o[OPT_EVENING_TARGET]
            elif precool_window:
                mode, start, stop = "precool", o[OPT_COOL_STOP] + 0.3, target
            else:
                mode, start, stop = "cooling", o[OPT_COOL_START], o[OPT_COOL_STOP]
            want_cool = control > stop if r.ac_mode == "cool" else control >= start
            want_dry = not want_cool and h is not None and (h > o[OPT_DRY_STOP] if r.ac_mode == "dry" else h >= o[OPT_DRY_START])
            # Airing out cools for free: hold the compressor back for a while (fan only still runs),
            # unless it's already running or the room is well past the start.
            if (want_cool and free and r.ac_mode != "cool" and _minutes(mem.free_since, now) < o[OPT_FREE_WAIT]
                    and control < o[OPT_COOL_START] + 2):
                want_cool = False
                mode = "air_out_first"
            p.ac_setpoint = stop
            p.data.update(ac_start=start, ac_stop=stop, control_temperature=control, precool_from=round(start_at, 2))
        # Fan only while someone is up in the living room: not at night (you're in the bedroom then).
        want_fan = (not want_cool and not want_dry and r.home and not night
                    and (t >= o[OPT_AC_FAN_ON] or (r.ac_mode == "fan_only" and t > o[OPT_AC_FAN_OFF])))
        want_compressor = want_cool or want_dry
        if compressor_on and not want_compressor and held < o[OPT_AC_MIN_ON]:
            p.ac, p.ac_mode = "min_run", r.ac_mode                    # let the compressor finish its run
        elif not compressor_on and want_compressor and held < o[OPT_AC_MIN_OFF]:
            p.ac, p.ac_mode = "rest", ("fan_only" if r.ac_mode == "fan_only" else "off")
        elif want_cool:
            p.ac, p.ac_mode = mode, "cool"
        elif want_dry:
            p.ac, p.ac_mode = "drying", "dry"
        elif mode == "air_out_first":
            p.ac, p.ac_mode = "air_out_first", ("fan_only" if want_fan else "off")
        elif want_fan:
            p.ac, p.ac_mode = "circulating", "fan_only"
        else:
            p.ac, p.ac_mode = ("off" if r.vented else "not_vented"), "off"
        p.data.update(humidity=h, cool_rate=mem.cool_rate)

    # ---- Air purifier: particles only (it does nothing measurable for VOC) --------------------
    pm = r.pm25
    if pm is None:
        p.purifier, p.purifier_pct = ("no_data", 0)
    else:
        def level(v: float) -> tuple[str, int]:
            name, pct = ("high", 100) if v >= o[OPT_PM_HIGH] else ("medium", 66) if v >= o[OPT_PM_MEDIUM] else ("low", 33)
            if night and pct > 33:
                name, pct = "low", 33                   # quiet at night
            return name, pct
        if pm >= o[OPT_PM_START]:
            mem.pm_low_since = None
            p.purifier, p.purifier_pct = level(pm)
        elif r.purifier_on:
            if pm <= o[OPT_PM_CLEAR]:
                mem.pm_low_since = mem.pm_low_since or now
                if _minutes(mem.pm_low_since, now) >= o[OPT_PM_CLEAR_MINUTES]:
                    p.purifier, p.purifier_pct, mem.pm_low_since = "off", 0, None
                else:
                    p.purifier, p.purifier_pct = "clearing", 33
            else:
                mem.pm_low_since = None
                p.purifier, p.purifier_pct = "clearing", level(pm)[1]
        else:
            mem.pm_low_since = None

    # ---- Bedroom fan (HEPA): summer comfort when home, and help on particle spikes -------------
    comfort = r.home and r.bedroom is not None and (r.bedroom >= o[OPT_FAN_ON] or (r.fan_on and r.bedroom > o[OPT_FAN_OFF]))
    particles = pm is not None and pm >= o[OPT_PM_MEDIUM]
    p.fan, p.fan_on = ("particles", True) if particles else ("comfort", True) if comfort else ("off", False)

    # ---- Air out: cooler outside, or bedroom VOC / CO2 (the only things that clear them) -------
    voc, co2 = r.voc, r.co2
    if voc is not None and voc >= o[OPT_VOC_AIR_OUT]:
        mem.voc_high_since = mem.voc_high_since or now
    elif voc is not None:
        mem.voc_high_since = None
    voc_due = mem.voc_high_since is not None and _minutes(mem.voc_high_since, now) >= o[OPT_VOC_MINUTES]
    co2_due = co2 is not None and co2 >= o[OPT_CO2_AIR_OUT]
    if (voc_due or co2_due) and ok_out:
        mem.air_out = True
    elif mem.air_out and (not ok_out or ((voc is None or voc < o[OPT_VOC_CLEAR]) and (co2 is None or co2 < o[OPT_CO2_CLEAR]))):
        mem.air_out = False
    if free:
        p.air_out, p.air_out_reason, p.air_out_minutes = True, "cooler_outside", None
    elif mem.air_out:
        p.air_out = True
        p.air_out_reason = "co2" if co2_due or (co2 or 0) >= o[OPT_CO2_CLEAR] else "voc"
        p.air_out_minutes = air_out_minutes(r.outdoor)
    if p.thunder:
        # Surges: everything off and nothing starts until 30 minutes after the last close strike.
        p.ac, p.ac_mode = "thunder", "off"
        p.purifier, p.purifier_pct = "thunder", 0
        p.fan, p.fan_on = "thunder", False
        p.thunder_reason = p.thunder_reason or "strike"
        p.data.update(storm_minutes_left=round(o[OPT_STORM_CLEAR] - _minutes(mem.storm_last, now)))
    p.data.update(night=night, outside_ok=ok_out,
                  voc_high_minutes=round(_minutes(mem.voc_high_since, now)) if mem.voc_high_since else 0)
    return p
