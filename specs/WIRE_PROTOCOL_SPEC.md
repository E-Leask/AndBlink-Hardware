# Unified Wire Protocol Specification (USB 2.0 + BLE 5.x)

**Version:** 0.2 (Draft — Atomic Blink + 3DoF Quaternion Snapshot Payload)  
**Scope:** Transport-agnostic binary framing, message catalog, byte layouts, CRC validation, USB descriptors, and BLE 5.x GATT profiles shared between **AndBlink-Hardware** firmware and the **AndBlink** Android app.

---

## 1. Design Principles

1. **Atomic Blink + 3DoF Delivery:** `EVT_BLINK` (`0x10`) embeds the exact **3DoF unit quaternion snapshot (`qw, qx, qy, qz` + `imu_flags`)** captured at `t_event_us`. In the default **Blink-Triggered Pose Mode**, a single 36-byte frame over USB or BLE carries everything Android needs to snap the display to the closest integer pixel during the closed-eye window!
2. **One Packet Format Across Both Transports:** Identical little-endian packed structs travel over **USB 2.0** (wired inline splitter) and **BLE 5.x GATT** (wireless mode).
3. **Resilient Framing:** Every frame carries a 2-byte Start-of-Frame magic, version, sequence counter, explicit payload length, and **CRC-16/CCITT-FALSE**.

---

## 2. Common Frame Envelope

Every message (Host → Pod and Pod → Host) uses this 12-byte envelope (`10-byte header + N-byte payload + 2-byte CRC` = `12 + N` bytes total):

| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 2 B | `sof` | `uint8_t[2]` | Magic bytes: `0xAB`, `0x4B` (AndBlink) |
| `2` | 1 B | `version` | `uint8_t` | Protocol version (`0x02` — atomic blink+quat format) |
| `3` | 1 B | `msg_type` | `uint8_t` | Message ID (see Section 3) |
| `4` | 1 B | `flags` | `uint8_t` | Bit 0: `ACK_REQ`, Bit 1: `IS_BATCH`, Bits 2–7: reserved (`0`) |
| `5` | 1 B | `reserved` | `uint8_t` | Reserved (`0x00`) for 16-bit alignment |
| `6` | 2 B | `seq` | `uint16_t` | Monotonic per-direction sequence number (wraps `0..65535`) |
| `8` | 2 B | `payload_len` | `uint16_t` | Payload byte length (`0..220` for BLE/standard frames) |
| `10` | `N` B | `payload` | `uint8_t[N]` | Message-specific packed struct |
| `10+N` | 2 B | `crc16` | `uint16_t` | **CRC-16/CCITT-FALSE** (`poly = 0x1021`, `init = 0xFFFF`, `xorout = 0x0000`, `refin/out = false`) computed over bytes `[2 .. 10+N-1]` (excluding `sof`) |

> **Framing Note:** Every core message (`EVT_BLINK` = 36 B total) fits comfortably inside a **single 64-byte USB FS packet** and a **single BLE GATT Notification** (negotiated ATT MTU ≥ 247 B).

---

## 3. Message Type Catalog

### 3.1 Host → Pod Commands (`0x01..0x0F`) & Pod → Host Responses (`0x81..0x8F`)
| ID | Name | Direction | Purpose |
|---|---|---|---|
| `0x01` | `CMD_GET_INFO` | Host → Pod | Request firmware version, hardware rev, sensors, eye side, and capabilities |
| `0x81` | `RSP_DEVICE_INFO` | Pod → Host | Returns device capability struct + current `timestamp_us` |
| `0x02` | `CMD_SET_CONFIG` | Host → Pod | Configure monocular blink thresholds, IMU mode (`0xFFFF` Blink-Triggered or continuous Hz), LED strobe limit |
| `0x82` | `RSP_ACK` | Pod → Host | Acknowledges command (`acked_seq`, `status_code`) |
| `0x03` | `CMD_TIME_SYNC` | Host → Pod | Clock sync ping carrying `uint64_t host_tx_us` |
| `0x83` | `RSP_TIME_SYNC` | Pod → Host | Echoes `host_tx_us` + `uint32_t pod_rx_us` + `uint32_t pod_tx_us` |
| `0x04` | `CMD_RECENTER_3DOF` | Host → Pod | Zeroes current 3DoF orientation (`mode`: `0 = Yaw+Pitch [default]`, `1 = Yaw only`, `2 = Full 3DoF`) |
| `0x05` | `CMD_CALIBRATE_BLINK` | Host → Pod | `action`: `0 = cancel`, `1 = start_open_gaze`, `2 = start_closed`, `3 = commit_nvm`, `4 = factory_reset` |
| `0x06` | `CMD_CALIBRATE_IMU` | Host → Pod | `action`: `0 = zero_gyro_bias`, `1 = set_mount_quat`, `2 = factory_reset` |
| `0x07` | `CMD_DEBUG_EYE_FRAME` | Host → Pod | Opt-in lens alignment preview (`enable`: `0/1`, `fps`: `1..10`, `size`: `48x48` or `64x64` grayscale chunks) |

