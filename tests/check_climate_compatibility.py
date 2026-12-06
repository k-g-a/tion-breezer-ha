"""Run inside either supported Home Assistant test image."""
import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.components.climate import ClimateEntity, HVACMode, PRESET_NONE
from custom_components.tion_breezer_2026.climate import TionClimateEntity

entity = object.__new__(TionClimateEntity)
entity.coordinator = SimpleNamespace(data={}, supports_native_boost=False, last_update_success=True)
prefix = "native_" if hasattr(ClimateEntity, "native_temperature_unit") else ""
for target, current in ((None, None), (21, -4), (0, 0)):
    entity.coordinator.data = {"heater_temp": target, "out_temp": current}
    entity._get_current_state()
    assert getattr(entity, prefix + "temperature_unit") == "°C"
    assert getattr(entity, prefix + "target_temperature") == target
    assert getattr(entity, prefix + "current_temperature") == current


async def check_4s_power_intents():
    entity.coordinator = SimpleNamespace(
        data={"is_on": False}, supports_native_boost=True, last_update_success=True, set=AsyncMock()
    )
    entity.async_write_ha_state = Mock()
    entity._managed_preset_mode = PRESET_NONE
    entity._last_mode = HVACMode.FAN_ONLY
    entity._get_current_state()
    await entity.async_turn_off()
    entity.coordinator.set.assert_awaited_once_with(is_on=False)
    assert entity._last_mode == HVACMode.FAN_ONLY

    entity.coordinator.data = {"is_on": True, "heater": True}
    entity._get_current_state()
    entity.coordinator.set.reset_mock()
    await entity.async_turn_on()
    entity.coordinator.set.assert_awaited_once_with(is_on=True)

    entity.coordinator.set.reset_mock()
    await entity.async_set_hvac_mode(HVACMode.HEAT)
    entity.coordinator.set.assert_awaited_once_with(heater=True, is_on=True)


asyncio.run(check_4s_power_intents())
