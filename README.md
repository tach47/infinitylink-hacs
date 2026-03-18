# InfinityLink Battery Charger — Home Assistant Integration

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![HA Version](https://img.shields.io/badge/Home%20Assistant-2023.9%2B-blue.svg)](https://www.home-assistant.io)

Integrates the **ECOBOXX InfinityLink** family of smart Bluetooth battery chargers with Home Assistant via the built-in Bluetooth stack — including **ESPHome BT proxies**.

Reverse engineered from the official `InfinityLink` Android app (`com.provista.blecharger`).

---

## Supported Devices

| Model | Description |
|---|---|
| **INFB008 / ECOBOXX 8A** | 12V, switchable 2A/8A, STD/AGM/LiFePO4 ← *tested target* |
| INFB004 | 6V/12V 4A |
| INFB004-US / INFB008-US | US SKU variants |
| INFB016 / INFB016-US | 12V/24V 4–24A multi-voltage |

The charger must be powered on (plugged into AC) for Bluetooth to be active.

---

## Features

### Sensors
| Entity | Description |
|---|---|
| **Battery Voltage** | Live voltage at the battery terminals (V) |
| **Charging Current** | Current flowing into the battery (A) |
| **Charging Power** | Calculated power (W) |
| **Charger Temperature** | Internal temperature of the charger (°C) |
| **Charging Stage** | Stage number 0–8 (0 = idle) |
| **Charging Phase** | Stage name: *Idle → Battery Test → Desulfation → Soft Start → Bulk Charging → Absorption → Analysis → Float → Pulse/Maintain* |
| **Charging Mode** | Active mode, e.g. `8A STD`, `2A AGM`, `8A LI` |
| **Battery Type** | `STD`, `AGM`, or `LI` |
| **Alarm** | Fault description or `None` |

### Binary Sensors
| Entity | Description |
|---|---|
| **Charging** | `ON` while actively pushing current (`battery_charging` class) |
| **Alarm Active** | `ON` on any fault (`problem` class) |
| **Over Temperature Protection** | `ON` when thermal limit triggered |
| **DC Output** | DC output switch state |
| Charge Switch | Raw charging enable state |

### Select
| Entity | Description |
|---|---|
| **Charging Mode** | Set battery type + current: `2A STD`, `8A STD`, `2A AGM`, `8A AGM`, `2A LI`, `8A LI` |

---

## Requirements

### Home Assistant
- **Version 2023.9.0 or later** (Bluetooth proxy active-connection support)
- The **Bluetooth integration** must be enabled

### Bluetooth
Either:
- A Bluetooth adapter on the HA host directly, **or**
- One or more **ESPHome Bluetooth proxies** in range of the charger

> ⚠️ **ESPHome proxy must be configured with `active: true`** (see below) — passive-only proxies cannot establish GATT connections.

---

## ESPHome BT Proxy Setup

If you're using an ESPHome device as a Bluetooth proxy (recommended for garage/workshop setups), make sure your ESPHome config has:

```yaml
bluetooth_proxy:
  active: true   # ← required for GATT connections
```

Full minimal example:

```yaml
esphome:
  name: bt-proxy-garage

esp32:
  board: esp32dev

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

api:
  encryption:
    key: !secret api_key

ota:
  password: !secret ota_password

logger:

bluetooth_proxy:
  active: true
```

Any ESP32 board within ~10 m of the charger works. The proxy forwards BLE traffic to HA over your local network.

---

## Installation

### Via HACS (recommended)

1. In HACS → **Integrations** → ⋮ → **Custom repositories**
2. Add `https://github.com/tach47/infinitylink-hacs` as type **Integration**
3. Install **InfinityLink Battery Charger**
4. Restart Home Assistant

### Manual

1. Copy `custom_components/infinitylink/` into your HA `config/custom_components/` folder
2. Restart Home Assistant

---

## Setup

1. Power on your InfinityLink charger (plug into AC)
2. In HA: **Settings → Devices & Services → Add Integration**
3. Search for **InfinityLink** — if the charger was auto-discovered it will appear in **Discovered**
4. Confirm and done

HA will automatically detect the charger via Bluetooth advertisement if it sees the device name (`ECOBOXX ...` or `ProvistaCharger ...`) or service UUID `0xFFF0`.

---

## How It Works

The integration connects via GATT (BLE) to the charger and:
1. Sends a "request real-time data" command every **10 seconds**
2. Receives a 30-byte notification containing voltage, current, power, temperature, charging stage, gear, and status flags
3. Parses the response using the protocol reverse-engineered from the official app

### BLE Protocol Summary

| Property | Value |
|---|---|
| Service UUID | `0000fff0-0000-1000-8000-00805f9b34fb` |
| Write UUID | `0000fff3-0000-1000-8000-00805f9b34fb` |
| Notify UUID | `0000fff4-0000-1000-8000-00805f9b34fb` |
| Frame delimiters | `[0x5A 0x5A] ... [0xA5 0xA5]` |
| Checksum | Modbus CRC-16 |

---

## Troubleshooting

**Charger not discovered**
- Make sure it's plugged into AC power — Bluetooth is off when unplugged
- Check your BT proxy has `active: true`
- Try moving the proxy closer to the charger (BLE range ~10 m)

**Entities unavailable after setup**
- The charger goes to sleep when not actively charging — walk near it or check it's still powered on
- Check HA logs for BLE connection errors

**Wrong charging mode options shown**
- The mode list is built from the product type detected at first connect. Try removing and re-adding the integration.

---

## Contributing

PRs welcome! Especially interested in:
- Confirming behaviour on INFB004 / INFB016 hardware
- Verifying alarm code mappings
- LiFePO4 charging stage validation

---

## License

MIT
