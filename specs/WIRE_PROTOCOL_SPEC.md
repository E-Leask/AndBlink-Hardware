# Unified Wire Protocol Specification (USB 2.0 + BLE 5.x)

**Version:** 0.1 (Draft)  
**Scope:** Transport-agnostic binary framing, message catalog, byte layouts, CRC validation, USB descriptors, and BLE 5.x GATT profiles shared between **AndBlink-Hardware** firmware and the **AndBlink** Android app.

---

## 1. Design Principles

1. **One Packet Format Across Both Transports:** Exact same binary payload structs travel over **USB 2.0** (wired inline splitter) and **BLE 5.x GATT** (wireless mode), so Android parses both with a single decoder.
2. **Little-Endian, Packed, Zero-Allocation:** All multi-byte integers are **little-endian** with explicit padding; every packet fits cleanly within a single 64-byte USB FS packet or a 244-byte BLE DLE notification.
3. **Resilient Framing:** Every frame carries a 2-byte Start-of-Frame magic, version, sequence counter (detecting drops), explicit payload length, and **CRC-16/CCITT-FALSE**.

---

## 2. Common Frame Envelope

Every message (Host → Pod and Pod → Host) uses this 10-byte envelope (`8-byte header + N-byte payload + 2-byte CRC`):

| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 2 B | `sof` | `uint8_t[2]` | Magic bytes: `0xAB`, `0x4B` (AndBlink) |
| `2` | 1 B | `version` | `uint8_t` | Protocol version (`0x01`) |
| `3` | 1 B | `msg_type` | `uint8_t` | Message ID (see Section 3) |
| `4` | 1 B | `flags` | `uint8_t` | Bit 0: `ACK_REQ`, Bit 1: `IS_BATCH`, Bits 2–7: reserved (`0`) |
| `5` | 1 B | `reserved` | `uint8_t` | Reserved (`0x00`) for 16-bit alignment |
| `6` | 2 B | `seq` | `uint16_t` | Monotonic per-direction sequence number (wraps `0..65535`) |
| `8` | 2 B | `payload_len` | `uint16_t` | Payload byte length (`0..220` for BLE/standard frames) |
| `10` | `N` B | `payload` | `uint8_t[N]` | Message-specific packed struct |
| `10+N` | 2 B | `crc16` | `uint16_t` | **CRC-16/CCITT-FALSE** (`poly = 0x1021`, `init = 0xFFFF`, `xorout = 0x0000`, `refin/out = false`) computed over bytes `[2 .. 10+N-1]` (excluding `sof`) |

> **USB Framing Note:** Over USB Vendor Bulk or HID Interrupt (64 B max packet), short frames (≤ 64 B) fit in a single USB transfer; frames > 64 B span consecutive transfers delimited by `sof` + `payload_len` + `crc16`. Over BLE GATT, each GATT Write/Notification carries **one complete frame** (requiring negotiated ATT MTU ≥ 247 B).

---

## 3. Message Type Catalog

### 3.1 Host → Pod Commands (`0x01..0x0F`) & Pod → Host Responses (`0x81..0x8F`)
| ID | Name | Direction | Purpose |
|---|---|---|---|
| `0x01` | `CMD_GET_INFO` | Host → Pod | Request firmware version, hardware rev, sensors, and capabilities |
| `0x81` | `RSP_DEVICE_INFO` | Pod → Host | Returns device capability struct + current `timestamp_us` |
| `0x02` | `CMD_SET_CONFIG` | Host → Pod | Configure blink thresholds, gesture flags, IMU ODR, aperture streaming |
| `0x82` | `RSP_ACK` | Pod → Host | Acknowledges command (`acked_seq`, `status_code`) |
| `0x03` | `CMD_TIME_SYNC` | Host → Pod | Clock sync ping carrying `uint64_t host_tx_us` |
| `0x83` | `RSP_TIME_SYNC` | Pod → Host | Echoes `host_tx_us` + `uint32_t pod_rx_us` + `uint32_t pod_tx_us` |
| `0x04` | `CMD_RECENTER_3DOF` | Host → Pod | Zeroes current 3DoF orientation (`mode`: `0 = Yaw+Pitch`, `1 = Yaw only`, `2 = Full 3DoF`) |
| `0x05` | `CMD_CALIBRATE_BLINK` | Host → Pod | `action`: `0 = cancel`, `1 = start_open`, `2 = start_closed`, `3 = commit_nvm`, `4 = factory_reset` |
| `0x06` | `CMD_CALIBRATE_IMU` | Host → Pod | `action`: `0 = zero_gyro_bias`, `1 = set_mount_quat`, `2 = factory_reset` |
| `0x07` | `CMD_DEBUG_EYE_FRAME` | Host → Pod | Opt-in lens alignment preview (`enable`: `0/1`, `fps`: `1..10`, `size`: `48x48` or `64x64` 4-bit/8-bit grayscale chunks) |

