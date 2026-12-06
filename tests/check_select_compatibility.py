"""Run inside either supported Home Assistant test image."""
import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.components.select import SelectEntity
from homeassistant.const import CONF_MAC
from homeassistant.helpers.entity import EntityCategory

from custom_components.tion_breezer_2026 import TionInstance
from custom_components.tion_breezer_2026.const import DOMAIN
from custom_components.tion_breezer_2026.select import async_setup_entry as async_setup_select
from custom_components.tion_breezer_2026.switch import TionRecirculationSwitch, async_setup_entry as async_setup_switch


async def check_air_mode():
    for model, category, options in (
        ("S3", None, ["outside", "mixed", "recirculation"]),
        ("S4", EntityCategory.CONFIG, ["outside", "recirculation"]),
        ("Lite", EntityCategory.CONFIG, ["outside", "recirculation"]),
    ):
        coordinator = object.__new__(TionInstance)
        coordinator._config_entry = SimpleNamespace(data={"model": model, CONF_MAC: "test-mac"})
        coordinator.name = f"Tion {model}"
        coordinator.data = {"model": model, "mode": "outside"}
        coordinator.last_update_success = True

        async def set_mode(*, mode):
            coordinator.data["mode"] = mode

        coordinator.set = AsyncMock(side_effect=set_mode)
        hass = SimpleNamespace(data={DOMAIN: {coordinator.unique_id: coordinator}})
        entry = SimpleNamespace(unique_id=coordinator.unique_id)
        entities = []
        await async_setup_select(hass, entry, entities.extend)

        entity, = entities
        assert isinstance(entity, SelectEntity)
        assert entity.entity_category == category
        assert entity.entity_registry_enabled_default
        assert entity.unique_id == "test-mac-mode"
        assert entity.options == options
        assert entity.current_option == "outside"

        if model != "Lite":
            entity.async_write_ha_state = Mock()
            await entity.async_select_option(options[1])
            coordinator.set.assert_awaited_once_with(mode=options[1])
            assert entity.current_option == options[1]

        switches = []
        await async_setup_switch(hass, entry, switches.extend)
        recirculation = [switch for switch in switches if isinstance(switch, TionRecirculationSwitch)]
        if model != "S4":
            assert not recirculation
            continue

        switch, = recirculation
        assert switch.unique_id == "test-mac-recirculation"
        assert switch.entity_category is None
        assert switch.entity_registry_enabled_default
        assert switch.is_on is True  # The select and switch share the reported state.

        coordinator.set.reset_mock()
        await switch.async_turn_off()
        assert switch.is_on is False
        await switch.async_turn_on()
        assert switch.is_on is True
        assert coordinator.set.await_args_list == [call(mode="outside"), call(mode="recirculation")]

        del coordinator.data["mode"]
        assert switch.is_on is None


asyncio.run(check_air_mode())