### 3.2 Pod → Host Asynchronous Telemetry (`0x10..0x3F`)
| ID | Name | Priority | Payload Size | Description |
|---|---|---|---|---|
| `0x10` | `EVT_BLINK` | **Critical** | **24 B** | Singular blink event (`BLINK_OCCLUDED` / `BLINK_OPEN` / `TRACKING_*`) **+ atomic 3DoF quaternion snapshot** |
| `0x11` | `STR_EYE_APERTURE` | Low (opt-in) | 10 B | Continuous monocular eyelid aperture sample (calibration/debug) |
| `0x20` | `STR_IMU_QUAT` | High (opt-in) | `2 + K × 14 B` | Optional continuous 3DoF quaternion stream (single or batched 1–4 samples) |
| `0x21` | `STR_IMU_RAW` | Debug/Opt-in | 20 B | Raw 6-axis accel + gyro + die temp |
| `0x30` | `EVT_HEALTH_STATUS` | Low (1 Hz) | 20 B | Battery, NIR LED safety telemetry, temp, tracking state, drop counters |
| `0x31` | `STR_DEBUG_EYE_CHUNK` | Debug only | ≤ 200 B | Chunked eye-alignment thumbnail (only when explicitly enabled) |

---

## 4. Payload Byte Layouts

### 4.1 `EVT_BLINK` (`0x10`) — 24 Bytes *(Atomic Blink + 3DoF Pose Snapshot)*
Total wire size = `10 (header) + 24 (payload) + 2 (CRC) = 36 bytes`.

| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `t_event_us` | `uint32_t` | Pod monotonic timestamp (µs) of event (`t_occluded_us` for `BLINK_OCCLUDED`, `t_open_us` for `BLINK_OPEN`) |
| `4` | 2 B | `duration_ms` | `uint16_t` | `0` for `BLINK_OCCLUDED` / `TRACKING_LOST`; total occlusion duration in ms for `BLINK_OPEN` |
| `6` | 1 B | `event_type` | `uint8_t` | `0x01 = BLINK_OCCLUDED`, `0x02 = BLINK_OPEN`, `0x09 = EYE_CLOSED_TIMEOUT`, `0x0A = TRACKING_LOST`, `0x0B = TRACKING_RECOVERED` *(0x03–0x08 reserved)* |
| `7` | 1 B | `eye_id` | `uint8_t` | Monocular sensor side: `0 = LEFT`, `1 = RIGHT` |
| `8` | 2 B | `aperture_permille` | `uint16_t` | Aperture at trigger (`BLINK_OCCLUDED`) or minimum aperture reached (`BLINK_OPEN`), `0..1000` |
| `10` | 2 B | `peak_vel_per_10ms` | `int16_t` | Peak closing velocity (`aperture_permille / 10 ms`, negative = closing) |
| `12` | 1 B | `confidence` | `uint8_t` | Estimator confidence (`0..255`) |
| `13` | 1 B | `blink_flags` | `uint8_t` | Bit 0: `IMU_SHOCK_DURING_BLINK`, Bit 1: `AMBIENT_SATURATED`, Bit 2: `CALIBRATED`, Bit 3: `QUAT_VALID` |
| `14` | 2 B | `qw` | `int16_t` | Snapshot 3DoF quaternion `w` at `t_event_us` (`Q1.15`, `≥ 0`, divide by `32767.0`) |
| `16` | 2 B | `qx` | `int16_t` | Snapshot 3DoF quaternion `x` (`Q1.15`) |
| `18` | 2 B | `qy` | `int16_t` | Snapshot 3DoF quaternion `y` (`Q1.15`) |
| `20` | 2 B | `qz` | `int16_t` | Snapshot 3DoF quaternion `z` (`Q1.15`) |
| `22` | 1 B | `imu_flags` | `uint8_t` | IMU status bitmask at snapshot (see [`IMU_3DOF_SPEC.md`](IMU_3DOF_SPEC.md#33-imu-quality--status-flags-uint8_t-imu_flags)) |
| `23` | 1 B | `imu_accuracy` | `uint8_t` | IMU calibration quality (`0 = uncalibrated .. 3 = high`) |

### 4.2 `STR_EYE_APERTURE` (`0x11`) — 10 Bytes *(Monocular Debug/Calibration Stream)*
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `timestamp_us` | `uint32_t` | Frame exposure-midpoint timestamp (µs) |
| `4` | 2 B | `aperture_permille` | `uint16_t` | Normalized eye aperture `0..1000` |
| `6` | 1 B | `eye_id` | `uint8_t` | `0 = LEFT`, `1 = RIGHT` |
| `7` | 1 B | `confidence` | `uint8_t` | Estimator confidence `0..255` |
| `8` | 1 B | `state` | `uint8_t` | `0=LOST, 1=OPEN, 2=CLOSING, 3=OCCLUDED, 4=OPENING, 5=RESTING` |
| `9` | 1 B | `reserved` | `uint8_t` | `0x00` |

### 4.3 `STR_IMU_QUAT` (`0x20`) — Optional Continuous Stream (`2 + K × SampleSize`)
Sent only when `imu_odr_hz` is set to a continuous rate (`50..1000 Hz`).

**Header (2 Bytes):**
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 1 B | `sample_count` | `uint8_t` | Number of samples `K` (`1..4`) |
| `1` | 1 B | `sample_fmt` | `uint8_t` | `0 = QUAT_ONLY` (14 B/sample), `1 = QUAT_PLUS_GYRO` (20 B/sample) |

**Per-Sample Entry (`sample_fmt = 0`, 14 Bytes):**
| Offset | Size | Field | Type | Description |
|---|---|---|---|---|
| `0` | 4 B | `timestamp_us` | `uint32_t` | IMU hardware data-ready timestamp (µs) |
| `4` | 2 B | `qw` | `int16_t` | Quaternion `w` (`Q1.15`, `≥ 0`) |
| `6` | 2 B | `qx` | `int16_t` | Quaternion `x` (`Q1.15`) |
| `8` | 2 B | `qy` | `int16_t` | Quaternion `y` (`Q1.15`) |
| `10` | 2 B | `qz` | `int16_t` | Quaternion `z` (`Q1.15`) |
| `12` | 1 B | `imu_flags` | `uint8_t` | Status bitmask |
| `13` | 1 B | `imu_accuracy` | `uint8_t` | Quality (`0..3`) |

*(If `sample_fmt = 1`, 6 additional bytes follow each sample: `int16_t gx, gy, gz` at `0.0625 dps/LSB`.)*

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
| `0` | 2 B | `t_close` | `uint16_t` | Occlusion threshold `aperture_permille` (default `220`) |
| `2` | 2 B | `t_open` | `uint16_t` | Reopen threshold `aperture_permille` (default `600`) |
| `4` | 1 B | `n_confirm_frames` | `uint8_t` | Consecutive frames ≤ `t_close` before `BLINK_OCCLUDED` (default `1` @ 60 FPS, `2` @ 120 FPS) |
| `5` | 1 B | `eye_id` | `uint8_t` | Monocular sensor side: `0 = LEFT`, `1 = RIGHT` |
| `6` | 2 B | `d_refractory_ms` | `uint16_t` | Post-blink lockout ms (default `180`) |
| `8` | 2 B | `d_closed_timeout_ms` | `uint16_t` | Prolonged closure rest timeout ms (default `1500`) |
| `10` | 2 B | `v_min_close` | `int16_t` | Min closing velocity magnitude (`0` = disabled) |
| `12` | 2 B | `imu_odr_hz` | `uint16_t` | `0xFFFF` = **Blink-Triggered Pose Only (default)**; `0` = off; or `50 / 100 / 200 / 250 / 500 / 1000` |
| `14` | 1 B | `aperture_stream_hz` | `uint8_t` | `0` = off (default), `30`, or `60` |
| `15` | 1 B | `blink_feature_flags` | `uint8_t` | Bit 0: `EMIT_BLINK_OPEN` (default `1`), Bit 1: `IMU_SHOCK_GATE` (default `1`), Bit 2: `VEL_GATE`, Bits 3–7: reserved |
| `16` | 1 B | `imu_mode_flags` | `uint8_t` | Bit 0: `APPEND_GYRO`, Bit 1: `STREAM_RAW_6AXIS`, Bit 2: `ZUPT_ENABLE` (default `1`) |
| `17` | 1 B | `led_duty_pct` | `uint8_t` | Requested NIR strobe duty (`1..20%`, hardware-clamped per ADR-005) |
| `18` | 2 B | `reserved` | `uint16_t` | `0x0000` |

### 4.6 `EVT_HEALTH_STATUS` (`0x30`) — 20 Bytes (1 Hz Heartbeat)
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
| `14` | 2 B | `health_flags` | `uint16_t` | Bit 0: `CAM_OK`, Bit 1: `IMU_OK`, Bit 2: `LED_WDG_OK`, Bit 3: `ALIGN_WARNING`, Bit 4: `THERMAL_THROTTLE` |
| `16` | 4 B | `reserved` | `uint32_t` | `0` |

---

## 5. Transport Bindings

### 5.1 USB 2.0 Transport (Wired via Module B Inline Splitter)
- **Speed:** USB 2.0 Full-Speed (`12 Mbps`) — zero contention with VITURE Pro 2's USB 2.0 audio/IMU on Port 1 of the hub.
- **VID / PID:** Register an open-source PID via [pid.codes](https://pid.codes/) (`VID 0x1209`, PID TBD; prototype uses Espressif dev PID `0x303A:0x4001`).
- **Interface 0 — Vendor-Specific Bulk (`Class 0xFF`, `SubClass 0xAB`, `Proto 0x01`):**
  - `EP1 IN` (Bulk, 64 B): Pod → Phone (`EVT_BLINK` fits in 1 transfer!)
  - `EP1 OUT` (Bulk, 64 B): Phone → Pod (`CMD_*`)

### 5.2 BLE 5.x GATT Transport (Wireless Mode)
- **Recommended Link Parameters:**
  - PHY: **LE 2M PHY** (fallback LE 1M PHY)
  - ATT MTU: **≥ 247 bytes** (Data Length Extension enabled)
  - Connection Interval: **`7.5 ms` preferred (`7.5–15 ms` range)** via Android `BluetoothGatt.CONNECTION_PRIORITY_HIGH` so `EVT_BLINK` reaches Android fast enough to finish redrawing before the eyelid reopens.
  - Advertising Name: `AndBlink-Pod-XXXX` (last 4 hex chars of MAC)

**Custom 128-Bit Base UUID:** `6e40XXXX-b5a3-4a6e-9d62-416e64426c6b` *(ASCII suffix `AndBlk`)*

| Service / Characteristic | Short ID (`XXXX`) | Properties | Carries |
|---|---|---|---|
| **AndBlink Hardware Service** | `0001` | Primary Service | — |
| **Control & Config (`CTRL`)** | `0002` | `Write`, `Notify` / `Indicate` | `CMD_*` / `RSP_*` / `EVT_HEALTH_STATUS` |
| **Blink + Pose Trigger (`BLINK`)** | `0003` | `Notify` (**Highest Priority**) | `EVT_BLINK` (atomic blink + 3DoF quaternion), `STR_EYE_APERTURE` |
| **Continuous IMU Stream (`IMU`)** | `0004` | `Notify` (Opt-in) | `STR_IMU_QUAT`, `STR_IMU_RAW` |
| **Alignment Preview (`DEBUG`)** | `0005` | `Notify` (Opt-in only) | `STR_DEBUG_EYE_CHUNK` |

> **Congestion Policy (BLE):** If the BLE TX queue approaches capacity, firmware MUST drop oldest `STR_IMU_QUAT` and `STR_EYE_APERTURE` packets first and **NEVER** drop `EVT_BLINK` or `RSP_*` frames.
