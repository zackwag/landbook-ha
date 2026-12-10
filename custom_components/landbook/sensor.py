"""Sensor entities for Landbook devices."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_DEVICE_NAME,
    CONF_FW_VERSION,
    CONF_PRODUCT_KEY,
    CONF_PRODUCT_NAME,
    CONF_SIGNAL_STRENGTH,
    CONF_TEMP_UNIT,
    DOMAIN,
    SENSOR_OVERRIDES,
    TEMP_UNIT_C,
    TEMP_UNIT_F,
)

_LOGGER = logging.getLogger(__name__)

# TSL unit spellings that differ from Home Assistant's
_UNIT_ALIASES = {"℉": UnitOfTemperature.FAHRENHEIT, "℃": UnitOfTemperature.CELSIUS}

# Only units that pin down a device class unambiguously. Energy units are
# left out: they'd need a total state class, and MEASUREMENT is used here.
_UNIT_DEVICE_CLASSES = {
    UnitOfPower.WATT: SensorDeviceClass.POWER,
    UnitOfElectricPotential.VOLT: SensorDeviceClass.VOLTAGE,
    UnitOfElectricCurrent.AMPERE: SensorDeviceClass.CURRENT,
    UnitOfTime.SECONDS: SensorDeviceClass.DURATION,
    UnitOfTime.MINUTES: SensorDeviceClass.DURATION,
    UnitOfTime.HOURS: SensorDeviceClass.DURATION,
    UnitOfTemperature.CELSIUS: SensorDeviceClass.TEMPERATURE,
    UnitOfTemperature.FAHRENHEIT: SensorDeviceClass.TEMPERATURE,
}


def _sensor_config(prop: dict) -> dict:
    """Name, unit and device class for a read-only TSL property."""
    specs = prop.get("specs")
    unit = (specs.get("unit") if isinstance(specs, dict) else None) or None
    unit = _UNIT_ALIASES.get(unit, unit)
    device_class = _UNIT_DEVICE_CLASSES.get(unit)
    if unit == PERCENTAGE and "battery" in prop["code"].lower():
        device_class = SensorDeviceClass.BATTERY
    return {"name": prop.get("name") or prop["code"], "unit": unit, "device_class": device_class}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    entities = []

    temp_prop = data.get("temperature_prop")
    if temp_prop:
        entities.append(LandbookTemperatureSensor(hass, entry, data, temp_prop))

    signal_enabled = entry.options.get(
        CONF_SIGNAL_STRENGTH,
        entry.data.get(CONF_SIGNAL_STRENGTH, False),
    )
    if signal_enabled:
        entities.append(LandbookSignalSensor(hass, entry, data))

    overrides = SENSOR_OVERRIDES.get(entry.data.get(CONF_PRODUCT_KEY), {})
    configs = {p["code"]: _sensor_config(p) for p in data.get("sensor_props", [])}
    for code, override in overrides.items():
        configs[code] = {**configs.get(code, {}), **override}
    entities.extend(
        LandbookTelemetrySensor(entry, data, code, config) for code, config in configs.items()
    )

    if entities:
        async_add_entities(entities, update_before_add=False)


class LandbookTemperatureSensor(SensorEntity):
    """Temperature sensor sourced from bus_ MQTT reports."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        data: dict,
        prop: dict,
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._data = data
        self._code: str = prop["code"]
        self._attr_native_value: float | None = None

        device_name: str = entry.data[CONF_DEVICE_NAME]
        product_name: str = entry.data.get(CONF_PRODUCT_NAME, "")
        fw_version: str | None = entry.data.get(CONF_FW_VERSION)
        self._attr_unique_id = f"{entry.entry_id}_{self._code}"
        self._attr_name = "Temperature"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name,
            manufacturer="Landbook",
            model=product_name or None,
            sw_version=fw_version,
        )

    @property
    def _use_celsius(self) -> bool:
        unit = self._entry.options.get(
            CONF_TEMP_UNIT,
            self._entry.data.get(CONF_TEMP_UNIT, TEMP_UNIT_F),
        )
        return unit == TEMP_UNIT_C

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfTemperature.CELSIUS if self._use_celsius else UnitOfTemperature.FAHRENHEIT

    @property
    def available(self) -> bool:
        return self._data.get("online", True)

    def _convert(self, raw_f: float) -> float:
        if self._use_celsius:
            return round((raw_f - 32) * 5 / 9, 1)
        return raw_f

    async def async_added_to_hass(self) -> None:
        raw = self._data["state"].get(self._code)
        if raw is not None:
            try:
                self._attr_native_value = self._convert(float(raw))
            except (ValueError, TypeError):
                pass

        self.async_on_remove(
            self.hass.bus.async_listen(
                f"{DOMAIN}_state_update_{self._entry.entry_id}",
                self._handle_state_update,
            )
        )

    @callback
    def _handle_state_update(self, event: Event) -> None:
        changed: set[str] = event.data.get("changed_keys", set()) if event else set()
        if changed and self._code not in changed:
            return
        raw = self._data["state"].get(self._code)
        if raw is not None:
            try:
                self._attr_native_value = self._convert(float(raw))
                self.async_write_ha_state()
            except (ValueError, TypeError):
                _LOGGER.warning("Unexpected temperature value: %r", raw)


