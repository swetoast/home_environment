# Environment Engine

[![HACS][hacs-badge]][hacs-url]

An autonomous cooling, air-quality and humidity controller for Home Assistant.

Environment Engine works with the sensors and devices already in your rooms. It decides when to cool, circulate air, dehumidify, shade windows, protect against poor outdoor air, run a purifier, or leave everything alone.

**It never heats.** It manages cooling, air quality and humidity without competing with your heating system.

## Highlights

- **Your setpoint comes first.** Above your target temperature, the engine calls for cooling whenever the equipment can safely run.
- **Learns your room.** Models heat entering the room, solar gain, cooling performance and occupancy to anticipate rising temperatures.
- **Responds to outdoor air.** Seals against smoke, pollen and harmful gases, while using filtration for pollutants a purifier can actually capture.
- **Safety first.** Smoke, outlet overload and nearby lightning trigger protective holds.
- **Works with what you have.** Sensor and device slots are optional, and a basic room with a fan and thermometer can still benefit.
- **Observe before enabling control.** Auto Apply can stay off while you review decisions.

## Requirements

- Home Assistant 2026.11 or newer
- At least one climate, fan or purifier entity to control
- No external dependencies, cloud service or API keys

## Installation

### HACS

1. In HACS, open **Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/swetoast/home_environment/` as an **Integration**.
3. Search for **Environment Engine**, install it and restart Home Assistant.

### Manual

1. Copy `custom_components/environment_engine` to your Home Assistant `config/custom_components` directory.
2. Restart Home Assistant.

## Configuration

Configure the integration through **Settings → Devices & Services → Add Integration → Environment Engine**. No `configuration.yaml` entries are required.

### Global entry

Add one global entry for data shared across rooms. Every field is optional.

| Field | Used for |
|---|---|
| Weather (outdoor) | Outdoor temperature and weather conditions |
| Forecast source | Forecast highs and anticipating hot afternoons |
| Outdoor air quality (AQI or PM) | Protecting rooms during outdoor pollution events |
| Outdoor pollen (grains/m³) | Sealing and filtering during pollen peaks |
| Outdoor gas (ozone / CO / NO₂) | Sealing during gas pollution events |
| Lightning sensor (Blitzortung) | Protective holds during nearby storms |

### Room entry

Add one entry for each room. Every slot is optional and can accept multiple entities.

| Section | Slots |
|---|---|
| **Climate & comfort** | Air conditioner / heat pump, indoor temperature, fan, blinds, light level |
| **Air quality** | AQI, PM1, PM2.5, PM10, purifier, purifier ionizer, ventilation, CO₂, VOC |
| **Humidity** | Indoor humidity, humidifier / dehumidifier |
| **Presence & safety** | Occupancy, window/door contact, smoke alarm, outlet overload, exhaust vent contact |

Start with **Auto Apply** off. The engine can evaluate conditions and report its decisions without sending device commands. Enable it when you are ready for automatic control.

> After changing the config flow, fully restart Home Assistant. Reloading alone may not refresh cached integration translations.

## Options

Options have inline help in the configuration flow. Key settings include:

| Option | Default | What it does |
|---|---|---|
| Target temperature | 22 °C | Requested room temperature for cooling |
| Humidity sensitivity | Normal | Dew-point sensitivity for humidity-aware cooling and dehumidification: Tolerant 17 °C, Normal 15 °C, Sensitive 13 °C, Very sensitive 11 °C |
| Quiet hours | Off | Nightly period that limits compressor operation, subject to the high-temperature override |
| Cool anyway above | 26 °C | Temperature at which cooling overrides quiet hours |
| Let an empty home drift up to | 4 °C | Permitted rise above target when unoccupied; `0` allows unrestricted drift |
| Dry the coil after cooling | 120 s | Brief fan run after cooling to help dry the coil; `0` disables it |
| Lightning reaction radius | 40 km | Distance within which lightning can trigger a protective hold |
| Pollen threshold | 1.0 grains/m³ | Outdoor pollen level that triggers protective air handling |
| Portable AC | Off | Requires a confirmed exhaust vent before compressor operation |
| Auto Apply | Off | Switches between decision-only and automatic control |

## Entities

Each room entry creates the following entities:

| Entity | Type | Purpose |
|---|---|---|
| Decision | Sensor | Current device decisions and their explanations |
| Cooling Demand | Sensor (%) | Cooling demand and its contributing conditions |
| Effectiveness | Sensor (%) | Performance relative to the room's learned baseline |
| Air Conditioner Used Today | Sensor (h) | Daily air-conditioner runtime |
| Air Purifier Used Today | Sensor (h) | Daily purifier runtime |
| Struggling To Cool | Binary sensor | Cooling is active but room temperature keeps rising |
| Unexplained Heat | Binary sensor | Warming that the learned model cannot explain |
| Filter Due | Binary sensor | Filter maintenance indicated by performance or runtime |
| Blocked | Binary sensor | A protective hold is active |
| Invalid Entities | Binary sensor | A configured entity is missing or unavailable |
| Diagnostics | Sensor | Engine capabilities, learning and safety diagnostics |
| Auto Apply | Switch | Enable or disable automatic commands |
| Exhaust Vented | Switch | Manual vent confirmation for a portable AC |
| Apply Decision | Button | Apply the current decision immediately |
| Refresh Decision | Button | Re-evaluate current conditions |
| Reset Learning | Button | Clear the room's learned model |

## How it decides

**The target temperature is the cooling reference.** Humidity and predicted heat can increase cooling demand, but do not replace the temperature you set. Safety and equipment protections can temporarily prevent compressor operation.

1. **Safety hold:** Stop affected equipment while the hazard persists.
2. **Above target, compressor available:** Cool the room.
3. **Above target, compressor unavailable:** Use fan-only operation where appropriate.
4. **At target, humidity too high:** Dehumidify if supported and safe.
5. **Otherwise:** Leave cooling off.

The engine uses whole-degree cooling setpoints and rounds down when choosing between supported integer settings.

**Fan and purifier control are separate.** Fans provide circulation for heat and damp conditions. Purifiers respond to air quality. Poor air does not, by itself, call for a circulation fan; heat does not, by itself, call for purification.

**Quiet hours and open windows** may reduce additional cooling or affect which equipment can run. Compressor protection, portable-AC vent checks and coil-drying cycles may also produce fan-only operation.

**When the room is empty**, the engine can allow some temperature drift while still limiting excessive heat and managing humidity. Blinds continue shading and the purifier responds to air quality independently of occupancy.

**Ionizer safety:** The ionizer is permitted only when the room is known to be empty. If occupancy is detected, or no occupancy sensor is available, it stays off. Ordinary purification can continue.

## Outdoor air: pollen, smoke and gas

The engine distinguishes between outdoor pollutants:

- **Smoke, particulate matter and pollen:** Seal against polluted outdoor air and use suitable particulate filtration.
- **Gases such as ozone, CO, NO₂ and SO₂:** Seal against outdoor exposure without assuming that a standard particulate filter can remove gases.

Where supported forecast data is available, the engine can also ventilate before outdoor air deteriorates, rather than waiting until conditions require sealing.

## Portable air conditioners

A portable AC must exhaust condenser heat outdoors. If you enable **Portable AC**, the engine requires confirmation from a dedicated exhaust vent contact or the **Exhaust Vented** switch before cooling or drying.

A general door or window sensor is not a substitute for a confirmed exhaust connection. If a dedicated exhaust vent contact is configured, the vent gate applies even without the Portable AC option. Without vent confirmation, the engine can fall back to fan-only operation.

The manual vent switch expires automatically after a few hours, including across restarts, to avoid leaving an outdated confirmation active.

## What it learns

Environment Engine estimates how the room responds to outdoor heat, sunlight, occupancy and cooling. With enough reliable observations, it can anticipate temperature changes and begin cooling before the room becomes too warm.

It also tracks equipment effectiveness against observed performance in that room. This helps identify cooling that is struggling and purifier performance that has deteriorated. The **Effectiveness** sensor remains in a learning state until a useful baseline exists.

Unreliable observations, including sensor glitches, restart gaps, open windows and mode changes during a sample, are excluded from learning. Until the model has enough evidence, the engine relies on current conditions rather than speculative predictions.

## Troubleshooting

**Nothing happens.** Check **Auto Apply**, then **Blocked** and **Invalid Entities**.

**Cooling stops during a storm.** Check the lightning hold and configured reaction radius.

**A portable AC will not cool.** Confirm the exhaust hose is properly vented and check the dedicated contact or **Exhaust Vented** switch.

**An option change has not taken effect.** Fully restart Home Assistant.

**Cooling seems weaker than expected.** Check the target temperature, quiet hours, safety holds and the **Decision** sensor.

**Fan and purifier activate together unexpectedly.** Check whether the same `fan` entity was assigned to both slots. A purifier may also appear in Home Assistant's `fan` domain; assign each device to its intended slot.

**A device was unavailable.** Review the current decision and use **Apply Decision** to send it again when the device is available.

**Reporting a problem.** Download diagnostics from the integration's device page and include a description of the observed behavior.

## Contributing

Issues and pull requests are welcome. Run the tests and static checks with:

```bash
python -m pytest tests/ -q
python -m pyflakes custom_components
```

## License

See the [LICENSE](LICENSE) file.

[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[hacs-url]: https://github.com/hacs/integration
