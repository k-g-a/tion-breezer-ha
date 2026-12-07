# Heating status in the climate controller

[Русский](heating-status.ru.md)

The optional module displays **Frost protection**, **Heating to setpoint**, or **Heating (reason unknown)** while the heater is active. It uses the device's diagnostic sensor for both the entity dialog and the dashboard card.

## Copy the module

Download the raw [tion-breezer-heating-status.js](tion-breezer-heating-status.js) file into the `www` directory next to your Home Assistant `configuration.yaml`. Create `www` if needed. The file browser, shell, or container you use determines the path you see.

| How you access Home Assistant files | Copy the file into |
| --- | --- |
| Home Assistant OS, FileBrowser Quantum or another app exposing the Home Assistant configuration as `/homeassistant` | `/homeassistant/www/` |
| Home Assistant OS, File editor, Studio Code Server, or a terminal exposing the Home Assistant configuration as `/config` | `/config/www/` |
| Home Assistant OS, Samba share | The `www` folder inside the `config` share, for example `\\homeassistant\config\www` on Windows |
| Home Assistant Container, from the host | The `www` folder inside the host directory mounted at `/config` in the container |
| Another setup or a custom mount | The `www` folder alongside the `configuration.yaml` your installation uses |

Check for `configuration.yaml` in the parent of `www` to confirm the location. Home Assistant serves the file at `/local/tion-breezer-heating-status.js` for every layout above. If you created `www`, restart Home Assistant so it can serve that directory. [Find the configuration directory](https://www.home-assistant.io/docs/configuration/#to-find-the-configuration-directory) · [App mount paths](https://contributors.home-assistant.io/apps/reference/configuration/) · [Serving frontend files](https://contributors.home-assistant.io/frontend/custom-ui/resources/#serve-the-file)

If the module is already installed, replace the JavaScript file in `www` and change its URL from `?v=2` to `?v=3` wherever you registered it. Restart Home Assistant after changing `frontend.extra_module_url`, then reload the browser or Companion app. Keep the existing climate and sensor IDs.

## More info dialog from a room or device view

Use this configuration if you open the dial by tapping a climate entity. The heating reason appears inside the More info dial, directly below the target temperature. The current temperature stays at the top of the dialog. If the dial has no empty secondary line, the heating reason appears below the dial.

1. Add the module and the climate customization to `configuration.yaml`. Use the climate and **Heating status** sensor IDs for the same 4S. Merge these entries into existing `frontend` and `homeassistant` sections.

   ```yaml
   frontend:
     extra_module_url:
       - /local/tion-breezer-heating-status.js?v=3

   homeassistant:
     customize:
       climate.breezer_living_room:
         custom_ui_more_info: tion-breezer-more-info-climate
         tion_heating_status_entity: sensor.breezer_living_room_heating_status
   ```

2. Restart Home Assistant and reload the browser or Companion app. The module loads for all users, and the customization applies to each climate entity listed.

## Thermostat card on an editable dashboard

If you loaded the module with `frontend.extra_module_url`, add the feature below to your Thermostat card. For dashboard-only use, add `/local/tion-breezer-heating-status.js?v=3` as a **JavaScript module** under **Settings → Dashboards → Resources**. If you already manage Lovelace resources in YAML, add that URL to your existing list with `type: module`. Reload the dashboard after registering the module. [Home Assistant resource setup](https://contributors.home-assistant.io/frontend/custom-ui/resources/)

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
