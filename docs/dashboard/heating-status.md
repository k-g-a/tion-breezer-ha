# Heating status in a Thermostat card

This optional feature displays **Frost protection**, **Heating to setpoint**, or **Heating (reason unknown)** below the temperature dial while the heater is active. It fits in the native Thermostat card and uses the same translations as the device's diagnostic sensor.

1. Copy [tion-breezer-heating-status.js](tion-breezer-heating-status.js) to `/config/www/` in Home Assistant. If you just created the `www` directory, restart Home Assistant once.
2. In **Settings → Dashboards → Resources**, add `/local/tion-breezer-heating-status.js` as a **JavaScript module**, then reload the dashboard. For a YAML-managed resource list, add the same URL with `type: module`. [Home Assistant resource setup](https://contributors.home-assistant.io/frontend/custom-ui/resources/)
3. Edit your Thermostat card in an editable dashboard. Append the custom entry to its `features` list and use the **Heating status** sensor entity ID for the same breezer.

```yaml
type: thermostat
entity: climate.bedroom_breezer
features:
  - type: custom:tion-breezer-heating-status
    entity: sensor.bedroom_breezer_heating_status
  - type: climate-hvac-modes
  - type: climate-preset-modes
  - type: climate-fan-modes
```

The card feature appears under the dial. Home Assistant controls the action label next to the temperature on its built-in card. The feature is added per Thermostat card in your editable dashboard. [Thermostat card configuration](https://www.home-assistant.io/dashboards/thermostat/)
