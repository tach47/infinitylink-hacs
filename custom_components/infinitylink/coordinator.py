"""DataUpdateCoordinator for InfinityLink — manages the BLE connection."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Optional

from bleak import BleakClient, BleakError
from bleak.backends.device import BLEDevice

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONNECTION_TIMEOUT,
    DOMAIN,
    NOTIFY_UUID,
    POLL_INTERVAL_SECONDS,
    SERVICE_UUID,
    WRITE_UUID,
)
from .protocol import (
    RealTimeData,
    cmd_get_fw_ble,
    cmd_get_fw_pcc,
    cmd_get_product_type,
    cmd_request_realtime,
    get_cmd_id,
    parse_fw_version,
    parse_product_type,
    parse_realtime,
    CMD_REALTIME_DATA,
    CMD_GET_PRODUCT_TYPE,
    CMD_GET_FW_PCC,
    CMD_GET_FW_BLE,
)

_LOGGER = logging.getLogger(__name__)


class InfinityLinkCoordinator(DataUpdateCoordinator[RealTimeData]):
    """Coordinator: connects to the charger, polls real-time data."""

    def __init__(self, hass: HomeAssistant, ble_device: BLEDevice, address: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=POLL_INTERVAL_SECONDS),
        )
        self._address = address
        self._ble_device = ble_device
        self._client: Optional[BleakClient] = None

        # Device metadata (populated on first connect)
        self.product_type: int = 1          # default to INFB008
        self.fw_pcc: Optional[str] = None
        self.fw_ble: Optional[str] = None
        self.device_name: str = ble_device.name or address

        # Latest parsed data and pending response event
        self._latest_frame: Optional[bytes] = None
        self._response_event = asyncio.Event()

    # ── Connection helpers ────────────────────────────────────────────────────

    async def _ensure_connected(self) -> BleakClient:
        """Return an active BleakClient, reconnecting if necessary."""
        if self._client and self._client.is_connected:
            return self._client

        _LOGGER.debug("Connecting to %s", self._address)

        # Refresh the BLE device handle in case it aged out
        device = bluetooth.async_ble_device_from_address(
            self.hass, self._address, connectable=True
        )
        if device:
            self._ble_device = device

        client = BleakClient(
            self._ble_device,
            disconnected_callback=self._on_disconnected,
        )
        await client.connect(timeout=CONNECTION_TIMEOUT)
        self._client = client

        # Subscribe to notifications
        await client.start_notify(NOTIFY_UUID, self._on_notification)
        _LOGGER.debug("Connected and subscribed to notifications")

        # First-time metadata fetch (product type + firmware versions)
        if self.product_type == 1 and self.fw_pcc is None:
            await self._fetch_metadata(client)

        return client

    async def _fetch_metadata(self, client: BleakClient) -> None:
        """Send metadata queries; results arrive via notifications."""
        for pkt in (cmd_get_product_type(), cmd_get_fw_pcc(), cmd_get_fw_ble()):
            try:
                await client.write_gatt_char(WRITE_UUID, pkt, response=False)
                await asyncio.sleep(0.3)
            except BleakError as err:
                _LOGGER.warning("Metadata fetch error: %s", err)

    def _on_disconnected(self, client: BleakClient) -> None:
        _LOGGER.debug("Disconnected from %s", self._address)
        self._client = None

    # ── Notification handler ──────────────────────────────────────────────────

    def _on_notification(self, _handle: int, data: bytes) -> None:
        """Called on every BLE notification from the charger."""
        cmd = get_cmd_id(data)
        if cmd is None:
            return

        if cmd == CMD_REALTIME_DATA:
            self._latest_frame = data
            self._response_event.set()
        elif cmd == CMD_GET_PRODUCT_TYPE:
            pt = parse_product_type(data)
            if pt is not None:
                self.product_type = pt
                _LOGGER.debug("Product type: %d", pt)
        elif cmd == CMD_GET_FW_PCC:
            v = parse_fw_version(data, CMD_GET_FW_PCC)
            if v:
                self.fw_pcc = v
        elif cmd == CMD_GET_FW_BLE:
            v = parse_fw_version(data, CMD_GET_FW_BLE)
            if v:
                self.fw_ble = v

    # ── DataUpdateCoordinator._async_update_data ──────────────────────────────

    async def _async_update_data(self) -> RealTimeData:
        """Request fresh real-time data from the charger."""
        try:
            client = await self._ensure_connected()

            self._response_event.clear()
            await client.write_gatt_char(
                WRITE_UUID, cmd_request_realtime(), response=True
            )

            # Wait up to 5 s for the notification to arrive
            try:
                await asyncio.wait_for(self._response_event.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                raise UpdateFailed("Timed out waiting for real-time data")

            frame = self._latest_frame
            if frame is None:
                raise UpdateFailed("No data received")

            data = parse_realtime(frame, self.product_type)
            if data is None:
                raise UpdateFailed("Failed to parse real-time data frame")

            return data

        except BleakError as err:
            self._client = None
            raise UpdateFailed(f"BLE error: {err}") from err

    # ── Control commands ──────────────────────────────────────────────────────

    async def async_send(self, packet: bytes) -> None:
        """Write an arbitrary command packet (fire-and-forget)."""
        try:
            client = await self._ensure_connected()
            await client.write_gatt_char(WRITE_UUID, packet, response=True)
        except BleakError as err:
            _LOGGER.error("Command send error: %s", err)

    async def async_disconnect(self) -> None:
        """Cleanly disconnect."""
        if self._client and self._client.is_connected:
            await self._client.disconnect()
        self._client = None
