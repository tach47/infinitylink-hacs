"""Select platform — lets the user set battery type / charging mode on the charger."""
from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, GEAR_NAMES
from .coordinator import InfinityLinkCoordinator
from .protocol import cmd_set_gear
from .sensor import _device_info

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: InfinityLinkCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([InfinityLinkModeSelect(coordinator)])


class InfinityLinkModeSelect(CoordinatorEntity[InfinityLinkCoordinator], SelectEntity):
    """
    Select entity that maps to the charger's gear/mode setting.

    The available options are derived from the product type detected at connect
    time, so the list automatically shows only the modes this specific unit
    supports (e.g. "2A STD", "8A AGM", "8A LI" for the INFB008).
    """

    _attr_has_entity_name = True
    _attr_name = "Charging Mode"
    _attr_icon = "mdi:tune-variant"

    def __init__(self, coordinator: InfinityLinkCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator._address}_mode_select"
        self._attr_device_info = _device_info(coordinator)

    # Build options lazily so we pick up the product_type after first connect
    @property
    def options(self) -> list[str]:
        pt = self.coordinator.product_type
        return [
            name
            for (ptype, _gear), name in GEAR_NAMES.items()
            if ptype == pt
        ]

    @property
    def current_option(self) -> str | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.gear_name or None

    async def async_select_option(self, option: str) -> None:
        """User picked a new mode — find its gear code and send SET_GEAR."""
        pt = self.coordinator.product_type
        gear_code: int | None = None
        for (ptype, code), name in GEAR_NAMES.items():
            if ptype == pt and name == option:
                gear_code = code
                break

        if gear_code is None:
            _LOGGER.warning("Unknown gear option '%s' for product type %d", option, pt)
            return

        _LOGGER.debug("Setting gear to %s (code %d)", option, gear_code)
        await self.coordinator.async_send(cmd_set_gear(gear_code))
        await self.coordinator.async_request_refresh()
