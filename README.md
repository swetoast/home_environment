# Home Environment

[![HACS][hacs-badge]][hacs-url]

**Home Environment** is a Home Assistant integration that provides room management for cooling, particle filtration and ventilation advice using the sensors and devices already in your home. It can control an air conditioner, air purifier and room fan, while explaining its decisions through Home Assistant entities.

It **never enables heating**. Cooling and drying on a portable air conditioner require confirmation that its exhaust is fitted.

## Features

- **Cooling and dehumidification:** Uses room temperature and humidity, with separate start and stop thresholds to avoid rapid switching.
- **Forecast-based pre-cooling:** Can start cooling early on forecast hot days, using a cooling rate learned from previous runs. No electricity-price sensors or tariffs are involved.
- **Night and evening comfort:** Can use a separate room temperature and a presence sensor for nighttime and evening cooling decisions.
- **Away behavior:** Uses configured `person` entities to reduce cooling while nobody is home, with a maximum away temperature.
- **Free cooling advice:** Suggests opening windows when outdoor air is cooler and sufficiently clean, and can briefly defer starting the compressor.
- **Air-quality response:** Runs the purifier according to PM2.5, and can run the room fan for comfort or particle spikes. Suggests airing out when VOC or CO₂ is high.
- **Outdoor air checks:** Avoids recommending ventilation when pollen or outdoor AQI is above configured limits.
- **Thunder protection:** Turns controlled devices off when nearby strikes, approaching storms or storm threat exceed configured thresholds, then holds protection for a clearing period.
- **Manual control respected:** When you change a device yourself, the integration leaves that device alone for a configurable time.
- **Sensor monitoring:** Uses backup primary room temperature sensors when the primary reading is unavailable or stale, and reports sensor dropouts.
- **Activity events:** Records actual device changes, air-out advice changes and manual takeovers.

## Requirements

- Home Assistant **2026.11 or newer**
- Python dependency: `probatio` is imported by the integration's configuration flow. Ensure the integration's manifest declares any required dependency before installation.
- A compatible device is needed for automatic equipment control. You can configure only the sensors and devices you use.

## Installation

### HACS

1. Open **HACS → Custom repositories**.
2. Add `https://github.com/swetoast/home_environment/` as an **Integration**.
3. Find **Home Environment**, install it and restart Home Assistant.

### Manual

1. Copy the `home_environment` integration directory to `config/custom_components/home_environment/` in your Home Assistant configuration directory.
2. Restart Home Assistant.

## Configuration

Go to **Settings → Devices & services → Add integration → Home Environment**.

Home Environment uses **one configuration entry for a home**, not separate global and per-room entries. Give the entry a name and select the sensors and devices available to you. All entity selections are optional.

### Sensors and devices

| Setting | Purpose |
|---|---|
| Primary room temperature | Primary temperature for AC cooling decisions |
| Backup temperatures | Ordered fallback sensors when the primary temperature is stale |
| Room humidity | Controls AC dry mode |
| Secondary room temperature | Fan control and night and evening cooling |
| Room presence | Helps determine when night mode applies |
| Room VOC | Air-out advice when VOC stays elevated |
| Room CO₂ | Air-out advice when CO₂ is high |
| PM2.5 | Purifier speed and particle-triggered room fan |
| Weather (forecast) | Outdoor temperature and forecast high |
| Pollen sensors | Prevents air-out advice during high pollen (multiple sensors supported) |
| Outdoor air quality | Prevents air-out advice during poor outdoor AQI |
| People who live here | Home/away detection; empty means always occupied |
| Closest lightning strike | Distance-based thunder protection |
| Storm arrival | Time-based thunder protection |
| Storm threat | Threat-score-based thunder protection |
| Air conditioner | Climate entity for cooling, drying and fan-only operation |
| Air purifier | Fan entity with percentage control |
| Room fan | Fan or switch entity selected for room airflow |

Some fields may be suggested from an older Environment Engine configuration when you first set up Home Environment. This does not migrate or replace the old integration automatically.

### Main options and defaults

Adjust these under the integration's **Configure** options.

| Option | Default | Behavior |
|---|---:|---|
| Start cooling at | 25 °C | Start daytime cooling |
| Cool down to | 24 °C | Stop threshold for daytime cooling |
| Night temperature | 25 °C | Night cooling target with a 0.5 °C band |
| Night starts / ends | 22:00 / 07:00 | Time window when room presence is unavailable |
| Evening cooling starts at | 21:00 | Start using the secondary room temperature for evening cooling |
| Evening room target | 23.5 °C | Temperature target for evening cooling |
| Pre-cool when forecast high is at least | 25 °C | Enables forecast-based early cooling |
| Pre-cool no earlier than / done by | 10:00 / 17:00 | Limits the pre-cooling window |
| Cool when away only above | 28 °C | Higher cooling threshold when nobody is home |
| Air out instead when outside is cooler by | 2 °C | Outdoor temperature advantage needed for free-cooling advice |
| Wait for airing out before cooling | 60 min | Maximum period to try free cooling first, when conditions allow |
| AC shortest run / rest | 20 / 10 min | Compressor cycling protection |
| Dry the air from / down to | 60% / 55% | Humidity thresholds for dry mode |
| AC fan only from / off at | 24 / 23.5 °C | Fan-only comfort thresholds |
| Room fan on / off at | 24 / 23.5 °C | Room comfort thresholds |
| Purifier starts at PM2.5 | 5 µg/m³ | Starts particle filtration |
| Medium / high purifier speed from | 12 / 25 µg/m³ | Higher purifier speed thresholds |
| PM2.5 clear below / for | 2 µg/m³ / 10 min | Conditions to stop purification |
| Air out when VOC is at least / for | 300 ppb / 30 min | Sustained VOC threshold |
| VOC clear below | 220 ppb | VOC recovery threshold |
| Air out when CO₂ is at least | 1,000 ppm | CO₂ ventilation threshold |
| CO₂ clear below | 900 ppm | CO₂ recovery threshold |
| No airing out from pollen | 30 grains/m³ | Outdoor pollen limit |
| No airing out from outdoor AQI | 60 | Outdoor AQI limit |
| Sensor stale after | 30 min | Stale-reading and dropout threshold |
| Thunder protection within | 15 km | Nearby strike threshold |
| Storm arriving within | 20 min | Approaching-storm threshold |
| Storm threat of | 70% | Threat threshold |
| Back on after last close storm | 30 min | Thunder protection clearing period |
| Leave device alone after manual change | 120 min | Manual override hold |

