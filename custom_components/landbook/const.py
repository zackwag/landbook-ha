"""Constants for the Landbook integration."""

DOMAIN = "landbook"

# Region config key
CONF_REGION = "region"

# Config entry keys
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_BEARER_TOKEN = "bearer_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_UID = "uid"
CONF_DEVICE_KEY = "device_key"
CONF_PRODUCT_KEY = "product_key"
CONF_DEVICE_NAME = "device_name"
CONF_PRODUCT_NAME = "product_name"
# Required for local-LAN control login (see landbook_api.local_client). Only
# present on entries created after that support landed — older entries fall
# back to cloud MQTT if local control is enabled without one on file.
CONF_AUTH_KEY = "auth_key"
# Cached TSL properties (see _async_fetch_tsl_properties), read-only ones
# included — fetched once and reused across restarts instead of an
# unconditional REST call every setup. TSL rarely changes; remove and
# re-add the device to force a refresh if it ever does, same as
# CONF_AUTH_KEY's existing precedent.
CONF_TSL_CACHE = "tsl_properties"
# Older cache of writable properties only. Ignored, so existing entries
# re-fetch once to pick up read-only properties, then dropped.
CONF_LEGACY_TSL_CACHE = "tsl_cache"
CONF_FW_VERSION = "fw_version"
CONF_TEMP_UNIT = "temperature_unit"
TEMP_UNIT_F = "°F"
TEMP_UNIT_C = "°C"
CONF_SIGNAL_STRENGTH = "signal_strength_enabled"
SIGNAL_STRENGTH_POLL_INTERVAL = 300  # seconds
CONF_MQTT_WATCHDOG_ENABLED = "mqtt_watchdog_enabled"
# How long to wait for local-LAN discovery replies before giving up and
# falling back to cloud MQTT for accounts that opted in to local control.
# Runs once per account (cached), not per device.
LOCAL_DISCOVERY_TIMEOUT = 5.0  # seconds
LOCAL_CONNECT_TIMEOUT = 10.0  # seconds, matches LandbookLocalClient's default
LOCAL_RECONNECT_INITIAL = 5.0  # seconds before first retry
LOCAL_RECONNECT_MAX = 300.0  # cap at 5 minutes
LOCAL_RECONNECT_BACKOFF = 2.0  # multiplier per consecutive failure
LOCAL_RECONNECT_CACHED_TRIES = 3  # attempts on cached IP before fresh discovery
# A device stuck in the "connected but silent" data-plane wedge (#54) still
# completes a normal TCP connect/handshake — only its spontaneous property-push
# cycle is dead — so a bare connect() is not proof the reconnect actually
# restored a usable session. Healthy devices push everything within about a
# second of connecting (see PR #49); this gives a generous margin before an
# unconfirmed reconnect is treated as a failed attempt for backoff purposes.
LOCAL_RECONNECT_CONFIRM_TIMEOUT = 5.0  # seconds to wait for a post-reconnect data push
LOCAL_RECONNECT_CONFIRM_POLL = 0.1  # seconds between checks while waiting

# Fresh property confirmation has only been validated on OmniBreeze hardware.
LOCAL_WRITE_CONFIRM_PRODUCTS = frozenset({"p11vkW"})
LOCAL_WRITE_CONFIRM_TIMEOUT = 2.0
LOCAL_RECONNECT_STALL_COOLDOWN_THRESHOLD = (
    3  # short-lived sessions before the longer retry cooldown
)
LOCAL_RECONNECT_HEALTHY_THRESHOLD = (
    120.0  # seconds a session must survive to reset the stall streak
)

# Per-product platform sets. Products not listed here get DEFAULT_PLATFORMS
# (the full set), so existing installs of unknown devices keep working.
_ALL_PLATFORMS = frozenset({"fan", "light", "number", "select", "sensor", "switch"})
DEFAULT_PLATFORMS = _ALL_PLATFORMS
PRODUCT_PLATFORMS: dict[str, frozenset[str]] = {
    "p11vkW": _ALL_PLATFORMS,  # OmniBreeze Tower Fan
    "p11tiQ": frozenset({"sensor"}),  # IEETek SP5000 Power Station
    # ECO-WORTHY PPS2400 (rebranded Allwei). No fan, so its outputs are switches.
    "p11uvc": frozenset({"light", "number", "select", "sensor", "switch"}),
}

# Products not in PRODUCT_PLATFORMS raise a Repairs issue linking here, with
# the issue form's fields prefilled.
NEW_DEVICE_ISSUE_URL = "https://github.com/zackwag/landbook-ha/issues/new"

