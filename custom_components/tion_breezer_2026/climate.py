"""Adds support for generic thermostat units."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.const import UnitOfTemperature
import voluptuous as vol

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode, HVACAction

from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import TionInstance
from .const import *

_LOGGER = logging.getLogger(__name__)
_BASE_PRESET_MODES = (PRESET_NONE, PRESET_BOOST, PRESET_SLEEP)

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Required(CONF_MAC): cv.string,
        vol.Optional(CONF_TARGET_TEMP): vol.Coerce(float),
        vol.Optional(CONF_KEEP_ALIVE, default=30): vol.All(cv.time_period, cv.positive_timedelta),
        vol.Optional(CONF_INITIAL_HVAC_MODE): vol.In(
            [HVACMode.FAN_ONLY, HVACMode.HEAT, HVACMode.OFF]
        ),
        vol.Optional(CONF_AWAY_TEMP): vol.Coerce(float),
    }
)

async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities: AddEntitiesCallback):
    """Setup entry"""
    tion_instance: TionInstance = hass.data[DOMAIN][config_entry.unique_id]
    async_add_entities([TionClimateEntity(hass, tion_instance)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        "set_air_source",
        {
            vol.Required("source"): vol.In(tion_instance.supported_air_sources),
        },
        "set_air_source",
    )

    return True


class TionClimateEntity(ClimateEntity, CoordinatorEntity):
    """Representation of a Tion device."""

    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.FAN_ONLY, HVACMode.OFF]
    _attr_min_temp = 0
    _attr_max_temp = 30
    _attr_fan_modes = [1, 2, 3, 4, 5, 6]
    _attr_precision = PRECISION_WHOLE
    _attr_target_temperature_step = 1
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_preset_modes = list(_BASE_PRESET_MODES)
    _attr_preset_mode = PRESET_NONE
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.FAN_MODE | ClimateEntityFeature.PRESET_MODE
    _attr_icon = 'mdi:air-purifier'
    _attr_fan_mode: int
    coordinator: TionInstance

    # Core versions before 2026.11 read temperatures through these properties.
    if not hasattr(ClimateEntity, "native_temperature_unit"):
        @property
        def temperature_unit(self):
            return self._attr_native_temperature_unit

        @property
        def current_temperature(self):
            return self._attr_native_current_temperature

        @property
        def target_temperature(self):
            return self._attr_native_target_temperature

    def __init__(self, hass: HomeAssistant, instance: TionInstance):
        CoordinatorEntity.__init__(
            self=self,
            coordinator=instance,
        )
        self.hass: HomeAssistant = hass
        self._away_temp = self.coordinator.away_temp

        # saved states
        self._last_mode: HVACMode | None = None
        self._saved_target_temp = None
        self._saved_fan_mode = None

        # current state
        self._target_temp = None
        self._is_boost: bool = False
        self._managed_preset_mode = PRESET_NONE
        self._fan_speed = 1

        # Home Assistant exposes several ``_attr_*`` values through class-level
        # descriptors. Reading this value back through ``type(self)`` can
        # therefore return a property object instead of our configured list.
        self._attr_preset_modes = list(_BASE_PRESET_MODES)
        if self._away_temp:
            self._attr_preset_modes.append(PRESET_AWAY)

        self._attr_device_info = self.coordinator.device_info
        self._attr_name = self.coordinator.name
        self._attr_unique_id = self.coordinator.unique_id

        self._get_current_state()
        ClimateEntity.__init__(self)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode):
        """Set hvac mode."""
        _LOGGER.info("Need to set mode to %s, current mode is %s", hvac_mode, self.hvac_mode)
        # 4S can report the old mode while a valve transition is in progress.
        if self.hvac_mode == hvac_mode and not self.coordinator.supports_native_boost:
            self._handle_coordinator_update()
            return
        if hvac_mode == HVACMode.OFF:
            # Keep last mode while turning off. May be used while calling climate turn_on service
            if self.hvac_mode != HVACMode.OFF:
                self._last_mode = self.hvac_mode
            await self._async_set_state(is_on=False)

        elif hvac_mode == HVACMode.HEAT:
            was_fan_only = self.hvac_mode == HVACMode.FAN_ONLY
            saved_target_temp = self._attr_native_target_temperature
            changes = {"heater": True, "is_on": True}
            if was_fan_only and saved_target_temp is not None:
                changes["heater_temp"] = saved_target_temp
            await self._async_set_state(**changes)
        elif hvac_mode == HVACMode.FAN_ONLY:
            await self._async_set_state(heater=False, is_on=True)

        else:
            _LOGGER.error("Unrecognized hvac mode: %s", hvac_mode)
            return
        # Ensure we update the current operation after changing the mode
        self._handle_coordinator_update()

    async def async_set_preset_mode(self, preset_mode: str):
        """Set native Boost or an integration-managed Away/Sleep preset."""
        if preset_mode not in self.preset_modes:
            raise ValueError(f"Unsupported preset mode: {preset_mode}")

        if self.coordinator.supports_native_boost:
            if preset_mode == PRESET_BOOST:
                await self.coordinator.async_set_boost(True)
            else:
                if self.coordinator.data.get("boost_active"):
                    await self.coordinator.async_set_boost(False)
                await self._async_set_managed_preset_mode(preset_mode)
            self._handle_coordinator_update()
            return

        await self._async_set_software_preset_mode(preset_mode)

    async def _async_set_managed_preset_mode(self, preset_mode: str) -> None:
        """Apply the HA-managed Away and Sleep setting groups."""
        changes = {}
        current_preset = self._managed_preset_mode
        _LOGGER.debug("Going to change managed preset mode from %s to %s", current_preset, preset_mode)

        if current_preset == PRESET_AWAY and preset_mode != PRESET_AWAY:
            if self._saved_target_temp is not None:
                _LOGGER.info("Returning from AWAY mode: will set saved temperature %s", self._saved_target_temp)
                changes["heater_temp"] = self._saved_target_temp
                self._saved_target_temp = None

        if current_preset == PRESET_SLEEP and preset_mode != PRESET_SLEEP:
            if self._saved_fan_mode is not None:
                _LOGGER.info("Returning from SLEEP mode: will set saved fan speed %s", self._saved_fan_mode)
                changes["fan_speed"] = self._saved_fan_mode
                self._saved_fan_mode = None

        if preset_mode == PRESET_AWAY and current_preset != PRESET_AWAY:
            _LOGGER.info("Going to AWAY mode. Will save target temperature %s", self._attr_native_target_temperature)
            self._saved_target_temp = self._attr_native_target_temperature
            changes["heater_temp"] = self._away_temp

        if preset_mode == PRESET_SLEEP and current_preset != PRESET_SLEEP:
            _LOGGER.info("Going to night mode: will save fan_speed: %s", self.fan_mode)
            self._saved_fan_mode = int(self.fan_mode)
            changes["fan_speed"] = min(int(self.fan_mode), self.sleep_max_fan_mode)

        if changes:
            await self._async_set_state(**changes)

        self._managed_preset_mode = preset_mode
        self._attr_preset_mode = preset_mode

    async def _async_set_software_preset_mode(self, preset_mode: str) -> None:
        """Retain the original integration-managed presets for S3 and Lite."""
        changes = {}
        _LOGGER.debug("Going to change preset mode from %s to %s", self.preset_mode, preset_mode)
        if preset_mode == PRESET_AWAY and self.preset_mode != PRESET_AWAY:
            self._saved_target_temp = self._attr_native_target_temperature
            changes["heater_temp"] = self._away_temp

        if preset_mode != PRESET_AWAY and self.preset_mode == PRESET_AWAY and self._saved_target_temp is not None:
            changes["heater_temp"] = self._saved_target_temp
            self._saved_target_temp = None

        if preset_mode == PRESET_SLEEP and self.preset_mode != PRESET_SLEEP:
            if self._saved_fan_mode is None:
                self._saved_fan_mode = int(self.fan_mode)
            changes["fan_speed"] = min(int(self.fan_mode), self.sleep_max_fan_mode)

        if preset_mode == PRESET_BOOST and not self._is_boost:
            self._is_boost = True
            if self._saved_fan_mode is None:
                self._saved_fan_mode = int(self.fan_mode)
            changes["fan_speed"] = self.boost_fan_mode

        if self.preset_mode in [PRESET_BOOST, PRESET_SLEEP] and preset_mode not in [PRESET_BOOST, PRESET_SLEEP]:
            # returning from boost or sleep mode
            _LOGGER.info("Returning from %s mode. Going to set fan speed %d", self.preset_mode, self._saved_fan_mode)
            if self.preset_mode == PRESET_BOOST:
                self._is_boost = False

            if self._saved_fan_mode is not None:
                changes["fan_speed"] = self._saved_fan_mode
                self._saved_fan_mode = None

        if changes:
            await self._async_set_state(**changes)

        self._is_boost = preset_mode == PRESET_BOOST
        self._attr_preset_mode = preset_mode
        self._handle_coordinator_update()

    @property
    def boost_fan_mode(self) -> int:
        """Fan speed for boost mode

        :return: maximum of supported fan_modes
        """
        return max([int(x) for x in self.fan_modes])

    @property
    def sleep_max_fan_mode(self) -> int:
        """Maximum fan speed for sleep mode"""
        return 2

    async def async_set_fan_mode(self, fan_mode):
        managed_sleep_active = (
            self.coordinator.supports_native_boost
            and self._managed_preset_mode == PRESET_SLEEP
        )
        if self.preset_mode == PRESET_SLEEP or managed_sleep_active:
            if int(fan_mode) > self.sleep_max_fan_mode:
                _LOGGER.info("Fan speed %s was required, but I'm in SLEEP mode, so it should not be greater than %d",
                             fan_mode, self.sleep_max_fan_mode)
                fan_mode = self.sleep_max_fan_mode

        if (
            not self.coordinator.supports_native_boost
            and self.preset_mode == PRESET_BOOST
            and self._is_boost
            and fan_mode != self.boost_fan_mode
        ):
            _LOGGER.debug("I'm in boost mode. Will ignore requested fan speed %s" % fan_mode)
            fan_mode = self.boost_fan_mode
        if fan_mode != self.fan_mode or not self.coordinator.data.get("is_on"):
            self._fan_speed = fan_mode
            await self._async_set_state(fan_speed=fan_mode, is_on=True)

    async def async_set_temperature(self, **kwargs):
        """Set new target temperature."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        self._target_temp = temperature
        await self._async_set_state(heater_temp=temperature)

    async def async_turn_on(self):
        """
        Turn breezer on. Tries to restore last state. Use HEAT as backup
        """
        _LOGGER.debug(f"Turning on from {self.hvac_mode} to {self._last_mode}")
        if self.hvac_mode != HVACMode.OFF:
            if self.coordinator.supports_native_boost:
                await self._async_set_state(is_on=True)
        elif self._last_mode is None:
            await self.async_set_hvac_mode(HVACMode.HEAT)
        else:
            await self.async_set_hvac_mode(self._last_mode)

    async def async_turn_off(self):
        _LOGGER.debug(f"Turning off from {self.hvac_mode}")
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def _async_set_state(self, **kwargs):
        await self.coordinator.set(**kwargs)
        self._handle_coordinator_update()

    def _handle_coordinator_update(self) -> None:
        self._get_current_state()
        if (
            not self.coordinator.supports_native_boost
            and int(self.fan_mode) != self.boost_fan_mode
            and (self._is_boost or self.preset_mode == PRESET_BOOST)
        ):
            _LOGGER.warning(f"I'm in boost mode, but current speed {self.fan_mode} is not equal boost speed "
                            f"{self.boost_fan_mode}. Dropping boost mode")
            self._is_boost = False
            self._attr_preset_mode = PRESET_NONE

        self.async_write_ha_state()

    def _get_current_state(self):
        self._attr_native_target_temperature = self.coordinator.data.get("heater_temp")
        self._attr_native_current_temperature = self.coordinator.data.get("out_temp")
        self._attr_fan_mode = self.coordinator.data.get("fan_speed")
        if self.coordinator.supports_native_boost:
            self._attr_preset_mode = (
                PRESET_BOOST
                if self.coordinator.data.get("boost_active")
                else self._managed_preset_mode
            )
        self._attr_assumed_state = False if self.coordinator.last_update_success else True
        self._attr_extra_state_attributes = {
            'air_mode': self.coordinator.data.get("air_mode"),
            'in_temp': self.coordinator.data.get("in_temp"),
            'active_error_codes': self.coordinator.data.get("active_error_codes", []),
            'raw_error_code': self.coordinator.data.get("request_error_code", 0),
        }
        self._attr_hvac_mode = HVACMode.OFF if not self.coordinator.data.get("is_on") else \
            HVACMode.HEAT if self.coordinator.data.get("heater") else HVACMode.FAN_ONLY
        self._attr_hvac_action = HVACAction.OFF if not self.coordinator.data.get("is_on") else \
            HVACAction.HEATING if self.coordinator.data.get("is_heating") else HVACAction.FAN

    async def set_air_source(self, source: str):
        _LOGGER.debug(f"set_air_source: {source}")
        await self.coordinator.set(mode=source)

    @property
    def fan_mode(self) -> str | None:
        return str(self._attr_fan_mode)

    @property
    def fan_modes(self) -> list[str] | None:
        return [str(i) for i in self._attr_fan_modes]

    @classmethod
    def attr_fan_modes(cls) -> list[int] | None:
        return cls._attr_fan_modes
