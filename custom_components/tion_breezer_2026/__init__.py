"""The Tion breezer component."""
from __future__ import annotations

import asyncio
import datetime
import logging
import math
from collections.abc import Callable
from datetime import timedelta
from functools import cached_property

from bleak.backends.device import BLEDevice
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothCallbackMatcher
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import tion_btle
from .const import (
    CONF_AWAY_TEMP,
    CONF_BOOST_DURATION,
    CONF_KEEP_ALIVE,
    CONF_MAC,
    DEFAULT_BOOST_DURATION_MINUTES,
    DOMAIN,
    PLATFORMS,
    TION_SCHEMA,
)
from .tion_btle.tion import MaxTriesExceededError, Tion, TionCommandRejected

_LOGGER = logging.getLogger(__name__)

_NEW_DEFAULT_ENABLED_ENTITY_KEYS = frozenset({
    "timer_active",
    "magicair_connected",
    "magicair_auto",
    "work_time",
    "fan_time",
    "airflow_counter",
    "heater_power_rating",
    "max_fan_speed",
    "comm_source",
    "active_error_codes",
    "valve_transition_time_left",
})


@callback
def _enable_newly_default_entities(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    device_unique_id: str,
) -> None:
    """Enable entities that an earlier PR revision disabled by default.

    Only integration-disabled entries are changed. A user's explicit disabled
    choice is represented by RegistryEntryDisabler.USER and remains untouched.
    """
    entity_registry = er.async_get(hass)
    expected_unique_ids = {
        f"{device_unique_id}-{key}" for key in _NEW_DEFAULT_ENABLED_ENTITY_KEYS
    }
    for entry in er.async_entries_for_config_entry(entity_registry, config_entry.entry_id):
        if (
            entry.unique_id in expected_unique_ids
            and entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        ):
            entity_registry.async_update_entity(entry.entity_id, disabled_by=None)


