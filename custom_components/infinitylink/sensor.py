"""Sensor platform for InfinityLink battery charger."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ALARM_CODES, DOMAIN
from .coordinator import InfinityLinkCoordinator
from .protocol import RealTimeData


@dataclass(frozen=True)
class InfinityLinkSensorDescription(SensorEntityDescription):
    value_fn: Callable[[RealTimeData], Optional[str | int | float]] = lambda d: None


SENSOR_DESCRIPTIONS: tuple[InfinityLinkSensorDescription, ...] = (
    InfinityLinkSensorDescription(
        key="voltage",
        name="Battery Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value_fn=lambda d: d.voltage,
    ),
    InfinityLinkSensorDescription(
        key="current",
        name="Charging Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        value_fn=lambda d: d.current,
    ),
    InfinityLinkSensorDescription(
        key="power",
        name="Charging Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value_fn=lambda d: d.power,
    ),
    InfinityLinkSensorDescription(
        key="temperature",
        name="Charger Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: d.temperature,
    ),
    InfinityLinkSensorDescription(
        key="voltage_setting",
        name="Target Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.voltage_setting,
    ),
    InfinityLinkSensorDescription(
        key="current_setting",
        name="Target Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.current_setting,
    ),
    InfinityLinkSensorDescription(
        key="charging_stage",
        name="Charging Stage",
        icon="mdi:battery-charging",
        # Stage is 0 (idle) – 8 (pulse/maintain) as an integer
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.charging_stage,
    ),
    InfinityLinkSensorDescription(
        key="charging_stage_name",
        name="Charging Phase",
        icon="mdi:battery-charging-outline",
        # Human-readable stage name, e.g. "Bulk Charging"
        value_fn=lambda d: d.charging_stage_name,
    ),
    InfinityLinkSensorDescription(
        key="gear_name",
        name="Charging Mode",
        icon="mdi:tune",
        # e.g. "8A STD", "2A AGM"
        value_fn=lambda d: d.gear_name,
    ),
    InfinityLinkSensorDescription(
        key="battery_type",
        name="Battery Type",
        icon="mdi:car-battery",
        # "STD", "AGM", or "LI"
        value_fn=lambda d: d.battery_type,
    ),
    InfinityLinkSensorDescription(
        key="alarm",
        name="Alarm",
        icon="mdi:alert-circle",
        # Returns alarm description string, or "None"
        value_fn=lambda d: ALARM_CODES.get(d.alarm) or "None",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: InfinityLinkCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        InfinityLinkSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class InfinityLinkSensor(CoordinatorEntity[InfinityLinkCoordinator], SensorEntity):
    """A single sensor entity backed by the coordinator."""

    entity_description: InfinityLinkSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InfinityLinkCoordinator,
        description: InfinityLinkSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator._address}_{description.key}"
        self._attr_device_info = _device_info(coordinator)

    @property
    def native_value(self):
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)


def _device_info(coordinator: InfinityLinkCoordinator) -> dict:
    from homeassistant.helpers.device_registry import DeviceInfo
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator._address)},
        name=coordinator.device_name,
        manufacturer="ECOBOXX / Provista",
        model="InfinityLink Battery Charger",
        sw_version=coordinator.fw_pcc,
    )
