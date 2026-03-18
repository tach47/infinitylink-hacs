"""Constants for the InfinityLink (ECOBOXX / Provista PCC) integration."""

DOMAIN = "infinitylink"
MANUFACTURER = "ECOBOXX / Provista"

# ── BLE Profile ──────────────────────────────────────────────────────────────
SERVICE_UUID    = "0000fff0-0000-1000-8000-00805f9b34fb"
WRITE_UUID      = "0000fff3-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID     = "0000fff4-0000-1000-8000-00805f9b34fb"

# BLE advertisement names — app does case-insensitive *contains* match on these.
# Device advertises as e.g. "ECOBOXX Charger", "ProvistaCharger A1B2"
BLE_NAME_SUBSTRINGS = ("ProvistaCharger", "ECOBOXX")

# ── Frame delimiters ─────────────────────────────────────────────────────────
FRAME_START = bytes([0x5A, 0x5A])
FRAME_END   = bytes([0xA5, 0xA5])

# ── Direction bytes (host → device) ─────────────────────────────────────────
DIR_READ  = 0x02   # request / query
DIR_WRITE = 0x03   # set / control

# ── Command IDs ──────────────────────────────────────────────────────────────
CMD_GET_FW_PCC              = 0x01
CMD_GET_PRODUCT_TYPE        = 0x02
CMD_GET_FW_BLE              = 0x03
CMD_SET_LI_ACTIVE           = 0x06
CMD_SET_DC_OUTPUT           = 0x07
CMD_REALTIME_DATA           = 0x0A   # response tag from device
CMD_GET_CHARGE_PROCESS      = 0x0C
CMD_CLEAR_HISTORY           = 0x0D
CMD_CHARGE_ENABLE           = 0x0F
CMD_SET_GEAR                = 0x10
CMD_CHARGE_PROCESS_COMPLETE = 0x11
CMD_REQUEST_REALTIME_NOW    = 0x12   # NOTIFY_DEVICE_UPLOAD_REALTIME_DATA_IMMEDIATELY
CMD_GET_HISTORY             = 0x22
CMD_GET_HISTORY2            = 0x23
CMD_CLEAR_ALERT             = 0x20
CMD_OTA                     = 0x55

# ── Device / product types ────────────────────────────────────────────────────
# Returned by CMD_GET_PRODUCT_TYPE; used to pick gear table.
# Source: b2/b.java  b() method
PRODUCT_INFB004    = 0   # 4A 6V/12V         (PCC140)
PRODUCT_INFB008    = 1   # 8A 12V            (PCC180) ← ECOBOXX 8A / this charger
PRODUCT_INFB004_US = 2   # 4A 6V/12V US SKU  (PCC040)
PRODUCT_INFB008_US = 3   # 8A 12V US SKU     (PCC080) — same gears as INFB008
PRODUCT_INFB016    = 4   # 16A multi-V       (PCC160)
PRODUCT_INFB016_US = 5   # 6–24A multi-V US  (PCC240)