class LandbookSignalSensor(SensorEntity):
    """Wi-Fi signal strength sensor, polled from the REST API."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_registry_enabled_default = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, data: dict) -> None:
        self._hass = hass
        self._entry = entry
        self._data = data
        self._attr_native_value: int | None = None

        device_name: str = entry.data[CONF_DEVICE_NAME]
        product_name: str = entry.data.get(CONF_PRODUCT_NAME, "")
        fw_version: str | None = entry.data.get(CONF_FW_VERSION)
        self._attr_unique_id = f"{entry.entry_id}_signal_strength"
        self._attr_name = "Signal Strength"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name,
            manufacturer="Landbook",
            model=product_name or None,
            sw_version=fw_version,
        )

    @property
    def available(self) -> bool:
        return self._data.get("online", True)

    async def async_added_to_hass(self) -> None:
        raw = self._data.get("signal_strength")
        if raw is not None:
            self._attr_native_value = int(raw)

        self.async_on_remove(
            self.hass.bus.async_listen(
                f"{DOMAIN}_state_update_{self._entry.entry_id}",
                self._handle_state_update,
            )
        )

    @callback
    def _handle_state_update(self, event: Event) -> None:
        changed: set[str] = event.data.get("changed_keys", set()) if event else set()
        if changed and "signal_strength" not in changed:
            return
        raw = self._data.get("signal_strength")
        if raw is not None:
            self._attr_native_value = int(raw)
            self.async_write_ha_state()


class LandbookTelemetrySensor(SensorEntity):
    """Sensor for a read-only numeric TSL property (telemetry)."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: ConfigEntry,
        data: dict,
        code: str,
        config: dict,
    ) -> None:
        self._entry = entry
        self._data = data
        self._code = code
        self._attr_unique_id = f"{entry.entry_id}_{code}"
        self._attr_name = config["name"]
        self._attr_native_unit_of_measurement = config["unit"]
        self._attr_device_class = config["device_class"]
        self._attr_native_value: float | None = None

        device_name: str = entry.data[CONF_DEVICE_NAME]
        product_name: str = entry.data.get(CONF_PRODUCT_NAME, "")
        fw_version: str | None = entry.data.get(CONF_FW_VERSION)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name,
            manufacturer="Landbook",
            model=product_name or None,
            sw_version=fw_version,
        )

    @property
    def available(self) -> bool:
        return self._data.get("online", True)

    async def async_added_to_hass(self) -> None:
        self._update_value()
        self.async_on_remove(
            self.hass.bus.async_listen(
                f"{DOMAIN}_state_update_{self._entry.entry_id}",
                self._handle_state_update,
            )
        )

    def _update_value(self) -> bool:
        raw = self._data["state"].get(self._code)
        if raw is None:
            return False
        try:
            self._attr_native_value = float(raw)
        except (ValueError, TypeError):
            _LOGGER.warning("Unexpected telemetry value for %s: %r", self._code, raw)
            return False
        return True

    @callback
    def _handle_state_update(self, event: Event) -> None:
        changed: set[str] = event.data.get("changed_keys", set()) if event else set()
        if changed and self._code not in changed:
            return
        if self._update_value():
            self.async_write_ha_state()
