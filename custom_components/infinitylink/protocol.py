"""
InfinityLink BLE protocol — packet building, CRC, and response parsing.

Packet format (host → device):
  [0x5A 0x5A] [0x01] [0x01] [dir] [len] [cmd] [data...] [crc_hi crc_lo] [0xA5 0xA5]

  dir  = 0x02 (query) or 0x03 (set/control)
  len  = number of bytes in [cmd] + [data]
  crc  = Modbus CRC-16 computed over all preceding bytes (including start)
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Optional

from .const import (
    ALARM_CODES,
    CHARGE_STAGES_LI,
    CHARGE_STAGES_RECON,
    CHARGE_STAGES_STD,
    CMD_CHARGE_ENABLE,
    CMD_CLEAR_ALERT,
    CMD_GET_FW_BLE,
    CMD_GET_FW_PCC,
    CMD_GET_PRODUCT_TYPE,
    CMD_REALTIME_DATA,
    CMD_REQUEST_REALTIME_NOW,
    CMD_SET_DC_OUTPUT,
    CMD_SET_GEAR,
    CMD_SET_LI_ACTIVE,
    DIR_READ,
    DIR_WRITE,
    FRAME_END,
    FRAME_START,
    GEAR_NAMES,
    PRODUCT_INFB016,
    PRODUCT_INFB016_US,
)

# ── Modbus CRC-16 lookup tables (from MyCrcUtil.java) ────────────────────────
_CRC_HI = [
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    1, 192, 128, 65, 0, 193, 129, 64, 0, 193, 129, 64, 1, 192, 128, 65,
    0, 193, 129, 64, 1, 192, 128, 65, 1, 192, 128, 65, 0, 193, 129, 64,
]
_CRC_LO = [
    0, 192, 193, 1, 195, 3, 2, 194, 198, 6, 7, 199, 5, 197, 196, 4,
    204, 12, 13, 205, 15, 207, 206, 14, 10, 202, 203, 11, 201, 9, 8, 200,
    216, 24, 25, 217, 27, 219, 218, 26, 30, 222, 223, 31, 221, 29, 28, 220,
    20, 212, 213, 21, 215, 23, 22, 214, 210, 18, 19, 211, 17, 209, 208, 16,
    240, 48, 49, 241, 51, 243, 242, 50, 54, 246, 247, 55, 245, 53, 52, 244,
    60, 252, 253, 61, 255, 63, 62, 254, 250, 58, 59, 251, 57, 249, 248, 56,
    40, 232, 233, 41, 235, 43, 42, 234, 238, 46, 47, 239, 45, 237, 236, 44,
    228, 36, 37, 229, 39, 231, 230, 38, 34, 226, 227, 35, 225, 33, 32, 224,
    160, 96, 97, 161, 99, 163, 162, 98, 102, 166, 167, 103, 165, 101, 100, 164,
    108, 172, 173, 109, 175, 111, 110, 174, 170, 106, 107, 171, 105, 169, 168, 104,
    120, 184, 185, 121, 187, 123, 122, 186, 190, 126, 127, 191, 125, 189, 188, 124,
    180, 116, 117, 181, 119, 183, 182, 118, 114, 178, 179, 115, 177, 113, 112, 176,
    80, 144, 145, 81, 147, 83, 82, 146, 150, 86, 87, 151, 85, 149, 148, 84,
    156, 92, 93, 157, 95, 159, 158, 94, 90, 154, 155, 91, 153, 89, 88, 152,
    136, 72, 73, 137, 75, 139, 138, 74, 78, 142, 143, 79, 141, 77, 76, 140,
    68, 132, 133, 69, 135, 71, 70, 134, 130, 66, 67, 131, 65, 129, 128, 64,
]


def _crc16(data: bytes) -> bytes:
    """Modbus CRC-16 (matches calc_crc16_2 in MyCrcUtil.java)."""
    crc_hi = 0xFF
    crc_lo = 0xFF
    for byte in data:
        idx = (byte ^ crc_lo) & 0xFF
        crc_lo = _CRC_HI[idx] ^ crc_hi
        crc_hi = _CRC_LO[idx]
    crc = (crc_hi << 8) | crc_lo
    return struct.pack(">H", crc)


# ── Packet builder ────────────────────────────────────────────────────────────

def build_packet(direction: int, cmd: int, data: bytes = b"") -> bytes:
    """Build a complete framed, CRC'd packet."""
    payload = bytes([direction, 1 + len(data), cmd]) + data
    body = FRAME_START + bytes([0x01, 0x01]) + payload
    return body + _crc16(body) + FRAME_END


