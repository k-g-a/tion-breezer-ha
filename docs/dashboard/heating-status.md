# Heating status in the climate controller

The optional module displays **Frost protection**, **Heating to setpoint**, or **Heating (reason unknown)** while the heater is active. It uses the device's diagnostic sensor for both the entity dialog and the dashboard card.

## More info dialog from a room or device view

Use this configuration if you open the dial by tapping a climate entity. It places the heating reason below the dial and above the Mode, Preset, and Fan mode menus in the More info dialog.

1. Copy [tion-breezer-heating-status.js](tion-breezer-heating-status.js) to `/config/www/`.
2. Add the module and the climate customization to `configuration.yaml`. Use the climate and **Heating status** sensor IDs for the same 4S. Merge these entries into existing `frontend` and `homeassistant` sections.

   ```yaml
   frontend:
     extra_module_url:
       - /local/tion-breezer-heating-status.js?v=2

   homeassistant:
     customize:
       climate.breezer_living_room:
         custom_ui_more_info: tion-breezer-more-info-climate
         tion_heating_status_entity: sensor.breezer_living_room_heating_status
   ```

3. Restart Home Assistant and reload the browser or Companion app. The module loads for all users, and the customization applies to each climate entity listed.

## Thermostat card on an editable dashboard

If you loaded the module with `frontend.extra_module_url`, add the feature below to your Thermostat card. For dashboard-only use, place the same file in `/config/www/`, add `/local/tion-breezer-heating-status.js?v=2` as a **JavaScript module** under **Settings → Dashboards → Resources**, and reload the dashboard. If you just created `www`, restart Home Assistant once. [Home Assistant resource setup](https://contributors.home-assistant.io/frontend/custom-ui/resources/)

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

The feature appears below the dial of each Thermostat card where it is configured. [Thermostat card configuration](https://www.home-assistant.io/dashboards/thermostat/)