### 3.2 Pod → Host Asynchronous Telemetry (`0x10..0x3F`)
| ID | Name | Priority | Payload Size | Description |
|---|---|---|---|---|
| `0x10` | `EVT_BLINK` | **High** | 16 B | Discrete blink/wink/tracking state event |
| `0x11` | `STR_EYE_APERTURE` | Low (opt-in) | 12 B | Continuous normalized eyelid aperture sample |
| `0x20` | `STR_IMU_QUAT` | **High** | 16 B (1 sample) or `4 + 14×K` B (batched) | 3DoF unit quaternion (Q1.15) + optional gyro |
| `0x21` | `STR_IMU_RAW` | Debug/Opt-in | 20 B | Raw 6-axis accel + gyro + die temp |
| `0x30` | `EVT_HEALTH_STATUS` | Low (1 Hz) | 20 B | Battery, NIR LED safety telemetry, temp, drop counters |
| `0x31` | `STR_DEBUG_EYE_CHUNK` | Debug only | ≤ 200 B | Chunked eye-alignment thumbnail (only when explicitly enabled) |

---

## 4. Payload Byte Layouts

### 4.1 `EVT_BLINK` (`0x10`) — 16 Bytes
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `t_onset_us` | `uint32_t` | Pod monotonic timestamp (µs) when eyelid crossed `T_close` |
| `4` | 2 B | `duration_ms` | `uint16_t` | Closure duration in ms (`0` for `BLINK_START` / `TRACKING_LOST`) |
| `6` | 1 B | `event_type` | `uint8_t` | Blink event enum (`0x01..0x0B`, see [`BLINK_DETECTION_SPEC.md`](BLINK_DETECTION_SPEC.md#4-blink-event-taxonomy)) |
| `7` | 1 B | `eye_id` | `uint8_t` | `0 = LEFT`, `1 = RIGHT`, `2 = BOTH` |
| `8` | 2 B | `min_aperture` | `uint16_t` | Minimum `aperture_permille` reached during closure (`0..1000`) |
| `10` | 2 B | `peak_vel_per_s` | `int16_t` | Peak closing velocity (`aperture_permille / 10 ms`, negative = closing) |
| `12` | 1 B | `confidence` | `uint8_t` | Classification confidence (`0..255`) |
| `13` | 1 B | `blink_flags` | `uint8_t` | Bit 0: `IMU_SHOCK_DURING_BLINK`, Bit 1: `AMBIENT_SATURATED`, Bit 2: `CALIBRATED` |
| `14` | 2 B | `inter_blink_ms` | `uint16_t` | Gap since previous blink in ms (for `DOUBLE_BLINK` / `TRIPLE_BLINK`; `0xFFFF` if N/A) |

### 4.2 `STR_EYE_APERTURE` (`0x11`) — 12 Bytes
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `timestamp_us` | `uint32_t` | Frame exposure-midpoint timestamp (µs) |
| `4` | 2 B | `left_aperture` | `uint16_t` | Left eye aperture `0..1000` (`0xFFFF` if not present) |
| `6` | 2 B | `right_aperture` | `uint16_t` | Right eye aperture `0..1000` (`0xFFFF` if not present) |
| `8` | 1 B | `left_conf` | `uint8_t` | Left confidence `0..255` |
| `9` | 1 B | `right_conf` | `uint8_t` | Right confidence `0..255` |
| `10` | 1 B | `state_left` | `uint8_t` | State enum (`0=LOST, 1=OPEN, 2=CLOSING, 3=CLOSED, 4=OPENING, 5=LONG_HOLD, 6=RESTING`) |
| `11` | 1 B | `state_right` | `uint8_t` | Same state enum for right eye |

### 4.3 `STR_IMU_QUAT` (`0x20`) — Single (16 B) or Batched (`2 + K × SampleSize`)
To minimize BLE overhead at 100–200 Hz, `STR_IMU_QUAT` supports 1 to 4 samples per packet:

**Header (2 Bytes):**
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 1 B | `sample_count` | `uint8_t` | Number of samples `K` (`1..4`) |
| `1` | 1 B | `sample_fmt` | `uint8_t` | `0 = QUAT_ONLY` (14 B/sample), `1 = QUAT_PLUS_GYRO` (20 B/sample) |

**Per-Sample Entry (`sample_fmt = 0`, 14 Bytes):**
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `timestamp_us` | `uint32_t` | IMU hardware data-ready timestamp (µs) |
| `4` | 2 B | `qw` | `int16_t` | Quaternion `w` (`Q1.15`, `≥ 0`, divide by `32767.0`) |
| `6` | 2 B | `qx` | `int16_t` | Quaternion `x` (`Q1.15`) |
| `8` | 2 B | `qy` | `int16_t` | Quaternion `y` (`Q1.15`) |
| `10` | 2 B | `qz` | `int16_t` | Quaternion `z` (`Q1.15`) |
| `12` | 1 B | `imu_flags` | `uint8_t` | Status bitmask (see [`IMU_3DOF_SPEC.md`](IMU_3DOF_SPEC.md#33-imu-quality--status-flags-uint8_t-imu_flags)) |
| `13` | 1 B | `accuracy_est` | `uint8_t` | Estimated heading/tilt quality (`0 = uncalibrated .. 3 = high`) |

*(If `sample_fmt = 1`, 6 additional bytes immediately follow each sample: `int16_t gx, gy, gz` at `0.0625 dps/LSB`.)*

### 4.4 `STR_IMU_RAW` (`0x21`) — 20 Bytes
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `timestamp_us` | `uint32_t` | Hardware data-ready timestamp (µs) |
| `4` | 6 B | `accel_xyz` | `int16_t[3]` | Calibrated accel (`±4 g`, `0.122 mg/LSB`) |
| `10` | 6 B | `gyro_xyz` | `int16_t[3]` | Bias-removed gyro (`±2000 dps`, `61.035 mdps/LSB`) |
| `16` | 2 B | `temp_c_x100` | `int16_t` | IMU die temperature (`0.01 °C/LSB`) |
| `18` | 1 B | `imu_flags` | `uint8_t` | Status flags |
| `19` | 1 B | `reserved` | `uint8_t` | `0x00` |

### 4.5 `CMD_SET_CONFIG` (`0x02`) — 20 Bytes
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 2 B | `t_close` | `uint16_t` | Close threshold `aperture_permille` (default `300`) |
| `2` | 2 B | `t_open` | `uint16_t` | Open threshold `aperture_permille` (default `600`) |
| `4` | 2 B | `d_min_blink_ms` | `uint16_t` | Min blink closure ms (default `45`) |
| `6` | 2 B | `d_long_blink_ms` | `uint16_t` | Long blink hold ms (default `450`) |
| `8` | 2 B | `w_multi_blink_ms` | `uint16_t` | Max inter-blink gap ms (default `420`) |
| `10` | 2 B | `gesture_cooldown_ms` | `uint16_t` | Post-gesture lockout ms (default `600`) |
| `12` | 2 B | `imu_odr_hz` | `uint16_t` | `0` = off, or `50 / 100 / 200 / 250 / 500 / 1000` |
| `14` | 1 B | `aperture_stream_hz` | `uint8_t` | `0` = off (default), `30`, or `60` |
| `15` | 1 B | `blink_feature_flags` | `uint8_t` | Bit 0: `EMIT_RAW_EDGES`, Bit 1: `ENABLE_DOUBLE`, Bit 2: `ENABLE_TRIPLE`, Bit 3: `ENABLE_LONG`, Bit 4: `IMU_SHOCK_GATE` |
| `16` | 1 B | `imu_mode_flags` | `uint8_t` | Bit 0: `APPEND_GYRO`, Bit 1: `STREAM_RAW_6AXIS`, Bit 2: `ZUPT_ENABLE` |
| `17` | 1 B | `led_duty_pct` | `uint8_t` | Requested NIR strobe duty (`1..20%`, hardware-clamped per ADR-005!) |
| `18` | 2 B | `reserved` | `uint16_t` | `0x0000` |

### 4.6 `EVT_HEALTH_STATUS` (`0x30`) — 20 Bytes (1 Hz Heartbeat)
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `uptime_ms` | `uint32_t` | Pod uptime in milliseconds |
| `4` | 2 B | `vbat_mv` | `uint16_t` | Battery voltage in mV (`0` if bus-powered without battery) |
| `6` | 1 B | `bat_pct` | `uint8_t` | Battery state-of-charge `0..100` (`0xFF` if USB-only) |
| `7` | 1 B | `power_source` | `uint8_t` | `0 = BATTERY`, `1 = USB_BUS`, `2 = USB_CHARGING` |
| `8` | 2 B | `mcu_temp_c_x100` | `int16_t` | MCU / board temperature (`0.01 °C/LSB`) |
| `10` | 1 B | `cam_fps_actual` | `uint8_t` | Actual measured camera FPS |
| `11` | 1 B | `nir_duty_pct` | `uint8_t` | Active NIR LED duty cycle (`%`) |
| `12` | 2 B | `dropped_tx_pkts` | `uint16_t` | Packets dropped due to USB/BLE backpressure |
| `14` | 2 B | `health_flags` | `uint16_t` | Bit 0: `CAM_OK`, Bit 1: `IMU_OK`, Bit 2: `LED_WDG_OK`, Bit 3: `ALIGN_WARNING`, Bit 4: `THERMAL_THROTTLE` |
| `16` | 4 B | `reserved` | `uint32_t` | `0` |

---

## 5. Transport Bindings

### 5.1 USB 2.0 Transport (Wired via Module B Inline Splitter)
- **Speed:** USB 2.0 Full-Speed (`12 Mbps`) — plenty for 1000 Hz IMU (`~160 kbps`) + blinks + optional alignment preview without contending with VITURE Pro 2's USB 2.0 audio/IMU on Port 1 of the hub!
- **VID / PID:** Register an open-source PID via [pid.codes](https://pid.codes/) (`VID 0x1209`, PID TBD; prototype development uses Espressif dev PID `0x303A:0x4001`).
- **Interface 0 — Vendor-Specific Bulk (`Class 0xFF`, `SubClass 0xAB`, `Proto 0x01`):**
  - `EP1 IN` (Bulk, 64 B): Pod → Phone (`EVT_BLINK`, `STR_IMU_QUAT`, `RSP_*`, `EVT_HEALTH_STATUS`)
  - `EP1 OUT` (Bulk, 64 B): Phone → Pod (`CMD_*`)
  - *Why Vendor Bulk over CDC-ACM?* Zero kernel serial-driver contention on Android; Android `UsbManager` opens Vendor Bulk directly via `UsbDeviceConnection.bulkTransfer()` with deterministic ~1 ms polling and no baud/line-coding quirks.
- **Optional Interface 1 — USB HID Fallback (or Keyboard/Consumer HID):** Reserved if future firmware wants standalone OS-level hotkey injection without the Android USB companion service.

### 5.2 BLE 5.x GATT Transport (Wireless Mode)
- **Recommended Link Parameters:**
  - PHY: **LE 2M PHY** (fallback LE 1M PHY)
  - ATT MTU: **≥ 247 bytes** (Data Length Extension enabled)
  - Connection Interval: **`7.5 ms` preferred (`7.5–15 ms` range)** via Android `BluetoothGatt.CONNECTION_PRIORITY_HIGH`
  - Advertising Name: `AndBlink-Pod-XXXX` (last 4 hex chars of MAC)

**Custom 128-Bit Base UUID:** `6e40XXXX-b5a3-4a6e-9d62-416e64426c6b` *(ASCII suffix `AndBlk`)*

| Service / Characteristic | Short ID (`XXXX`) | Properties | Carries |
|---|---|---|---|
| **AndBlink Hardware Service** | `0001` | Primary Service | — |
| **Control & Config (`CTRL`)** | `0002` | `Write`, `Notify` / `Indicate` | `CMD_*` / `RSP_*` / `EVT_HEALTH_STATUS` |
| **Blink Event Stream (`BLINK`)** | `0003` | `Notify` (High Priority) | `EVT_BLINK`, `STR_EYE_APERTURE` |
| **3DoF IMU Stream (`IMU`)** | `0004` | `Notify` (Batched 1–4 samples) | `STR_IMU_QUAT`, `STR_IMU_RAW` |
| **Alignment Preview (`DEBUG`)** | `0005` | `Notify` (Opt-in only) | `STR_DEBUG_EYE_CHUNK` |

> **Congestion Policy (BLE):** If the BLE TX queue approaches capacity, firmware MUST drop oldest `STR_IMU_QUAT` and `STR_EYE_APERTURE` packets first and **NEVER** drop `EVT_BLINK` or `RSP_*` frames.