# ── Convenience command constructors ─────────────────────────────────────────

def cmd_request_realtime() -> bytes:
    return build_packet(DIR_READ, CMD_REQUEST_REALTIME_NOW)

def cmd_get_product_type() -> bytes:
    return build_packet(DIR_WRITE, CMD_GET_PRODUCT_TYPE)

def cmd_get_fw_pcc() -> bytes:
    return build_packet(DIR_WRITE, CMD_GET_FW_PCC)

def cmd_get_fw_ble() -> bytes:
    return build_packet(DIR_WRITE, CMD_GET_FW_BLE)

def cmd_charge_enable(enable: bool) -> bytes:
    return build_packet(DIR_WRITE, CMD_CHARGE_ENABLE, bytes([1 if enable else 0]))

def cmd_set_gear(gear: int) -> bytes:
    return build_packet(DIR_WRITE, CMD_SET_GEAR, bytes([gear & 0xFF]))

def cmd_set_dc_output(enable: bool) -> bytes:
    return build_packet(DIR_WRITE, CMD_SET_DC_OUTPUT, bytes([1 if enable else 0]))

def cmd_set_li_active(enable: bool) -> bytes:
    return build_packet(DIR_WRITE, CMD_SET_LI_ACTIVE, bytes([1 if enable else 0]))

def cmd_clear_alert() -> bytes:
    return build_packet(DIR_WRITE, CMD_CLEAR_ALERT, bytes([1]))


# ── Helper: extract cmd ID from a notification frame ─────────────────────────

def get_cmd_id(frame: bytes) -> Optional[int]:
    """Return the command byte from a received notification, or None."""
    # Frame: [5A 5A 01 01 dir len cmd ...]
    if len(frame) >= 7 and frame[:2] == FRAME_START:
        return frame[6]
    return None


# ── Real-time data dataclass ──────────────────────────────────────────────────

@dataclass
class RealTimeData:
    voltage: float = 0.0            # Battery voltage (V)
    current: float = 0.0            # Charging current (A)
    power: float = 0.0              # Charging power (W)
    temperature: int = 0            # Charger temperature (°C)
    voltage_setting: float = 0.0    # Target charge voltage (V)
    current_setting: float = 0.0    # Target charge current (A)
    charging_stage: int = 0         # 0 = idle, 1-8 = active stages
    charging_stage_name: str = "Idle"
    gear: int = 0                   # Mode / gear index
    gear_name: str = ""             # e.g. "8A STD"
    battery_type: str = ""          # "STD", "AGM", or "LI"
    charge_enabled: bool = False    # Charging switch state
    dc_output_on: bool = False      # DC output switch state
    li_activation_on: bool = False  # LI activation state
    real_charging: bool = False     # True while actively pushing current
    over_temp_protection: bool = False
    alarm: int = 0                  # 0 = no alarm
    alarm_name: Optional[str] = field(default=None)
    product_type: int = -1          # Set by coordinator after CMD_GET_PRODUCT_TYPE


