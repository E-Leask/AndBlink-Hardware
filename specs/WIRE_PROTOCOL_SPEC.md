# Unified Wire Protocol Specification — Monocular Blink Pod (USB 2.0 + BLE 5.x)

**Version:** 0.3 (Draft — Simplified Blink-Only Pod Protocol; 3DoF IMU Read Directly from VITURE Pro 2)  
**Scope:** Transport-agnostic binary framing, message catalog, byte layouts, CRC validation, USB descriptors, and BLE 5.x GATT profiles shared between **Module A (Monocular Blink Pod)** firmware and the **AndBlink** Android app.

> **Design History Note:** Earlier protocol versions carrying onboard IMU streams (`STR_IMU_QUAT`, `STR_IMU_RAW`, `CMD_RECENTER_3DOF`, `CMD_CALIBRATE_IMU`) and embedded quaternions inside `EVT_BLINK` are preserved in git commits [`813f60d`](https://github.com/E-Leask/AndBlink-Hardware/commit/813f60d) and [`ffcad27`](https://github.com/E-Leask/AndBlink-Hardware/commit/ffcad27).

---

## 1. Design Principles

1. **Minimal, Ultra-Fast Blink Packets:** Because 3DoF orientation comes directly from VITURE Pro 2's built-in IMU (`VID 0x35CA`), Module A sends only compact **28-byte `EVT_BLINK` frames** (~12–20 packets/minute) plus a 1 Hz health heartbeat and periodic `CMD_TIME_SYNC` pings.
2. **One Packet Format Across Both Transports:** Identical little-endian packed structs travel over **USB 2.0** (wired inline splitter Port 2) and **BLE 5.x GATT** (wireless mode).
3. **Mandatory Clock Sync (`CMD_TIME_SYNC`):** Because Blink Pod events and VITURE IMU samples live in separate device clock domains, `CMD_TIME_SYNC` keeps Module A's `timestamp_us` aligned to Android monotonic time within `< 1 ms` (USB) / `< 5 ms` (BLE).

---

## 2. Common Frame Envelope

Every message (Host → Pod and Pod → Host) uses this 12-byte envelope (`10-byte header + N-byte payload + 2-byte CRC` = `12 + N` bytes total):

| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 2 B | `sof` | `uint8_t[2]` | Magic bytes: `0xAB`, `0x4B` (AndBlink) |
| `2` | 1 B | `version` | `uint8_t` | Protocol version (`0x03` — Blink-Only Pod protocol) |
| `3` | 1 B | `msg_type` | `uint8_t` | Message ID (see Section 3) |
| `4` | 1 B | `flags` | `uint8_t` | Bit 0: `ACK_REQ`, Bits 1–7: reserved (`0`) |
| `5` | 1 B | `reserved` | `uint8_t` | Reserved (`0x00`) for 16-bit alignment |
| `6` | 2 B | `seq` | `uint16_t` | Monotonic per-direction sequence number (wraps `0..65535`) |
| `8` | 2 B | `payload_len` | `uint16_t` | Payload byte length (`0..220`) |
| `10` | `N` B | `payload` | `uint8_t[N]` | Message-specific packed struct |
| `10+N` | 2 B | `crc16` | `uint16_t` | **CRC-16/CCITT-FALSE** (`poly = 0x1021`, `init = 0xFFFF`, `xorout = 0x0000`, `refin/out = false`) computed over bytes `[2 .. 10+N-1]` (excluding `sof`) |

> **Framing Note:** Every core message (`EVT_BLINK` = **28 B total**) fits easily inside a **single 64-byte USB FS packet** and a **single BLE GATT Notification** (even at minimum 247 B ATT MTU).

---

## 3. Message Type Catalog

### 3.1 Host → Pod Commands (`0x01..0x0F`) & Pod → Host Responses (`0x81..0x8F`)
| ID | Name | Direction | Purpose |
|---|---|---|---|
| `0x01` | `CMD_GET_INFO` | Host → Pod | Request firmware version, hardware rev, eye sensor model, eye side, and capabilities |
| `0x81` | `RSP_DEVICE_INFO` | Pod → Host | Returns device capability struct + current `timestamp_us` |
| `0x02` | `CMD_SET_CONFIG` | Host → Pod | Configure monocular blink thresholds, debounce frames, refractory lockout, LED strobe duty |
| `0x82` | `RSP_ACK` | Pod → Host | Acknowledges command (`acked_seq`, `status_code`) |
| `0x03` | `CMD_TIME_SYNC` | Host → Pod | **Mandatory** clock sync ping carrying `uint64_t host_tx_us` (for correlating with VITURE IMU ring buffer) |
| `0x83` | `RSP_TIME_SYNC` | Pod → Host | Echoes `host_tx_us` + `uint32_t pod_rx_us` + `uint32_t pod_tx_us` |
| `0x05` | `CMD_CALIBRATE_BLINK` | Host → Pod | `action`: `0 = cancel`, `1 = start_open_gaze`, `2 = start_closed`, `3 = commit_nvm`, `4 = factory_reset` |
| `0x07` | `CMD_DEBUG_EYE_FRAME` | Host → Pod | Opt-in lens alignment preview (`enable`: `0/1`, `fps`: `1..10`, `size`: `48x48` or `64x64` grayscale chunks) |

*(Note: Command IDs `0x04` and `0x06` are reserved — previously used for onboard IMU recenter/calibrate in commit `ffcad27`.)*

### 3.2 Pod → Host Asynchronous Telemetry (`0x10..0x3F`)
| ID | Name | Priority | Payload Size | Description |
|---|---|---|---|---|
| `0x10` | `EVT_BLINK` | **Critical** | **16 B** | Singular blink event (`BLINK_OCCLUDED` / `BLINK_OPEN` / `EYE_CLOSED_TIMEOUT` / `TRACKING_*`) |
| `0x11` | `STR_EYE_APERTURE` | Low (opt-in) | 10 B | Continuous monocular eyelid aperture sample (calibration/debug) |
| `0x30` | `EVT_HEALTH_STATUS` | Low (1 Hz) | 20 B | Battery, NIR LED safety telemetry, temp, camera FPS, tracking state, drop counters |
| `0x31` | `STR_DEBUG_EYE_CHUNK` | Debug only | ≤ 200 B | Chunked eye-alignment thumbnail (only when explicitly enabled) |

*(Note: Message IDs `0x20` and `0x21` are reserved — previously used for onboard IMU streams in commit `ffcad27`.)*

---

## 4. Payload Byte Layouts

### 4.1 `EVT_BLINK` (`0x10`) — 16 Bytes
Total wire size = `10 (header) + 16 (payload) + 2 (CRC) = 28 bytes`.

| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `t_event_us` | `uint32_t` | Pod monotonic timestamp (µs) of event (`t_occluded_us` for `BLINK_OCCLUDED`, `t_open_us` for `BLINK_OPEN`) |
| `4` | 2 B | `duration_ms` | `uint16_t` | `0` for `BLINK_OCCLUDED` / `TRACKING_LOST`; total occlusion duration in ms for `BLINK_OPEN` |
| `6` | 1 B | `event_type` | `uint8_t` | `0x01 = BLINK_OCCLUDED`, `0x02 = BLINK_OPEN`, `0x09 = EYE_CLOSED_TIMEOUT`, `0x0A = TRACKING_LOST`, `0x0B = TRACKING_RECOVERED` *(0x03–0x08 reserved)* |
| `7` | 1 B | `eye_id` | `uint8_t` | Monocular sensor side: `0 = LEFT`, `1 = RIGHT` |
| `8` | 2 B | `aperture_permille` | `uint16_t` | Aperture at trigger (`BLINK_OCCLUDED`) or minimum aperture reached (`BLINK_OPEN`), `0..1000` |
| `10` | 2 B | `peak_vel_per_10ms` | `int16_t` | Peak closing velocity (`aperture_permille / 10 ms`, negative = closing) |
| `12` | 1 B | `confidence` | `uint8_t` | Estimator confidence (`0..255`) |
| `13` | 1 B | `blink_flags` | `uint8_t` | Bit 0: reserved (`0`), Bit 1: `AMBIENT_SATURATED`, Bit 2: `CALIBRATED`, Bits 3–7: reserved |
| `14` | 2 B | `frame_id` | `uint16_t` | Monotonic camera frame index at trigger (aids bench latency & drop debugging) |

### 4.2 `STR_EYE_APERTURE` (`0x11`) — 10 Bytes *(Monocular Calibration/Debug Stream)*
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `timestamp_us` | `uint32_t` | Frame exposure-midpoint timestamp (µs) |
| `4` | 2 B | `aperture_permille` | `uint16_t` | Normalized eye aperture `0..1000` |
| `6` | 1 B | `eye_id` | `uint8_t` | `0 = LEFT`, `1 = RIGHT` |
| `7` | 1 B | `confidence` | `uint8_t` | Estimator confidence `0..255` |
| `8` | 1 B | `state` | `uint8_t` | `0=LOST, 1=OPEN, 2=CLOSING, 3=OCCLUDED, 4=OPENING, 5=RESTING` |
| `9` | 1 B | `reserved` | `uint8_t` | `0x00` |

### 4.3 `CMD_SET_CONFIG` (`0x02`) — 16 Bytes
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 2 B | `t_close` | `uint16_t` | Occlusion threshold `aperture_permille` (default `220`) |
| `2` | 2 B | `t_open` | `uint16_t` | Reopen threshold `aperture_permille` (default `600`) |
| `4` | 1 B | `n_confirm_frames` | `uint8_t` | Consecutive frames ≤ `t_close` before `BLINK_OCCLUDED` (default `1` @ 60 FPS, `2` @ 120 FPS) |
| `5` | 1 B | `eye_id` | `uint8_t` | Monocular sensor side: `0 = LEFT`, `1 = RIGHT` |
| `6` | 2 B | `d_refractory_ms` | `uint16_t` | Post-blink lockout ms (default `180`) |
| `8` | 2 B | `d_closed_timeout_ms` | `uint16_t` | Prolonged closure rest timeout ms (default `1500`) |
| `10` | 2 B | `v_min_close` | `int16_t` | Min closing velocity magnitude (`0` = disabled) |
| `12` | 1 B | `aperture_stream_hz` | `uint8_t` | `0` = off (default), `30`, or `60` |
| `13` | 1 B | `blink_feature_flags` | `uint8_t` | Bit 0: `EMIT_BLINK_OPEN` (default `1`), Bit 1: `VEL_GATE`, Bits 2–7: reserved |
| `14` | 1 B | `led_duty_pct` | `uint8_t` | Requested NIR strobe duty (`1..20%`, hardware-clamped per ADR-005) |
| `15` | 1 B | `reserved` | `uint8_t` | `0x00` |

### 4.4 `EVT_HEALTH_STATUS` (`0x30`) — 20 Bytes (1 Hz Heartbeat)
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `uptime_ms` | `uint32_t` | Pod uptime in milliseconds |
| `4` | 2 B | `vbat_mv` | `uint16_t` | Battery voltage in mV (`0` if USB bus-powered without battery) |
| `6` | 1 B | `bat_pct` | `uint8_t` | Battery state-of-charge `0..100` (`0xFF` if USB-only) |
| `7` | 1 B | `power_source` | `uint8_t` | `0 = BATTERY`, `1 = USB_BUS`, `2 = USB_CHARGING` |
| `8` | 2 B | `mcu_temp_c_x100` | `int16_t` | MCU / board temperature (`0.01 °C/LSB`) |
| `10` | 1 B | `cam_fps_actual` | `uint8_t` | Actual measured camera FPS |
| `11` | 1 B | `nir_duty_pct` | `uint8_t` | Active NIR LED duty cycle (`%`) |
| `12` | 2 B | `dropped_tx_pkts` | `uint16_t` | Packets dropped due to USB/BLE backpressure |
| `14` | 2 B | `health_flags` | `uint16_t` | Bit 0: `CAM_OK`, Bit 1: reserved (`0`), Bit 2: `LED_WDG_OK`, Bit 3: `ALIGN_WARNING`, Bit 4: `THERMAL_THROTTLE` |
| `16` | 4 B | `reserved` | `uint32_t` | `0` |

---

## 5. Transport Bindings

### 5.1 USB 2.0 Transport (Wired via Module B Inline Splitter Port 2)
- **Speed:** USB 2.0 Full-Speed (`12 Mbps`) — virtually zero bus load (~28 B × 0.3 Hz ≈ 67 bps!), leaving 99.99% of USB 2.0 bandwidth free for VITURE Pro 2's onboard IMU (`VID 0x35CA`) and audio on Hub Port 1!
- **VID / PID:** Register an open-source PID via [pid.codes](https://pid.codes/) (`VID 0x1209`, PID TBD; prototype uses Espressif dev PID `0x303A:0x4001`).
- **Interface 0 — Vendor-Specific Bulk (`Class 0xFF`, `SubClass 0xAB`, `Proto 0x01`):**
  - `EP1 IN` (Bulk, 64 B): Pod → Phone (`EVT_BLINK` fits in 1 single transfer!)
  - `EP1 OUT` (Bulk, 64 B): Phone → Pod (`CMD_*`)

### 5.2 BLE 5.x GATT Transport (Wireless Mode)
- **Recommended Link Parameters:**
  - PHY: **LE 2M PHY** (fallback LE 1M PHY)
  - ATT MTU: **≥ 247 bytes**
  - Connection Interval: **`7.5 ms` preferred (`7.5–15 ms` range)** via Android `BluetoothGatt.CONNECTION_PRIORITY_HIGH` so `EVT_BLINK` reaches Android fast enough to finish redrawing before the eyelid reopens.
  - Advertising Name: `AndBlink-Pod-XXXX` (last 4 hex chars of MAC)

**Custom 128-Bit Base UUID:** `6e40XXXX-b5a3-4a6e-9d62-416e64426c6b` *(ASCII suffix `AndBlk`)*

| Service / Characteristic | Short ID (`XXXX`) | Properties | Carries |
|---|---|---|---|
| **AndBlink Hardware Service** | `0001` | Primary Service | — |
| **Control & Config (`CTRL`)** | `0002` | `Write`, `Notify` / `Indicate` | `CMD_*` / `RSP_*` / `EVT_HEALTH_STATUS` |
| **Blink Trigger (`BLINK`)** | `0003` | `Notify` (**Highest Priority**) | `EVT_BLINK` (28 B), `STR_EYE_APERTURE` |
| **Alignment Preview (`DEBUG`)** | `0005` | `Notify` (Opt-in only) | `STR_DEBUG_EYE_CHUNK` |

*(Characteristic `0004` reserved — previously used for continuous Pod IMU streaming in commit `ffcad27`.)*

> **Congestion Policy (BLE):** If the BLE TX queue approaches capacity, firmware MUST drop oldest `STR_EYE_APERTURE` and `STR_DEBUG_EYE_CHUNK` packets first and **NEVER** drop `EVT_BLINK` or `RSP_*` frames.