# ── Gear / mode tables ────────────────────────────────────────────────────────
# Key: (product_type, gear_code) → display name
GEAR_NAMES: dict[tuple[int, int], str] = {
    # INFB004 / PCC140
    (0, 0): "12V STD",  (0, 1): "12V AGM",  (0, 2): "12V LI",
    (0, 3): "6V STD",   (0, 4): "6V AGM",   (0, 5): "6V LI",
    # INFB008 / PCC180  ← **this charger**
    (1, 0): "2A STD",   (1, 1): "2A AGM",   (1, 2): "2A LI",
    (1, 3): "8A STD",   (1, 4): "8A AGM",   (1, 5): "8A LI",
    (2, 0): "2A STD",   (2, 1): "2A AGM",   (2, 2): "2A LI",
    (2, 3): "8A STD",   (2, 4): "8A AGM",   (2, 5): "8A LI",
    (3, 0): "2A STD",   (3, 1): "2A AGM",   (3, 2): "2A LI",
    (3, 3): "8A STD",   (3, 4): "8A AGM",   (3, 5): "8A LI",
    # INFB016 / PCC160
    (4, 0): "STD 12V 4A",  (4, 1): "STD 12V 8A",  (4, 2): "STD 12V 16A",
    (4, 3): "AGM 12V 4A",  (4, 4): "AGM 12V 8A",  (4, 5): "AGM 12V 16A",
    (4, 6): "LI 12V 4A",   (4, 7): "LI 12V 8A",   (4, 8): "LI 12V 16A",
    (4, 9): "RECON 12V 16A", (4,10): "COLD 12V 16A",
    (4,11): "STD 24V 4A",  (4,12): "STD 24V 8A",
    (4,13): "AGM 24V 4A",  (4,14): "AGM 24V 8A",
    (4,15): "LI 24V 4A",   (4,16): "LI 24V 8A",
    (4,17): "RECON 24V 8A",(4,18): "COLD 24V 8A",
    # INFB016-US / PCC240
    (5, 0): "STD 12V 6A",  (5, 1): "STD 12V 12A", (5, 2): "STD 12V 24A",
    (5, 3): "AGM 12V 6A",  (5, 4): "AGM 12V 12A", (5, 5): "AGM 12V 24A",
    (5, 6): "LI 12V 6A",   (5, 7): "LI 12V 12A",  (5, 8): "LI 12V 24A",
    (5, 9): "RECON 12V 24A",(5,10): "COLD 12V 24A",
    (5,11): "STD 24V 6A",  (5,12): "STD 24V 12A",
    (5,13): "AGM 24V 6A",  (5,14): "AGM 24V 12A",
    (5,15): "LI 24V 6A",   (5,16): "LI 24V 12A",
    (5,17): "RECON 24V 12A",(5,18): "COLD 24V 12A",
}

# ── Charging stage names ──────────────────────────────────────────────────────
# Stage integers as decoded from status byte.
# STD / AGM / COLD batteries (8 stages):
CHARGE_STAGES_STD = {
    0: "Idle",
    1: "Battery Test",
    2: "Desulfation",
    3: "Soft Start",
    4: "Bulk Charging",
    5: "Absorption",
    6: "Analysis",
    7: "Float",
    8: "Pulse / Maintain",
}

# LiFePO4 (6 stages):
CHARGE_STAGES_LI = {
    0: "Idle",
    1: "Battery Test",
    2: "Pre-Charge",
    3: "Bulk Charging",
    4: "Absorption",
    5: "Analysis",
    6: "Fully Charged",
}

# RECON (9 stages):
CHARGE_STAGES_RECON = {
    0: "Idle",
    1: "Battery Test",
    2: "Desulfation",
    3: "Soft Start",
    4: "Bulk Charging",
    5: "Absorption",
    6: "Boost Charge",
    7: "Analysis",
    8: "Float",
    9: "Pulse / Maintain",
}

# ── Alarm codes ───────────────────────────────────────────────────────────────
ALARM_CODES = {
    0: None,
    1: "Over Voltage",
    2: "Under Voltage",
    3: "Over Temperature",
    4: "Short Circuit",
    5: "Reverse Polarity",
    6: "Battery Fault",
}

# ── OTA / firmware update ─────────────────────────────────────────────────────
OTA_ENDPOINT = "http://119.23.136.169:10005/App/getOta"

# Maps product_type integer → base proModel string used by the OTA API.
# Source: b2/b.java  a(productName, bleName) method
PRODUCT_API_NAMES: dict[int, str] = {
    0: "PCC140",   # INFB004
    1: "PCC180",   # INFB008
    2: "PCC040",   # INFB004-US
    3: "PCC080",   # INFB008-US
    4: "PCC160",   # INFB016
    5: "PCC240",   # INFB016-US
}

# Suffix appended when the BLE advertisement name contains "ECOBOXX".
# Note: "EocoBoxx" is a typo in the original app that the server mirrors exactly.
OTA_ECOBOXX_SUFFIX = "_EocoBoxx"

# ── Polling ───────────────────────────────────────────────────────────────────
POLL_INTERVAL_SECONDS = 10
CONNECTION_TIMEOUT    = 20
