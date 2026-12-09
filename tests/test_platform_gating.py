"""Tests for per-product platform gating."""

from __future__ import annotations

from typing import ClassVar
from unittest.mock import AsyncMock

import pytest

from custom_components.landbook.const import DEFAULT_PLATFORMS, PRODUCT_PLATFORMS

from .conftest import make_config_entry, make_hass, register_entry, tsl_model


class TestPlatformGating:
    """async_setup_entry should forward only the platforms for the device's product key."""

    async def _setup(self, mock_landbook_api, hass, product_key):
        from custom_components.landbook import async_setup, async_setup_entry

        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        entry.data["product_key"] = product_key
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)
        return entry

    @pytest.mark.asyncio
    async def test_omnibreeze_gets_all_platforms(self, mock_landbook_api):
        hass = make_hass()
        await self._setup(mock_landbook_api, hass, "p11vkW")

        forwarded = set(hass.config_entries.async_forward_entry_setups.call_args[0][1])
        assert forwarded == PRODUCT_PLATFORMS["p11vkW"]

    @pytest.mark.asyncio
    async def test_power_station_gets_sensor_only(self, mock_landbook_api):
        hass = make_hass()
        await self._setup(mock_landbook_api, hass, "p11tiQ")

        forwarded = set(hass.config_entries.async_forward_entry_setups.call_args[0][1])
        assert forwarded == {"sensor"}

    @pytest.mark.asyncio
    async def test_unknown_product_gets_default_platforms(self, mock_landbook_api):
        hass = make_hass()
        await self._setup(mock_landbook_api, hass, "pUnknown")

        forwarded = set(hass.config_entries.async_forward_entry_setups.call_args[0][1])
        assert forwarded == DEFAULT_PLATFORMS

    @pytest.mark.asyncio
    async def test_unload_uses_stored_platforms(self, mock_landbook_api):
        from custom_components.landbook import async_setup, async_setup_entry, async_unload_entry

        hass = make_hass()
        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        entry.data["product_key"] = "p11tiQ"
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)

        hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
        await async_unload_entry(hass, entry)

        unloaded = set(hass.config_entries.async_unload_platforms.call_args[0][1])
        assert unloaded == {"sensor"}


class TestFanRolesNeedFanPlatform:
    """Fan roles (power, mode, ...) only apply when the product gets a fan entity."""

    # The PPS2400's first writable BOOL and its only "mode" ENUM, which the fan
    # role finders would otherwise claim as power and preset mode.
    PPS2400_PROPS: ClassVar[list[dict]] = [
        {
            "id": 55,
            "code": "dc_switch_hm",
            "name": "DC on/off",
            "dataType": "BOOL",
            "sort": 8,
            "specs": [{"name": "On", "value": "true"}, {"name": "Off", "value": "false"}],
        },
        {
            "id": 27,
            "code": "charge_mode_data_hm",
            "name": "AC charging mode",
            "dataType": "ENUM",
            "sort": 20,
            "specs": [{"name": "N-Charging", "value": "1"}, {"name": "Q-Charging", "value": "2"}],
        },
    ]

    async def _setup(self, mock_landbook_api, product_key):
        from custom_components.landbook import async_setup, async_setup_entry

        mock_landbook_api.async_get_tsl_model.return_value = tsl_model(self.PPS2400_PROPS)
        hass = make_hass()
        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        entry.data["product_key"] = product_key
        register_entry(hass, entry)
        await async_setup(hass, {})
        await async_setup_entry(hass, entry)
        return hass.data["landbook"]["e1"]

    @pytest.mark.asyncio
    async def test_pps2400_controls_are_plain_entities(self, mock_landbook_api):
        data = await self._setup(mock_landbook_api, "p11uvc")

        assert data["power_prop"] is None
        assert data["mode_prop"] is None
        assert [p["code"] for p in data["extra_props"]] == [
            "dc_switch_hm",
            "charge_mode_data_hm",
        ]
        assert data["platforms"] == PRODUCT_PLATFORMS["p11uvc"]
        assert "fan" not in data["platforms"]
        mock_landbook_api.delete_issue.assert_called()

    @pytest.mark.asyncio
    async def test_fan_product_still_claims_roles(self, mock_landbook_api):
        data = await self._setup(mock_landbook_api, "p11vkW")

        assert data["power_prop"]["code"] == "dc_switch_hm"
        assert data["mode_prop"]["code"] == "charge_mode_data_hm"
