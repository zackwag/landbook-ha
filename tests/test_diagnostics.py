"""Tests for diagnostics output and credential redaction."""

from __future__ import annotations

import json
from collections import deque
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from landbook_api import LandbookAPIError
from landbook_api.local_protocol import TTLVField

from custom_components.landbook.const import DOMAIN
from custom_components.landbook.diagnostics import (
    REDACT,
    async_get_config_entry_diagnostics,
)

TSL_MODEL = {
    "properties": [
        {"code": "power", "type": "PROPERTY", "subType": "RW", "dataType": "BOOL"},
        {"code": "remain_time", "type": "PROPERTY", "subType": "R", "dataType": "INT"},
    ],
    "events": [],
    "services": [],
}


@pytest.fixture(autouse=True)
def mock_api():
    with (
        patch(
            "custom_components.landbook.diagnostics.async_get_tsl_model",
            new_callable=AsyncMock,
            return_value=TSL_MODEL,
        ) as tsl_model,
        patch(
            "custom_components.landbook.diagnostics.async_get_device_attributes",
            new_callable=AsyncMock,
            return_value={
                "customizeTslInfo": [{"resourceCode": "remain_time", "resourceValce": "2760"}],
                "deviceData": {"version": "2.1.0", "ip": "192.168.1.50"},
            },
        ) as attrs,
    ):
        yield tsl_model, attrs


@pytest.fixture()
def hass_with_entry():
    hass = MagicMock()
    entry = MagicMock()
    entry.entry_id = "diag_entry"
    entry.data = {
        "bearer_token": "secret_token",
        "refresh_token": "secret_refresh",
        "email": "user@example.com",
        "password": "hunter2",
        "uid": "user_123",
        "device_key": "dk1",
        "product_key": "pk1",
        "region": "us",
        "device_name": "Living Room Fan",
        "product_name": "OmniBreeze",
        "fw_version": "2.1.0",
        "auth_key": "secret_local_key",
    }
    entry.options = {"temperature_unit": "°F"}

    mqtt_client = MagicMock()
    mqtt_client.is_connected = True

    hass.data = {
        DOMAIN: {
            "diag_entry": {
                "device_id": "qdpk1dk1",
                "pk": "pk1",
                "dk": "dk1",
                "uid": "user_123",
                "online": True,
                "power_prop": {"code": "power"},
                "speed_prop": {"code": "speed"},
                "mode_prop": {"code": "mode"},
                "oscillation_prop": None,
                "countdown_prop": None,
                "temperature_prop": {"code": "temperature"},
                "light_props": [{"code": "light"}],
                "extra_props": [{"code": "sound"}],
                "state": {"power": True, "speed": 6},
                "message_log": deque(
                    [
                        {
                            "time": "2026-12-08T12:00:00+00:00",
                            "source": "bus_",
                            # dk under a key redaction doesn't know, and inside a string
                            "payload": {"sn": "dk1", "topic": "q/1/d/qdpk1dk1/bus", "kv": {}},
                        },
                    ]
                ),
            },
            "_accounts": {
                "user_123": {
                    "client": mqtt_client,
                    "entries": {"diag_entry"},
                },
            },
        },
    }
    return hass, entry


@pytest.mark.asyncio
async def test_diagnostics_output_shape(hass_with_entry):
    hass, entry = hass_with_entry
    result = await async_get_config_entry_diagnostics(hass, entry)

    assert "config_entry" in result
    assert "device" in result
    assert "tsl_props" in result
    assert "current_state" in result
    assert "mqtt" in result
    assert "local" in result


@pytest.mark.asyncio
async def test_credentials_redacted(hass_with_entry):
    hass, entry = hass_with_entry
    result = await async_get_config_entry_diagnostics(hass, entry)

    config = result["config_entry"]
    assert config.get("bearer_token") != "secret_token"
    assert config.get("refresh_token") != "secret_refresh"
    assert config.get("email") != "user@example.com"
    assert config.get("password") != "hunter2"
    assert config.get("uid") != "user_123"


@pytest.mark.asyncio
async def test_non_sensitive_fields_present(hass_with_entry):
    hass, entry = hass_with_entry
    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["device"]["pk"] == "pk1"
    assert result["device"]["online"] is True
    assert result["device"]["fw_version"] == "2.1.0"
    assert result["tsl_props"]["power"] == "power"
    assert result["tsl_props"]["lights"] == ["light"]
    assert result["current_state"]["power"] is True
    assert result["mqtt"]["connected"] is True
    assert "diag_entry" in result["mqtt"]["shared_devices"]


