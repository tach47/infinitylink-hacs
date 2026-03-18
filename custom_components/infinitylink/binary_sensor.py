"""Binary sensor platform for InfinityLink battery charger."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import InfinityLinkCoordinator
from .protocol import RealTimeData
from .sensor import _device_info


@dataclass(frozen=True)
class InfinityLinkBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[RealTimeData], bool] = lambda d: False


BINARY_SENSOR_DESCRIPTIONS: tuple[InfinityLinkBinarySensorDescription, ...] = (
    InfinityLinkBinarySensorDescription(
        key="real_charging",
        name="Charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        value_fn=lambda d: d.real_charging,
    ),
    InfinityLinkBinarySensorDescription(
        key="charge_enabled",
        name="Charge Switch",
        icon="mdi:toggle-switch",
        value_fn=lambda d: d.charge_enabled,
    ),
    InfinityLinkBinarySensorDescription(
        key="alarm_active",
        name="Alarm",
        device_class=BinarySensorDeviceClass.PROBLEM,
        # True whenever any non-zero alarm code is active
        value_fn=lambda d: d.alarm != 0,
    ),
    InfinityLinkBinarySensorDescription(
        key="over_temp",
        name="Over Temperature Protection",
        device_class=BinarySensorDeviceClass.HEAT,
        value_fn=lambda d: d.over_temp_protection,
    ),
    InfinityLinkBinarySensorDescription(
        key="dc_output",
        name="DC Output",
        icon="mdi:power-plug",
        value_fn=lambda d: d.dc_output_on,
    ),
    InfinityLinkBinarySensorDescription(
        key="li_activation",
        name="LI Activation",
        icon="mdi:lightning-bolt",
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.li_activation_on,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: InfinityLinkCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        InfinityLinkBinarySensor(coordinator, description)
        for description in BINARY_SENSOR_DESCRIPTIONS
    )


class InfinityLinkBinarySensor(
    CoordinatorEntity[InfinityLinkCoordinator], BinarySensorEntity
):
    entity_description: InfinityLinkBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InfinityLinkCoordinator,
        description: InfinityLinkBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator._address}_{description.key}"
        self._attr_device_info = _device_info(coordinator)

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