# Read-only numeric TSL properties become sensors, named and united from the
# TSL itself. Per-product overrides win over the TSL, and codes listed here
# get a sensor even if the TSL doesn't list them. Each entry needs "name",
# "unit" and "device_class".
SENSOR_OVERRIDES: dict[str, dict[str, dict]] = {
    # IEETek SP5000: hand-mapped in #92, before sensors came from the TSL.
    "p11tiQ": {
        "battery_percentage": {"name": "Battery Level", "unit": "%", "device_class": "battery"},
        "total_input_power": {"name": "Total Input Power", "unit": "W", "device_class": "power"},
        "total_output_power": {"name": "Total Output Power", "unit": "W", "device_class": "power"},
        "ac_input": {"name": "AC Input Power", "unit": "W", "device_class": "power"},
        "dc_input": {"name": "DC Input Power", "unit": "W", "device_class": "power"},
        "remain_charging_time": {
            "name": "Remaining Charging Time",
            "unit": "s",
            "device_class": "duration",
        },
        "remain_time": {"name": "Remaining Runtime", "unit": "s", "device_class": "duration"},
    },
    # ECO-WORTHY PPS2400 (#100): `temp` is the app's C-to-H gauge position, not
    # degrees, despite the TSL's ℃ (it reads 1 in a ~15 °C room).
    "p11uvc": {
        "temp": {"name": "Battery Temperature Level", "unit": None, "device_class": None},
    },
}

MQTT_WATCHDOG_CHECK_INTERVAL = 30  # seconds between dead-link checks
MQTT_WATCHDOG_STALE_INTERVAL = 300  # zero-inbound-MQTT time before forcing reconnect
# Same, while every device on the account is offline: silence is expected
# then, so reconnecting every 5.5 min just churns. Not skipped outright: a
# link that dies silently while devices are offline would never deliver
# the onl_ that brings them back.
MQTT_WATCHDOG_OFFLINE_STALE_INTERVAL = 1800

# Recent device messages kept per entry for diagnostics, so a new-device or
# "unavailable" report shows what the device actually sends and when.
# ~24 min of a p11uvc (~25 messages/min); ~65 min of a p11vkW (16 every ~105 s)
MESSAGE_LOG_SIZE = 600
MESSAGE_LOG_CLOUD_TOPICS = frozenset({"bus_", "onl_", "ack_"})  # never loc_/inf_

# Access tokens are issued with a 2-hour TTL (JWT exp - iat). Refresh well
# before that so the shared MQTT connection and REST calls never see an
# expired access token under normal operation.
PROACTIVE_TOKEN_REFRESH_INTERVAL = 5400  # seconds (90 minutes)

# TSL property data types
DTYPE_BOOL = "BOOL"
DTYPE_ENUM = "ENUM"
DTYPE_INT = "INT"

# MQTT topic suffixes (device_id = f"qd{pk}{dk}")
MQTT_TOPIC_COMMAND = "sys_"  # publish: commands to device
MQTT_TOPIC_REPORTS = "bus_"  # subscribe: state reports (MATTR)
MQTT_TOPIC_ACK = "ack_"  # subscribe: command acknowledgements
MQTT_TOPIC_ONLINE = "onl_"  # subscribe: online/offline events
MQTT_TOPIC_OTA = "ota_"  # subscribe: OTA updates
MQTT_TOPIC_INFO = "inf_"  # subscribe: device info push
MQTT_TOPIC_LOCATION = "loc_"  # subscribe: location push
# Will be auto-detected if sort=0 and is BOOL with on/open/enable spec
POWER_SORT_ORDER = 0

# Speed property detection: look for an INT or ENUM property with these name hints
SPEED_NAME_HINTS = ("speed", "wind", "gear", "level")

# Oscillation property detection
OSCILLATION_NAME_HINTS = ("oscillat", "swing", "rotate")

# Display name overrides: TSL property name -> HA entity name
# Keys are case-insensitive matches against p["name"].lower()
DISPLAY_NAME_OVERRIDES = {
    "light": "Device Display",
    "sound": "Device Sound",
}

# Display/backlight BOOL properties that should be light entities
DISPLAY_LIGHT_HINTS = ("light", "display", "backlight", "screen")

# Switch display name overrides and icons
# Keys match TSL property name (lowercase)
SWITCH_ICON_MAP = {
    "sound": "mdi:volume-high",
}

# Temperature property detection
TEMPERATURE_NAME_HINTS = ("temperature", "temp")

# Read-only TSL properties of these types become sensors
NUMERIC_DATA_TYPES = frozenset({"INT", "FLOAT", "DOUBLE"})