@pytest.mark.asyncio
async def test_redact_set_covers_all_secrets():
    expected = {"bearer_token", "refresh_token", "email", "password", "uid", "auth_key"}
    assert expected <= REDACT
    assert {"device_key", "dk", "device_id", "deviceKey", "deviceId", "authKey"} <= REDACT


@pytest.mark.asyncio
async def test_no_secret_appears_anywhere(hass_with_entry):
    hass, entry = hass_with_entry
    result = await async_get_config_entry_diagnostics(hass, entry)

    dumped = json.dumps(result)
    for secret in (
        "secret_token",
        "secret_refresh",
        "user@example.com",
        "hunter2",
        "user_123",
        "secret_local_key",
        "dk1",
        "192.168.1.50",
    ):
        assert secret not in dumped, secret
    assert result["message_log"][0]["payload"]["topic"] == "q/1/d/qdpk1**REDACTED**/bus"


@pytest.mark.asyncio
async def test_includes_full_tsl_model_and_current_values(hass_with_entry, mock_api):
    hass, entry = hass_with_entry
    tsl_model, attrs = mock_api
    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["tsl_model"] == TSL_MODEL
    assert result["current_values"] == [{"resourceCode": "remain_time", "resourceValce": "2760"}]
    assert len(result["message_log"]) == 1
    tsl_model.assert_awaited_once_with("secret_token", "pk1", "us")
    attrs.assert_awaited_once_with("secret_token", "pk1", "dk1", "us")


@pytest.mark.asyncio
async def test_prefers_in_memory_account_token(hass_with_entry, mock_api):
    hass, entry = hass_with_entry
    hass.data[DOMAIN]["_account_tokens"] = {"user_123": {"access": "fresher_token"}}
    tsl_model, _ = mock_api
    result = await async_get_config_entry_diagnostics(hass, entry)

    tsl_model.assert_awaited_once_with("fresher_token", "pk1", "us")
    assert "fresher_token" not in json.dumps(result)


@pytest.mark.asyncio
async def test_api_failure_still_returns_diagnostics(hass_with_entry, mock_api):
    hass, entry = hass_with_entry
    tsl_model, attrs = mock_api
    tsl_model.side_effect = LandbookAPIError("productTSL rejected: nope")
    attrs.side_effect = LandbookAPIError("attributes rejected: nope")
    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["tsl_model"] == {"error": "productTSL rejected: nope"}
    assert result["current_values"] == {"error": "attributes rejected: nope"}
    assert result["current_state"]["power"] is True


@pytest.mark.asyncio
async def test_local_status_when_disconnected(hass_with_entry):
    hass, entry = hass_with_entry
    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["local"] == {"connected": False, "codes": [], "stall_streak": 0}


@pytest.mark.asyncio
async def test_local_status_when_connected(hass_with_entry):
    hass, entry = hass_with_entry
    hass.data[DOMAIN]["diag_entry"].update(
        local_client=MagicMock(), local_codes={"switch", "temperature"}, local_stall_streak=2
    )
    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["local"] == {
        "connected": True,
        "codes": ["switch", "temperature"],
        "stall_streak": 2,
    }


@pytest.mark.asyncio
async def test_struct_values_become_plain_json(hass_with_entry):
    hass, entry = hass_with_entry
    # A local STRUCT push, like the PPS2400's ECO_mode_set (#100)
    eco = [TTLVField(1, 0, False), TTLVField(2, 2, 5), TTLVField(3, 3, "sn-dk1")]
    entry_data = hass.data[DOMAIN]["diag_entry"]
    entry_data["state"]["ECO_mode_set"] = eco
    entry_data["message_log"].append(
        {"source": "local", "fields": [{"id": 34, "code": "ECO_mode_set", "value": eco}]}
    )
    result = await async_get_config_entry_diagnostics(hass, entry)

    expected = [
        {"id": 1, "type": 0, "value": False},
        {"id": 2, "type": 2, "value": 5},
        {"id": 3, "type": 3, "value": "sn-**REDACTED**"},
    ]
    assert result["current_state"]["ECO_mode_set"] == expected
    assert result["message_log"][1]["fields"][0]["value"] == expected
    json.dumps(result)
