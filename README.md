# Tion Breezer 2026 for Home Assistant

[Русский](README.ru.md)

**Unofficial integration.** Tion is a registered trademark. This community project is independent of the trademark owner, who does not develop or endorse it.

Control Tion 3S, 4S and Lite breezers over Bluetooth. The protocol library is included. This independently maintained integration targets **Home Assistant Core 2025.6.0 and later**. The maintainer runs four stable 4S units on Core 2026.11.2 with the previous domain. All four required manual pairing with `bluetoothctl`. See the [Bluetooth guide](docs/bluetooth.md) and [hardware coverage](docs/project-scope.md).

## Installation

1. On Home Assistant Core 2026.11 and later, open **Settings → Marketplace**. On Core 2025.6–2026.10, open [HACS](https://www.hacs.xyz/) (install HACS first if needed).
2. Search for **Tion Breezer 2026**, open the integration from the catalog and download it.
3. Restart Home Assistant Core when prompted.

No custom repository is needed. If the integration does not appear yet, wait for the catalog to refresh. Alternatively, use the [repository link in Home Assistant](https://my.home-assistant.io/redirect/hacs_repository/?owner=k-g-a&repository=tion-breezer-ha&category=integration) and add it as a custom integration if necessary. Custom repository installation may require a GitHub connection.

**Migrating from `ha_tion_btle`?** Leave the old integration installed and do not add new devices yet. Follow the [migration guide](docs/development-and-migration.md) to move your existing breezers without re-adding them.

For a new device, open **Settings → Devices & services → Add integration → Tion Breezer 2026**. If you paired on the host, clear **Need pair**.

For manual installation, copy `custom_components/tion_breezer_2026` from the [latest release](https://github.com/k-g-a/tion-breezer-ha/releases/latest) into `/config/custom_components/` and restart Core.


## Bluetooth behavior

The BLE reliability changes include:

- Home Assistant-compatible connections through `bleak-retry-connector`;
- fresh `BLEDevice` data from Home Assistant for reconnects and Bluetooth proxies;
- cleanup after failed or unexpected connections;
- protected connection bookkeeping;
- immediate processing of BLE notifications with a five-second inactivity timeout;
- serialized polling and commands per breezer;
- removal of nested connect/disconnect calls in climate commands;
- reconnect backoff capped at one minute;
- notification subscription cleanup and bounded duplicate-fragment handling with strict frame validation;
- recovery after breezer power cycles without requiring an HA restart.

The integration keeps one persistent BLE connection per configured breezer. This avoids the Home Assistant/BlueZ backend-selection failures observed after repeated 4S reconnects, at the cost of consuming one adapter connection slot per breezer.

## Tion 4S controls and diagnostics

In addition to power, fan, climate, and air-source controls, Tion 4S devices expose:

- persisted sound- and light-indication switches;
- filter-resource and device-error reset buttons;
- device-problem, filter-replacement, heater-activity, timer, and MagicAir binary states;
- controller and power-board temperatures;
- heating status, heater output, and installed-heater rating;
- operating time, fan time, airflow counter, and calculated total airflow;
- maximum fan speed, communication source, and active EC/WS codes.

The read-only **Heating status** sensor is available in the device diagnostics. It shows **Heating enabled · idle** when the breezer is running with regular heating enabled and heater output is zero. It shows **Heating to setpoint** when regular heating is enabled and producing heat. **Frost protection** means the running breezer is heating subzero outdoor air with regular heating disabled. Tion documents a frost-protection target of 0 °C, independent of the saved heating setpoint. The sensor infers the reason from the readings and displays **Heating (reason unknown)** when the readings are inconclusive. [Tion FAQ](https://tion.ru/help/faqs/)

To show the heating reason in the More info dial or below a Thermostat card's dial, load the optional [frontend module](docs/dashboard/heating-status.md).

Device EC/WS errors remain visible. Commands are sent to the device even during an active fault; the firmware decides whether to accept them. A rejected state change is reported as an error rather than silent success. Reset Errors cannot clear a fault whose physical condition remains active. Power and air-source transitions share a 15-second valve-settling window.

Tion 4S Boost uses the breezer's native Turbo timer rather than a simulated maximum-speed preset. The device reports whether Turbo is active and how many seconds remain, restores its previous operating state when the timer expires, and continues the countdown without a Bluetooth connection. The duration defaults to five minutes and can be changed in the integration options. Fan and climate entities show the same device-reported Boost state; Away and Sleep remain Home Assistant-managed convenience presets.

## Air source on dashboards

On the 4S, tap the **Recirculation** switch icon in the generated room view. On selects recirculation. Off selects outdoor air. The switch changes the air source independently of the power control. The existing **Air mode** select remains available on the device page and in automations.

The 3S keeps **Air mode** as a select because it also supports mixed air. To show the choices directly below a tile, or place the control next to the thermostat in an editable Climate section, add a Tile card for the Air mode entity with the **Select options** feature. For example, on Home Assistant 2026.11:

```yaml
type: tile
entity: select.bedroom_breezer_air_mode
features:
  - type: select-options
    style: buttons
```

Use your own entity ID. Older frontends can show the options as a dropdown by omitting `style`. On a 4S you can also add a tile for the Recirculation switch. Home Assistant chooses the entities in its generated Climate section. [Tile features](https://www.home-assistant.io/dashboards/features/#select-options)

## Debug logging

```yaml
logger:
  default: warning
  logs:
    custom_components.tion_breezer_2026: debug
    custom_components.tion_breezer_2026.tion_btle.tion: debug
    custom_components.tion_breezer_2026.tion_btle.s3: debug
    custom_components.tion_breezer_2026.tion_btle.s4: debug
    custom_components.tion_breezer_2026.tion_btle.lite: debug
```

## Development

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
pytest
ruff check .
```

## Prior work and provenance

This project is derived from:

- [`TionAPI/HA-tion`](https://github.com/TionAPI/HA-tion), primarily authored and maintained by [Igor Tkachenko (`@IATkachenko`)](https://github.com/IATkachenko), at commit `7f41b890b2241f8541a23e13bb71093632d6109f`;
- [`TionAPI/tion_python`](https://github.com/TionAPI/tion_python), also primarily authored by Igor Tkachenko;
- the BLE reliability analysis and embedded-library prototype contributed by [`@tms320`](https://github.com/tms320) in [`TionAPI/HA-tion#154`](https://github.com/TionAPI/HA-tion/issues/154);
- the connection-layer fixes merged in [`k-g-a/tion_python#1`](https://github.com/k-g-a/tion_python/pull/1), vendored from commit `cf940bc21de629bf652762065b8466c39cdb0280`.

See [NOTICE.md](NOTICE.md) for licensing boundaries and detailed attribution.

## Licence

The Home Assistant integration code remains under Apache License 2.0. The vendored `tion_btle` library remains under GNU LGPL 3.0 or later. The applicable licence is included with each part of the codebase.
