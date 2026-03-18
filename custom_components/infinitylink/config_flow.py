"""Config flow — discovers InfinityLink chargers via Bluetooth."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .const import BLE_NAME_SUBSTRINGS, DOMAIN, SERVICE_UUID

_LOGGER = logging.getLogger(__name__)


def _is_infinitylink(info: BluetoothServiceInfoBleak) -> bool:
    """Return True if the advertisement looks like an InfinityLink charger.

    The app uses a case-insensitive *contains* check on the device name, so
    "ECOBOXX Charger A1B2" and "ProvistaCharger 00AA" both match.
    We also accept anything advertising service UUID FFF0 as a fallback.
    """
    name = (info.name or "").upper()
    if any(sub.upper() in name for sub in BLE_NAME_SUBSTRINGS):
        return True
    # Secondary check: FFF0 service in advertisement
    return SERVICE_UUID in (info.service_uuids or [])


class InfinityLinkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for InfinityLink."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}
        self._address: str | None = None

    # ── Bluetooth auto-discovery ──────────────────────────────────────────────

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Called automatically when HA discovers a matching BLE device."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()

        self._address = discovery_info.address
        self._discovered[discovery_info.address] = discovery_info

        self.context["title_placeholders"] = {
            "name": discovery_info.name or discovery_info.address
        }
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the discovered device."""
        info = self._discovered[self._address]  # type: ignore[index]
        if user_input is not None:
            return self.async_create_entry(
                title=info.name or self._address,
                data={CONF_ADDRESS: self._address},
            )

        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": info.name or self._address},
        )

    # ── Manual setup ──────────────────────────────────────────────────────────

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manual setup: show a picker of discovered devices."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            info = self._discovered.get(address)
            name = info.name if info else address
            return self.async_create_entry(
                title=name,
                data={CONF_ADDRESS: address},
            )

        # Collect all currently visible InfinityLink devices
        current_ids = self._async_current_ids()
        for info in async_discovered_service_info(self.hass, connectable=True):
            if info.address not in current_ids and _is_infinitylink(info):
                self._discovered[info.address] = info

        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {
                            addr: f"{info.name or addr} ({addr})"
                            for addr, info in self._discovered.items()
                        }
                    )
                }
            ),
        )
