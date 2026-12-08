"""Shared fixtures for Landbook integration tests."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def tsl_model(properties: list[dict]) -> dict:
    """A productTSL response; properties default to writable."""
    return {"properties": [{"type": "PROPERTY", "subType": "RW", **p} for p in properties]}


@pytest.fixture()
def mock_landbook_api():
    """Patch landbook_api callables and return them as a namespace for easy access."""
    with (
        patch(
            "custom_components.landbook.async_get_tsl_model", new_callable=AsyncMock
        ) as mock_tsl_model,
        patch(
            "custom_components.landbook.async_refresh_token", new_callable=AsyncMock
        ) as mock_async_refresh,
        patch("custom_components.landbook.refresh_token") as mock_sync_refresh,
        patch(
            "custom_components.landbook.async_get_device_attributes", new_callable=AsyncMock
        ) as mock_attrs,
        patch(
            "custom_components.landbook.async_get_device_list", new_callable=AsyncMock
        ) as mock_device_list,
        patch("custom_components.landbook.LandbookMQTTClient") as mock_mqtt_cls,
        patch("custom_components.landbook.discover_devices") as mock_discover,
        patch("custom_components.landbook.LandbookLocalClient") as mock_local_cls,
        patch("custom_components.landbook.ir.async_create_issue") as mock_create_issue,
        patch("custom_components.landbook.ir.async_delete_issue") as mock_delete_issue,
    ):
        mock_mqtt = MagicMock()
        mock_mqtt.connect = MagicMock()
        mock_mqtt.disconnect = MagicMock()
        mock_mqtt.subscribe_device = MagicMock()
        mock_mqtt.send_read = MagicMock()
        mock_mqtt_cls.return_value = mock_mqtt

        # Default: no devices found via LAN discovery, so local control
        # (always attempted, no opt-in) safely falls back to cloud MQTT
        # unless a test explicitly arranges otherwise.
        mock_discover.return_value = []

        mock_local = MagicMock()
        mock_local.connect = MagicMock()
        mock_local.disconnect = MagicMock()
        mock_local.write = MagicMock()
        mock_local_cls.return_value = mock_local

        mock_tsl_model.return_value = tsl_model(
            [
                {
                    "code": "power",
                    "name": "Power",
                    "dataType": "BOOL",
                    "sort": 0,
                    "specs": [{"name": "On", "value": "true"}, {"name": "Off", "value": "false"}],
                },
                {
                    "code": "speed",
                    "name": "Speed",
                    "dataType": "INT",
                    "sort": 1,
                    "specs": {"min": "1", "max": "12", "step": "1"},
                },
            ]
        )
        mock_attrs.return_value = {"customizeTslInfo": [], "deviceData": {}}

        # Default: empty device list, so an entry with no authKey on file
        # stays that way (backfill finds nothing) unless a test arranges a
        # matching device explicitly.
        mock_device_list.return_value = []

        yield SimpleNamespace(
            async_get_tsl_model=mock_tsl_model,
            async_refresh_token=mock_async_refresh,
            refresh_token=mock_sync_refresh,
            async_get_device_attributes=mock_attrs,
            async_get_device_list=mock_device_list,
            mqtt_cls=mock_mqtt_cls,
            mqtt=mock_mqtt,
            discover_devices=mock_discover,
            local_client_cls=mock_local_cls,
            local_client=mock_local,
            create_issue=mock_create_issue,
            delete_issue=mock_delete_issue,
        )


def make_config_entry(
    hass,
    entry_id="entry_1",
    uid="user_1",
    bearer_token="old_access",
    refresh_token="old_refresh",
):
    """Create a mock ConfigEntry and register it with hass."""
    data = {
        "bearer_token": bearer_token,
        "refresh_token": refresh_token,
        "uid": uid,
        "product_key": "pk1",
        "device_key": "dk1",
        "region": "us",
        "device_name": "Test Fan",
        "product_name": "Test Product",
    }
    entry = MagicMock()
    entry.entry_id = entry_id
    entry.data = dict(data)
    entry.options = {}
    entry.add_update_listener = MagicMock(return_value=lambda: None)
    entry.async_on_unload = MagicMock()
    entry.async_start_reauth = MagicMock()
    return entry


def make_hass():
    """Create a minimal mock HomeAssistant object."""
    hass = MagicMock()
    hass.data = {}
    hass.loop = MagicMock()
    hass.loop.call_soon_threadsafe = MagicMock()

    entries_by_id = {}

    def _async_get_entry(eid):
        return entries_by_id.get(eid)

    def _async_entries(domain):
        return list(entries_by_id.values())

    def _async_update_entry(entry, *, data=None, **kwargs):
        if data is not None:
            entry.data = dict(data)

    hass.config_entries = MagicMock()
    hass.config_entries.async_get_entry = _async_get_entry
    hass.config_entries.async_entries = _async_entries
    hass.config_entries.async_update_entry = _async_update_entry
    hass.config_entries.async_forward_entry_setups = AsyncMock()

    hass.bus = MagicMock()
    hass.bus.async_fire = MagicMock()

    async def _executor_job(fn, *args):
        return fn(*args)

    hass.async_add_executor_job = MagicMock(
        side_effect=lambda fn, *args: asyncio.ensure_future(_executor_job(fn, *args))
    )
    hass.async_create_task = MagicMock(side_effect=lambda coro: asyncio.ensure_future(coro))

    hass._entries_by_id = entries_by_id
    return hass


def register_entry(hass, entry):
    """Register a mock config entry so hass.config_entries can find it."""
    hass._entries_by_id[entry.entry_id] = entry