## Entities

Entities are created based on configured devices and sensors. Suggested entity IDs use the `home_environment` prefix. They are listed as provided by the integration, even when an ID contains a room-specific label. Home Assistant may assign a different ID if one is already taken.

| Entity | Kind | What it reports or controls |
|---|---|---|
| `sensor.home_environment_air_conditioner` | Sensor | AC decision, mode, setpoint and cooling context; created when an AC is configured |
| `sensor.home_environment_air_purifier` | Sensor | Purifier decision and requested speed; created when a purifier is configured |
| `sensor.home_environment_bedroom_fan` | Sensor | Room fan decision; created when a fan is configured |
| `sensor.home_environment_sensor_dropouts` | Sensor | Dropouts in the last 24 hours, with per-sensor details; created when monitored sensors are configured |
| `binary_sensor.home_environment_air_out` | Binary sensor | Whether airing out is recommended and why; created when VOC, CO₂ or weather is configured |
| `binary_sensor.home_environment_thunder_protection` | Binary sensor | Active thunder protection and storm context; created when storm inputs are configured |
| `switch.home_environment_automatic` | Switch | Enables or pauses automatic device commands |
| `switch.home_environment_exhaust_vented` | Switch | Confirms the portable AC exhaust is fitted; created when an AC is configured |
| `event.home_environment_activity` | Event | Device activity, ventilation advice and manual-control changes |

**Automatic control starts enabled** unless a previously saved switch state says otherwise. If you want to observe decisions without commands, turn **Automatic** off first. The exhaust confirmation starts off unless a saved state says otherwise.

## How decisions work

### Air conditioner

The integration chooses between `cool`, `dry`, `fan_only` and `off`; it never requests heat. Cooling uses the primary room temperature by day, with separate targets at night or in the evening, based on the secondary room temperature when available. When the forecast predicts a hot day, it may start pre-cooling earlier using the measured cooling rate.

Cooling and drying are gated by **AC exhaust fitted**. Without vent confirmation, the compressor is not requested. Fan-only operation does not need exhaust confirmation. Minimum run and rest periods protect the compressor from frequent cycling.

If outdoor air is sufficiently cooler and the pollen/AQI checks allow ventilation, the integration can recommend airing out and briefly postpone starting cooling. The **Air out** entity provides advice; it does not open windows automatically.

### Air purifier and room fan

The purifier reacts to PM2.5 with low, medium and high requested speeds. It remains at low speed during night hours and waits for sustained clean readings before switching off.

The room fan runs when its monitored room is warm or PM2.5 is elevated. A fan with a HEPA filter can therefore be used for both comfort and particles. VOC and CO₂ instead produce ventilation advice, rather than being treated as pollutants a particulate filter will remove.

### Thunder protection

A close lightning strike, approaching storm or high storm-threat score triggers protection. On entering protection, the controller turns off configured devices and suppresses normal operation until the clearing period expires. A device manually restarted during protection is treated as a manual takeover.

### Manual changes and saved state

The controller tracks devices it turned on itself and generally avoids switching off equipment it did not start. If you operate a device manually, the integration pauses control of that device for the configured hold period. Automatic control, exhaust confirmation and the learned cooling rate are saved across restarts.

## Troubleshooting

**The AC will not cool or dry.** Check **AC exhaust fitted**. Cooling and drying require that switch to be on. Also check temperature thresholds, compressor rest time, manual hold and thunder protection.

**Nothing is being controlled.** Check **Automatic** and whether the relevant device is configured. Look at its decision sensor for the current state.

**Air out is not suggested.** Check the outdoor pollen and AQI limits, weather temperature, and the VOC/CO₂ thresholds. Air-out advice is intentionally suppressed when outside air is unsuitable.

**The purifier does not respond to VOC or CO₂.** This is intentional. Purifier control is based on PM2.5; elevated VOC or CO₂ prompts ventilation advice.

**A sensor is missing.** Check **Sensor dropouts**. If the primary room temperature sensor is stale, the integration tries configured backup sensors in order.

**A device changed by hand is not being overridden.** The manual hold is intentional. The default is 120 minutes.

**Need more detail?** Download the integration diagnostics from Home Assistant. They include current readings, decisions, options, sensor health and recent commands.

## Contributing

Issues and pull requests are welcome at the [Home Environment repository](https://github.com/swetoast/home_environment/).

## License

See the repository's `LICENSE` file.

[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[hacs-url]: https://github.com/hacs/integration
