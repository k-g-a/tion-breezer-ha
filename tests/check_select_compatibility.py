"""Run inside either supported Home Assistant test image."""
import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.components.select import SelectEntity
from homeassistant.const import CONF_MAC
from homeassistant.helpers.entity import EntityCategory

from custom_components.tion_breezer_2026 import TionInstance
from custom_components.tion_breezer_2026.const import DOMAIN
from custom_components.tion_breezer_2026.select import async_setup_entry


async def check_air_mode():
    for model, category, options in (
        ("S3", None, ["outside", "mixed", "recirculation"]),
        ("S4", None, ["outside", "recirculation"]),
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
        entities = []
        await async_setup_entry(hass, SimpleNamespace(unique_id=coordinator.unique_id), entities.extend)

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


asyncio.run(check_air_mode())