def parse_realtime(frame: bytes, product_type: int = 1) -> Optional[RealTimeData]:
    """
    Parse a CMD_REALTIME_DATA (0x0A) notification frame (30 bytes).

    Byte layout (0-indexed):
      [0-1]  START  5A 5A
      [2-3]  01 01
      [4]    direction (device→host)
      [5]    sub-byte / receiver
      [6]    cmd  (0x0A)
      [7-8]  voltage raw  (big-endian uint16, /1000 = V)
      [9-10] current raw  (/1000 = A)
      [11-12] power raw   (/100 = W)
      [13]   temperature  (uint8, °C)
      [14]   status1 byte
      [15-16] voltage setting raw (/1000 = V)
      [17-18] current setting raw (/1000 = A)
      [19]   status2 byte
      [20]   gear raw (only for product types 4 & 5)
      [28-29] CRC
    """
    if len(frame) < 30:
        return None
    if frame[:2] != FRAME_START:
        return None
    if frame[6] != CMD_REALTIME_DATA:
        return None

    hex_str = frame.hex()

    def h2i(s: str) -> int:
        return int(s, 16)

    voltage  = round(h2i(hex_str[14:18]) / 1000.0, 1)
    current  = round(h2i(hex_str[18:22]) / 1000.0, 1)
    power    = round(h2i(hex_str[22:26]) / 100.0,  1)
    temp     = h2i(hex_str[26:28])

    # status1 → 8-bit binary string (MSB first)
    s1 = format(h2i(hex_str[28:30]), "08b")
    stage_bits    = s1[0:4]          # upper nibble → charging stage
    charge_sw     = s1[5] == "1"     # charging switch enabled
    dc_out        = s1[6] == "1"     # DC output on
    li_act        = s1[7] == "1"     # LI activation on

    volt_set = round(h2i(hex_str[30:34]) / 1000.0, 1)
    curr_set = round(h2i(hex_str[34:38]) / 1000.0, 1)

    # status2 → 8-bit binary string
    s2 = format(h2i(hex_str[38:40]), "08b")
    over_temp     = s2[0] == "1"
    alarm_bits    = s2[1:4]
    gear_bits     = s2[4:7]
    real_charging = s2[7] == "1"

    # Gear decoding
    if product_type in (PRODUCT_INFB016, PRODUCT_INFB016_US):
        # PCC160/240 — gear is a separate byte at position 20
        gear_code = h2i(hex_str[40:42]) if len(frame) >= 21 else 0
    else:
        # PCC140/180 — gear encoded in status2 bits 4-6
        gear_code = int(gear_bits, 2)

    gear_name    = GEAR_NAMES.get((product_type, gear_code), "")
    battery_type = _battery_type_from_gear(gear_name)

    # Stage decoding
    stage_int = int(stage_bits, 2)
    stage_map = _stage_map_for_type(battery_type)
    stage_name = stage_map.get(stage_int, f"Stage {stage_int}")

    alarm_int  = int(alarm_bits, 2)
    alarm_name = ALARM_CODES.get(alarm_int)

    return RealTimeData(
        voltage=voltage,
        current=current,
        power=power,
        temperature=temp,
        voltage_setting=volt_set,
        current_setting=curr_set,
        charging_stage=stage_int,
        charging_stage_name=stage_name,
        gear=gear_code,
        gear_name=gear_name,
        battery_type=battery_type,
        charge_enabled=charge_sw,
        dc_output_on=dc_out,
        li_activation_on=li_act,
        real_charging=real_charging,
        over_temp_protection=over_temp,
        alarm=alarm_int,
        alarm_name=alarm_name,
        product_type=product_type,
    )


def _battery_type_from_gear(gear_name: str) -> str:
    g = gear_name.upper()
    if "LI" in g:
        return "LI"
    if "AGM" in g:
        return "AGM"
    if "RECON" in g:
        return "RECON"
    if "COLD" in g:
        return "COLD"
    return "STD"


def _stage_map_for_type(battery_type: str) -> dict[int, str]:
    if battery_type == "LI":
        return CHARGE_STAGES_LI
    if battery_type == "RECON":
        return CHARGE_STAGES_RECON
    return CHARGE_STAGES_STD


def parse_product_type(frame: bytes) -> Optional[int]:
    """Parse a CMD_GET_PRODUCT_TYPE (0x02) response."""
    if len(frame) < 9 or frame[6] != 0x02:
        return None
    return int(frame.hex()[14:16], 16)


def parse_fw_version(frame: bytes, cmd: int) -> Optional[str]:
    """Parse firmware version responses for cmd 0x01 or 0x03."""
    if len(frame) < 9 or frame[6] != cmd:
        return None
    raw = int(frame.hex()[14:16], 16)
    digits = list(str(raw).zfill(2))
    return ".".join(digits)
