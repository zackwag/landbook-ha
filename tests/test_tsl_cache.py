"""Tests for TSL model caching (CONF_TSL_CACHE) in async_setup_entry."""

from __future__ import annotations

import pytest

from custom_components.landbook import async_setup, async_setup_entry
from custom_components.landbook.const import CONF_LEGACY_TSL_CACHE, CONF_TSL_CACHE, DOMAIN

from .conftest import make_config_entry, make_hass, register_entry, tsl_model

POWER = {"code": "power", "id": 1, "name": "Power", "dataType": "BOOL", "sort": 0, "specs": []}
TEMPERATURE = {
    "code": "temperature",
    "id": 21,
    "name": "Current temperature",
    "dataType": "INT",
    "subType": "R",
    "sort": 6,
    "specs": {"unit": "℉"},
}


class TestTslCache:
    @pytest.mark.asyncio
    async def test_first_setup_fetches_and_caches_all_properties(self, mock_landbook_api):
        hass = make_hass()
        api = mock_landbook_api
        api.async_get_tsl_model.return_value = tsl_model([TEMPERATURE, POWER])

        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)

        api.async_get_tsl_model.assert_called_once()
        # Read-only ones included, in display order
        assert [p["code"] for p in entry.data[CONF_TSL_CACHE]] == ["power", "temperature"]
        entry_data = hass.data[DOMAIN]["e1"]
        assert [p["code"] for p in entry_data["properties"]] == ["power"]
        assert [p["code"] for p in entry_data["readonly_props"]] == ["temperature"]

    @pytest.mark.asyncio
    async def test_cached_tsl_skips_fetch_on_next_setup(self, mock_landbook_api):
        hass = make_hass()
        api = mock_landbook_api

        cached = tsl_model([POWER, TEMPERATURE])["properties"]
        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        entry.data[CONF_TSL_CACHE] = cached
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)

        api.async_get_tsl_model.assert_not_called()
        assert hass.data[DOMAIN]["e1"]["properties"] == cached[:1]
        assert hass.data[DOMAIN]["e1"]["readonly_props"] == cached[1:]

    @pytest.mark.asyncio
    async def test_legacy_writable_only_cache_refetches_once(self, mock_landbook_api):
        """The old cache has no read-only properties, so it's ignored: the
        entry re-fetches once, and the old key is dropped."""
        hass = make_hass()
        api = mock_landbook_api
        api.async_get_tsl_model.return_value = tsl_model([POWER, TEMPERATURE])

        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        entry.data[CONF_LEGACY_TSL_CACHE] = [POWER]
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)

        api.async_get_tsl_model.assert_called_once()
        assert CONF_LEGACY_TSL_CACHE not in entry.data
        assert [p["code"] for p in entry.data[CONF_TSL_CACHE]] == ["power", "temperature"]

    @pytest.mark.asyncio
    async def test_skips_non_property_entries(self, mock_landbook_api):
        hass = make_hass()
        api = mock_landbook_api
        model = tsl_model([POWER])
        model["properties"].append({"code": "fault", "type": "EVENT", "subType": "R"})
        api.async_get_tsl_model.return_value = model

        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)

        assert [p["code"] for p in entry.data[CONF_TSL_CACHE]] == ["power"]

    @pytest.mark.asyncio
    async def test_second_entry_on_same_account_caches_independently(self, mock_landbook_api):
        """Each entry caches its own TSL — a sibling with cached TSL must
        not skip the fetch for one that doesn't have it yet."""
        hass = make_hass()
        api = mock_landbook_api

        cached_entry = make_config_entry(hass, entry_id="e1", uid="u1")
        cached_entry.data[CONF_TSL_CACHE] = tsl_model([POWER])["properties"]
        register_entry(hass, cached_entry)

        fresh_entry = make_config_entry(hass, entry_id="e2", uid="u1")
        register_entry(hass, fresh_entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, cached_entry)
        await async_setup_entry(hass, fresh_entry)

        api.async_get_tsl_model.assert_called_once()  # only for the entry without a cache
        assert CONF_TSL_CACHE in fresh_entry.data

    @pytest.mark.asyncio
    async def test_only_numeric_readonly_properties_become_sensors(self, mock_landbook_api):
        """The °F temperature goes to the dedicated sensor; non-numeric
        read-only properties get no entity yet."""
        hass = make_hass()
        api = mock_landbook_api
        api.async_get_tsl_model.return_value = tsl_model(
            [
                POWER,
                TEMPERATURE,
                {"code": "remain_time", "id": 30, "dataType": "INT", "subType": "R"},
                {"code": "charging", "id": 31, "dataType": "BOOL", "subType": "R"},
            ]
        )

        entry = make_config_entry(hass, entry_id="e1", uid="u1")
        register_entry(hass, entry)

        await async_setup(hass, {})
        await async_setup_entry(hass, entry)

        entry_data = hass.data[DOMAIN]["e1"]
        assert entry_data["temperature_prop"]["code"] == "temperature"
        assert [p["code"] for p in entry_data["sensor_props"]] == ["remain_time"]
        # Every property is read on connect, read-only ones included
        sent_codes = api.mqtt.send_read.call_args.args[3]
        assert set(sent_codes) == {"power", "temperature", "remain_time", "charging"}
