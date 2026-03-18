"""Update platform for InfinityLink — tracks available firmware via the OTA API."""
from __future__ import annotations

import logging
from typing import Any, Optional

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    OTA_ECOBOXX_SUFFIX,
    OTA_ENDPOINT,
    PRODUCT_API_NAMES,
)
from .coordinator import InfinityLinkCoordinator

_LOGGER = logging.getLogger(__name__)


def _pro_model(coordinator: InfinityLinkCoordinator) -> str:
    """Return the proModel string for this device's OTA API lookup.

    Mirrors b2/b.java a(productName, bleName):
    - Base name comes from product_type integer → PRODUCT_API_NAMES
    - "_EocoBoxx" suffix added when BLE name contains "ECOBOXX" (case-insensitive)
    """
    base = PRODUCT_API_NAMES.get(coordinator.product_type, "PCC180")
    if "ECOBOXX" in coordinator.device_name.upper():
        return base + OTA_ECOBOXX_SUFFIX
    return base


async def _fetch_ota(hass: HomeAssistant, pro_model: str) -> Optional[dict]:
    """POST to the OTA endpoint and return the data dict, or None.

    Tries the given proModel first; if the response has no 'data' field and the
    proModel has the EocoBoxx suffix, retries with the bare base name — the
    ECOBOXX INFB008 has no dedicated OTA entry but shares firmware with PCC180.
    """
    session = async_get_clientsession(hass)

    async def _post(model: str) -> Optional[dict]:
        try:
            resp = await session.post(
                OTA_ENDPOINT,
                json={"proModel": model, "type": 1},
                timeout=10,
            )
            body = await resp.json(content_type=None)
            return body.get("data")
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("OTA check failed for %s: %s", model, err)
            return None

    data = await _post(pro_model)
    if data is None and pro_model.endswith(OTA_ECOBOXX_SUFFIX):
        base = pro_model[: -len(OTA_ECOBOXX_SUFFIX)]
        _LOGGER.debug("No OTA entry for %s, retrying with %s", pro_model, base)
        data = await _post(base)
    return data


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: InfinityLinkCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        InfinityLinkFirmwareUpdate(coordinator, hass, "pcc"),
        InfinityLinkFirmwareUpdate(coordinator, hass, "ble"),
    ])


class InfinityLinkFirmwareUpdate(CoordinatorEntity[InfinityLinkCoordinator], UpdateEntity):
    """Firmware update entity for one component (PCU or BLE module)."""

    _attr_has_entity_name = True
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
    _attr_auto_update = False

    def __init__(
        self,
        coordinator: InfinityLinkCoordinator,
        hass: HomeAssistant,
        component: str,  # "pcc" or "ble"
    ) -> None:
        super().__init__(coordinator)
        self._hass = hass
        self._component = component
        self._attr_unique_id = f"{coordinator._address}_fw_update_{component}"
        self._attr_name = (
            "Charger Firmware" if component == "pcc" else "BLE Module Firmware"
        )
        self._attr_device_info = _device_info(coordinator)
        self._latest_version: Optional[str] = None
        self._release_notes: Optional[str] = None
        self._download_url: Optional[str] = None

    # ── installed version comes straight from the coordinator ─────────────────

    @property
    def installed_version(self) -> Optional[str]:
        if self._component == "pcc":
            return self.coordinator.fw_pcc
        return self.coordinator.fw_ble

    # ── latest version is fetched from the OTA API ────────────────────────────

    @property
    def latest_version(self) -> Optional[str]:
        return self._latest_version

    @property
    def release_summary(self) -> Optional[str]:
        return self._release_notes

    async def async_release_notes(self) -> Optional[str]:
        return self._release_notes

    # ── poll the OTA endpoint ─────────────────────────────────────────────────

    async def async_update(self) -> None:
        """Fetch latest available version from the OTA server."""
        pro_model = _pro_model(self.coordinator)
        data = await _fetch_ota(self._hass, pro_model)

        if data is None:
            _LOGGER.debug("No OTA data returned for %s", pro_model)
            return

        if self._component == "pcc":
            self._latest_version = data.get("versionPcc")
            self._download_url = data.get("pccFile")
        else:
            self._latest_version = data.get("version")   # BLE version key is "version"
            self._download_url = data.get("bluetoothFile")

        self._release_notes = data.get("tip")
        _LOGGER.debug(
            "%s OTA: installed=%s latest=%s",
            self._component.upper(),
            self.installed_version,
            self._latest_version,
        )


def _device_info(coordinator: InfinityLinkCoordinator) -> dict:
    from homeassistant.helpers.device_registry import DeviceInfo
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator._address)},
        name=coordinator.device_name,
        manufacturer="ECOBOXX / Provista",
        model="InfinityLink Battery Charger",
        sw_version=coordinator.fw_pcc,
    )
