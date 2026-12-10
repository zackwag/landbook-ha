"""Diagnostics support for Landbook."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from landbook_api import (
    DEFAULT_REGION,
    LandbookAPIError,
    LandbookAuthError,
    async_get_device_attributes,
    async_get_tsl_model,
)

from .const import (
    CONF_AUTH_KEY,
    CONF_BEARER_TOKEN,
    CONF_DEVICE_KEY,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_PRODUCT_KEY,
    CONF_REFRESH_TOKEN,
    CONF_REGION,
    CONF_UID,
    DOMAIN,
)

# Diagnostics get attached to public GitHub issues. The device key is the
# device's hardware identifier and auth_key unlocks local LAN control, so
# both go with the account credentials. Keys cover the server's camelCase
# spellings too, for the message log and API responses.
REDACT = {
    CONF_BEARER_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_UID,
    CONF_AUTH_KEY,
    CONF_DEVICE_KEY,
    "dk",
    "device_id",
    "deviceKey",
    "deviceId",
    "authKey",
}
REDACTED = "**REDACTED**"


def _scrub(value: Any, secrets: set[str]) -> Any:
    """Replace secrets wherever they appear inside strings, under any key.

    Key-based redaction can't catch a device key embedded in a topic or an
    id string, or under a key nobody has seen yet in a device's payloads.
    Also turns local STRUCT values (nested TTLVField dataclasses) and bytes
    into plain JSON, so they're readable and scrubbed instead of repr'd.
    """
    if is_dataclass(value) and not isinstance(value, type):
        value = {f.name: getattr(value, f.name) for f in fields(value)}
    if isinstance(value, (bytes, bytearray)):
        return value.hex()
    if isinstance(value, dict):
        return {k: _scrub(v, secrets) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v, secrets) for v in value]
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, REDACTED)
    return value


async def _fetch(call: Any) -> Any:
    """Await a live API call, reporting a failure instead of failing the download."""
    try:
        return await call
    except (LandbookAPIError, LandbookAuthError) as exc:
        return {"error": str(exc)}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    domain_data = hass.data.get(DOMAIN, {})
    entry_data = domain_data.get(entry.entry_id, {})
    accounts = domain_data.get("_accounts", {})
    uid = entry_data.get("uid")
    account = accounts.get(uid, {})
    mqtt_client = account.get("client")

    # Fetched live and unfiltered, unlike the writable-only TSL the entities
    # use: read-only telemetry and its units are what new-device support needs.
    pk = entry.data.get(CONF_PRODUCT_KEY)
    dk = entry.data.get(CONF_DEVICE_KEY)
    region = entry.data.get(CONF_REGION, DEFAULT_REGION)
    token = domain_data.get("_account_tokens", {}).get(uid, {}).get("access") or entry.data.get(
        CONF_BEARER_TOKEN
    )
    tsl_model = await _fetch(async_get_tsl_model(token, pk, region))
    attributes = await _fetch(async_get_device_attributes(token, pk, dk, region))
    if isinstance(attributes, dict) and "error" not in attributes:
        # Only the property values: deviceData's network details aren't needed.
        attributes = attributes.get("customizeTslInfo")

    # Collect prop codes for each detected role
    def _prop_code(p: dict | None) -> str | None:
        return p["code"] if p else None

    result = {
        "config_entry": dict(entry.data),
        "options": dict(entry.options),
        "device": {
            "device_id": entry_data.get("device_id"),
            "pk": entry_data.get("pk"),
            "dk": entry_data.get("dk"),
            "online": entry_data.get("online"),
            "fw_version": entry.data.get("fw_version"),
        },
        "tsl_props": {
            "power": _prop_code(entry_data.get("power_prop")),
            "speed": _prop_code(entry_data.get("speed_prop")),
            "mode": _prop_code(entry_data.get("mode_prop")),
            "oscillation": _prop_code(entry_data.get("oscillation_prop")),
            "countdown": _prop_code(entry_data.get("countdown_prop")),
            "temperature": _prop_code(entry_data.get("temperature_prop")),
            "lights": [p["code"] for p in (entry_data.get("light_props") or [])],
            "extra": [p["code"] for p in (entry_data.get("extra_props") or [])],
            "sensors": [p["code"] for p in (entry_data.get("sensor_props") or [])],
        },
        "current_state": dict(entry_data.get("state", {})),
        "mqtt": {
            "connected": mqtt_client.is_connected if mqtt_client else None,
            "shared_devices": list(account.get("entries", [])),
        },
        # While connected, local is authoritative for these codes and cloud
        # bus_ reports for them are ignored; a growing stall streak means
        # short-lived sessions that get local demoted to cloud.
        "local": {
            "connected": entry_data.get("local_client") is not None,
            "codes": sorted(entry_data.get("local_codes") or ()),
            "stall_streak": entry_data.get("local_stall_streak", 0),
        },
        "tsl_model": tsl_model,
        "current_values": attributes,
        "message_log": list(entry_data.get("message_log") or []),
    }
    secrets = {
        v
        for v in (
            dk,
            entry.data.get(CONF_AUTH_KEY),
            entry.data.get(CONF_EMAIL),
            entry.data.get(CONF_UID),
            entry.data.get(CONF_BEARER_TOKEN),
            entry.data.get(CONF_REFRESH_TOKEN),
            token,
        )
        if isinstance(v, str) and v
    }
    return _scrub(async_redact_data(result, REDACT), secrets)