async def async_setup_entry(hass, config_entry: ConfigEntry):
    _LOGGER.info("Setting up %s ", config_entry.unique_id)

    hass.data.setdefault(DOMAIN, {})

    instance = TionInstance(hass, config_entry)
    hass.data[DOMAIN][config_entry.unique_id] = instance
    config_entry.async_on_unload(
        bluetooth.async_register_callback(
            hass=hass,
            callback=instance.update_btle_device,
            match_dict=BluetoothCallbackMatcher(address=instance.config[CONF_MAC], connectable=True),
            mode=bluetooth.BluetoothScanningMode.ACTIVE,
        )
    )

    await hass.data[DOMAIN][config_entry.unique_id].async_config_entry_first_refresh()

    _enable_newly_default_entities(hass, config_entry, instance.unique_id)
    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Unload a config entry and release any in-flight BLE connection."""
    unloaded = await hass.config_entries.async_unload_platforms(config_entry, PLATFORMS)
    if not unloaded:
        return False

    instance: TionInstance | None = hass.data.get(DOMAIN, {}).pop(config_entry.unique_id, None)
    if instance is not None:
        await instance.async_shutdown()
    return True


class TionInstance(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry):

        self._config_entry: ConfigEntry = config_entry

        assert self.config[CONF_MAC] is not None
        # https://developers.home-assistant.io/docs/network_discovery/#fetching-the-bleak-bledevice-from-the-address
        btle_device = bluetooth.async_ble_device_from_address(hass, self.config[CONF_MAC], connectable=True)
        if btle_device is None:
            raise ConfigEntryNotReady

        self.__keep_alive: int = 60
        try:
            self.__keep_alive = self.config[CONF_KEEP_ALIVE]
        except KeyError:
            pass

        self._failure_count = 0
        self._failure_backoff = (5, 15, 30, 60)
        self._operation_lock = asyncio.Lock()
        self._cancel_boost_expiry_refresh: Callable[[], None] | None = None
        self._cancel_valve_timer_refresh: Callable[[], None] | None = None

        self.__tion: Tion = self.getTion(self.model, btle_device)
        mac_address = self.config[CONF_MAC]
        self.__tion.set_ble_device_callback(
            lambda: bluetooth.async_ble_device_from_address(hass, mac_address, connectable=True)
        )
        _LOGGER.debug("Using bundled Tion BLE implementation from %s", tion_btle.__file__)
        self.__keep_alive = datetime.timedelta(seconds=self.__keep_alive)
        self.rssi: int = 0

        if self._config_entry.unique_id is None:
            _LOGGER.critical(f"Unique id is None for {self._config_entry.title}! "
                             f"Will fix it by using {self.unique_id}")
            hass.config_entries.async_update_entry(
                entry=self._config_entry,
                unique_id=self.unique_id,
            )
            _LOGGER.critical("Done! Please restart Home Assistant.")

        super().__init__(
            name=self.config['name'] if 'name' in self.config else TION_SCHEMA['name']['default'],
            hass=hass,
            logger=_LOGGER,
            update_interval=self.__keep_alive,
            update_method=self.async_update_state,
        )

    @property
    def config(self) -> dict:
        try:
            data = dict(self._config_entry.data or {})
        except AttributeError:
            data = {}

        try:
            options = self._config_entry.options or {}
            data.update(options)
        except AttributeError:
            pass
        return data

    @staticmethod
    def _decode_state(state: str | bool | int) -> bool:
        return state is True or state == 1 or state == "1" or state == "on"

    def _normalize_response(self, response: dict) -> dict:
        """Convert library values into Home Assistant-native coordinator data."""
        response = dict(response)
        response["is_on"] = self._decode_state(response["state"])
        response["heater"] = self._decode_state(response["heater"])
        response["is_heating"] = self._decode_state(response["heating"])
        response["filter_remain"] = math.ceil(response["filter_remain"])
        response["fan_speed"] = int(response["fan_speed"])
        response["rssi"] = self.rssi
        return response

    async def async_update_state(self):
        self.logger.info("Tion instance update started")
        response: dict[str, str | bool | int] = {}

        try:
            async with self._operation_lock:
                response = await self.__tion.get()
            self._record_success()

        except MaxTriesExceededError as e:
            delay = self._record_failure()
            _LOGGER.warning("BLE retry limit exceeded; delaying the next poll by %s seconds", delay)
            await self.__tion.reset_connection()
            raise UpdateFailed("Could not connect to the Tion breezer") from e
        except Exception as e:
            delay = self._record_failure()
            _LOGGER.warning("Tion update failed: %s; delaying the next poll by %s seconds", e, delay)
            await self.__tion.reset_connection()
            raise UpdateFailed(f"Tion update failed: {e}") from e

        response = self._normalize_response(response)
        self._schedule_boost_expiry_refresh(response)
        self._schedule_valve_timer_refresh(response)

        self.logger.debug(f"Result is {response}")
        return response

    @property
    def away_temp(self) -> int:
        """Temperature for away mode"""
        return self.config[CONF_AWAY_TEMP] if CONF_AWAY_TEMP in self.config else TION_SCHEMA[CONF_AWAY_TEMP]['default']

    @property
    def supports_native_boost(self) -> bool:
        """Return whether this model exposes the firmware Turbo protocol."""
        return self.model == "S4"

    @property
    def boost_duration_seconds(self) -> int:
        """Return the configured native Boost duration in seconds."""
        minutes = self.config.get(CONF_BOOST_DURATION, DEFAULT_BOOST_DURATION_MINUTES)
        return int(minutes) * 60

    async def set(self, **kwargs):
        if "fan_speed" in kwargs:
            kwargs["fan_speed"] = int(kwargs["fan_speed"])

        if "is_on" in kwargs:
            kwargs["state"] = "on" if kwargs["is_on"] else "off"
            del kwargs["is_on"]
        if "heater" in kwargs:
            kwargs["heater"] = "on" if kwargs["heater"] else "off"

        args = ', '.join('%s=%r' % x for x in kwargs.items())
        _LOGGER.info("Need to set: " + args)
        try:
            async with self._operation_lock:
                if (
                    self.supports_native_boost
                    and bool(self.data.get("boost_active"))
                    and ("fan_speed" in kwargs or kwargs.get("state") == "off")
                ):
                    await self.__tion.set_boost(0)
                await self.__tion.set(kwargs)
                response = await self.__tion.get(skip_update=True)
            self._record_success()
            normalized = self._normalize_response(response)
            self._schedule_boost_expiry_refresh(normalized)
            self._schedule_valve_timer_refresh(normalized)
            self.async_set_updated_data(normalized)
        except TionCommandRejected as e:
            # The response is valid and must replace optimistic UI state even
            # though the requested change was not applied.
            response = await self.__tion.get(skip_update=True)
            self._record_success()
            normalized = self._normalize_response(response)
            self._schedule_boost_expiry_refresh(normalized)
            self._schedule_valve_timer_refresh(normalized)
            self.async_set_updated_data(normalized)
            _LOGGER.warning("Tion rejected state command: %s", e)
            raise UpdateFailed(f"Tion rejected state command: {e}") from e
        except Exception as e:
            delay = self._record_failure()
            _LOGGER.warning("Tion set failed: %s; delaying the next poll by %s seconds", e, delay)
            await self.__tion.reset_connection()
            raise UpdateFailed(f"Tion set failed: {e}") from e

    async def async_set_boost(self, enabled: bool) -> None:
        """Start or cancel the native 4S Turbo timer and publish its state."""
        if not self.supports_native_boost:
            raise UpdateFailed(f"Native Boost is not supported by Tion {self.model}")

        duration = self.boost_duration_seconds if enabled else 0
        _LOGGER.info("Need to set native Boost: enabled=%s duration=%s seconds", enabled, duration)
        try:
            async with self._operation_lock:
                if bool(self.data.get("boost_active")) == enabled:
                    return
                await self.__tion.set_boost(duration)
                response = await self.__tion.get(skip_update=True)
            self._record_success()
            normalized = self._normalize_response(response)
            self._schedule_boost_expiry_refresh(normalized)
            self._schedule_valve_timer_refresh(normalized)
            self.async_set_updated_data(normalized)
        except TionCommandRejected as e:
            response = await self.__tion.get(skip_update=True)
            self._record_success()
            normalized = self._normalize_response(response)
            self._schedule_boost_expiry_refresh(normalized)
            self._schedule_valve_timer_refresh(normalized)
            self.async_set_updated_data(normalized)
            _LOGGER.warning("Tion rejected Boost command: %s", e)
            raise UpdateFailed(f"Tion rejected Boost command: {e}") from e
        except Exception as e:
            delay = self._record_failure()
            _LOGGER.warning("Tion Boost command failed: %s; delaying the next poll by %s seconds", e, delay)
            await self.__tion.reset_connection()
            raise UpdateFailed(f"Tion Boost command failed: {e}") from e

    def _schedule_boost_expiry_refresh(self, response: dict) -> None:
        """Refresh immediately after the device-reported Turbo deadline."""
        if self._cancel_boost_expiry_refresh is not None:
            self._cancel_boost_expiry_refresh()
            self._cancel_boost_expiry_refresh = None

        if not self.supports_native_boost:
            return

        seconds_left = int(response.get("boost_time_left") or 0)
        if seconds_left <= 0:
            return

        self._cancel_boost_expiry_refresh = async_call_later(
            self.hass,
            seconds_left + 1,
            self._async_refresh_after_boost,
        )

    async def _async_refresh_after_boost(self, _now: datetime.datetime) -> None:
        """Confirm that firmware ended Boost and restored the prior state."""
        self._cancel_boost_expiry_refresh = None
        await self.async_request_refresh()

    def _schedule_valve_timer_refresh(self, response: dict) -> None:
        """Publish a local countdown and confirm state when valve movement ends."""
        if self._cancel_valve_timer_refresh is not None:
            self._cancel_valve_timer_refresh()
            self._cancel_valve_timer_refresh = None

        if int(response.get("valve_transition_time_left") or 0) <= 0:
            return

        self._cancel_valve_timer_refresh = async_call_later(
            self.hass,
            1,
            self._async_refresh_valve_timer,
        )

    async def _async_refresh_valve_timer(self, _now: datetime.datetime) -> None:
        """Advance the UI-only valve countdown without polling Bluetooth each second."""
        self._cancel_valve_timer_refresh = None
        if not self.last_update_success or not self.data:
            return

        remaining = self.__tion.valve_transition_time_left
        updated = dict(self.data)
        updated["valve_transition_time_left"] = remaining
        self.async_set_updated_data(updated)
        if remaining > 0:
            self._schedule_valve_timer_refresh(updated)
        else:
            await self.async_request_refresh()

    def _record_success(self) -> None:
        self._failure_count = 0
        self.update_interval = self.__keep_alive

    def _record_failure(self) -> int:
        if self._cancel_valve_timer_refresh is not None:
            self._cancel_valve_timer_refresh()
            self._cancel_valve_timer_refresh = None
        delay = self._failure_backoff[min(self._failure_count, len(self._failure_backoff) - 1)]
        self._failure_count += 1
        self.update_interval = datetime.timedelta(seconds=delay)
        return delay

    @staticmethod
    def getTion(model: str, mac: str | BLEDevice) -> tion_btle.TionS3 | tion_btle.TionLite | tion_btle.TionS4:
        if model == 'S3':
            from .tion_btle.s3 import TionS3 as Breezer
        elif model == 'S4':
            from .tion_btle.s4 import TionS4 as Breezer
        elif model == 'Lite':
            from .tion_btle.lite import TionLite as Breezer
        else:
            raise NotImplementedError("Model '%s' is not supported!" % model)
        return Breezer(mac)

    async def async_shutdown(self) -> None:
        """Release BLE resources owned by this config entry."""
        if self._cancel_boost_expiry_refresh is not None:
            self._cancel_boost_expiry_refresh()
            self._cancel_boost_expiry_refresh = None
        if self._cancel_valve_timer_refresh is not None:
            self._cancel_valve_timer_refresh()
            self._cancel_valve_timer_refresh = None
        async with self._operation_lock:
            await self.__tion.reset_connection()

    @property
    def device_info(self):
        info = {"identifiers": {(DOMAIN, self.unique_id)}, "name": self.name, "manufacturer": "Tion",
                "model": self.data.get("model")}
        if self.data.get("fw_version") is not None:
            info['sw_version'] = self.data.get("fw_version")
        return info

    @cached_property
    def unique_id(self):
        return self.config[CONF_MAC]

    @cached_property
    def supported_air_sources(self) -> list[str]:
        if self.model == "S3":
            return ["outside", "mixed", "recirculation"]
        else:
            return ["outside", "recirculation"]

    @cached_property
    def model(self) -> str:
        try:
            model = self.config['model']
        except KeyError:
            _LOGGER.warning(f"Model was not found in config. "
                            f"Please update integration settings! Config is {self.config}")
            _LOGGER.warning("Assume that model is S3")
            model = 'S3'
        return model

    @callback
    def update_btle_device(
            self,
            service_info: bluetooth.BluetoothServiceInfoBleak,
            _change: bluetooth.BluetoothChange
    ) -> None:
        if service_info.device is not None:
            self.rssi = service_info.rssi
            self.__tion.update_btle_device(service_info.device)
