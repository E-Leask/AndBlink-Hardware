# 3DoF Head-Tracking IMU Specification

**Version:** 0.1 (Draft)  
**Scope:** Coordinate frame conventions, orientation quaternion & raw IMU data contracts, sampling rates, drift/recenter behavior, timestamp synchronization, and VITURE Pro 2 coexistence for **AndBlink-Hardware**.  
**Companion Protocol:** [`specs/WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md)

---

## 1. Functional Goals

1. Deliver low-latency, low-drift **3DoF head orientation** (pitch, yaw, roll as a unit quaternion) from the Sensor Pod to the `AndBlink` Android app.
2. Share an exact **hardware microsecond clock (`timestamp_us`)** with blink events so head motion and eye blinks are temporally aligned.
3. Operate identically across **USB 2.0 (wired splitter)** and **BLE 5.x (wireless)** and across **any display glasses** (VITURE Pro 2 and beyond).
4. Remain **immune to magnetic distortion** from glasses temple speakers, magnetic pogo cables, and indoor wiring by defaulting to 6-axis **Game Rotation Vector** fusion.

---

## 2. Canonical Coordinate System (Glasses / OpenGL Frame)

All orientation quaternions and calibrated raw vectors reported over the wire **MUST** be transformed by firmware into the canonical **Right-Handed Glasses Frame** (matching Android OpenGL ES / `OffsetGLRenderer` screen coordinates):

```
                +Y (Up — top of wearer's head)
                 │
                 │
                 └────── +X (Right — wearer's right temple)
                ╱
               ╱
             +Z (Backward — out of the screen toward the wearer's eyes;
                 forward viewing direction is -Z)
```

### 2.1 Right-Hand Rotation Sign Convention
| Axis | Positive Rotation (Right-Hand Rule) | Physical Head Motion | Screen Shift Effect (World-Locked Virtual Desktop) |
|---|---|---|---|
| **+X (Pitch)** | Looking **UP** (chin rises) | Head pitches upward | Virtual desktop shifts **DOWN (`+offsetY` px)** on glasses |
| **+Y (Yaw)** | Looking **LEFT** (turning head counter-clockwise from above) | Head yaws left | Virtual desktop shifts **RIGHT (`+offsetX` px)** on glasses |
| **+Z (Roll)** | Tilting head **LEFT** (left ear toward left shoulder) | Head rolls counter-clockwise | Virtual desktop rotates **CLOCKWISE** (optional roll support) |

### 2.2 PCB-to-Glasses Mounting Transform
Because the Sensor Pod PCB may be mounted on either the **left** or **right** temple at an arbitrary angle, firmware stores a mounting quaternion `q_mount` (defaulting to the mechanical CAD alignment and refinable via `CMD_CALIBRATE_IMU`):

$$q_{\text{glasses}} = q_{\text{sensor}} \otimes q_{\text{mount}}$$

The Android app **never** needs to know how the PCB is rotated inside the glasses pod.

---

## 3. Orientation & Raw Data Formats

### 3.1 Primary Output: 6-Axis Unit Quaternion (`STR_IMU_QUAT`)
- **Mathematical form:** Hamilton unit quaternion $q = (w, x, y, z)$ representing the rotation from the **Reference World Frame** (gravity-aligned `+Y` up, yaw zeroed at startup or last `CMD_RECENTER_3DOF`) to the **Glasses Frame**.
- **Hemisphere Canonicalization:** Firmware MUST enforce $w \ge 0$ (if $w < 0$, negate $(w, x, y, z)$) before quantization so quaternion interpolation and jitter checks have no sign-flip discontinuities.
- **Wire Quantization (`Q1.15` signed 16-bit integer):**
  - Each component $(w, x, y, z)$ is encoded as `int16_t` in `[-32767, +32767]`:
    $$q_{\text{int16}} = \text{round}(\text{clamp}(q_f, -1.0, +1.0) \times 32767)$$
  - Decoding on Android:
    $$q_f = \frac{q_{\text{int16}}}{32767.0}, \quad q_{\text{norm}} = \frac{q_f}{\|q_f\|}$$
  - **Precision:** `1 / 32767 ≈ 0.0000305` → angular resolution `≈ 0.0035°` (far below 1 pixel on a 1080p ~46° FOV display, which is `~0.02°/px`!), while halving packet size from 16 bytes to **8 bytes per sample**.
- **Optional Angular Velocity Attachment:** To enable Android-side motion prediction (compensating 1-frame ~8–16 ms GPU/BLE pipeline latency), firmware may optionally append `gx, gy, gz` (`int16_t`, scale `0.0625 dps/LSB`, range `±2048 dps`).

### 3.2 Optional Output: Raw 6-Axis IMU (`STR_IMU_RAW`)
Used for factory calibration, sensor-fusion tuning, or host-side VQF/EKF experimentation:

| Field | Type | Full-Scale Range | Scale Factor (LSB) |
|---|---|---|---|
| `accel_x, y, z` | `int16_t[3]` | `±4 g` (configurable `±2/±4/±8/±16 g`) | `0.122 mg/LSB` (`4 / 32768 g`) |
| `gyro_x, y, z` | `int16_t[3]` | `±2000 dps` (configurable `±500/±1000/±2000 dps`) | `61.035 mdps/LSB` (`2000 / 32768 dps`) |
| `temp_c_x100` | `int16_t` | `-40.00 °C .. +85.00 °C` | `0.01 °C/LSB` |

### 3.3 IMU Quality & Status Flags (`uint8_t imu_flags`)
| Bit | Mask | Meaning |
|---|---|---|
| 0 | `0x01` | `STATIONARY` — Head is detected still (ZUPT active) |
| 1 | `0x02` | `BIAS_CONVERGED` — Gyroscope zero-rate bias calibration has converged |
| 2 | `0x04` | `RECENTER_EPOCH` — Toggles each time `CMD_RECENTER_3DOF` executes (lets host flush interpolation buffers cleanly) |
| 3 | `0x08` | `MAG_FUSED` — `0` = 6-axis Game Rotation Vector (default); `1` = 9-axis magnetometer-assisted |
| 4 | `0x10` | `SATURATED` — Accel or gyro hit full-scale rail during this sample |
| 5 | `0x20` | `GYRO_APPENDED` — `STR_IMU_QUAT` payload includes `(gx, gy, gz)` for host prediction |
| 6–7 | `0xC0` | Reserved (`0`) |

---

## 4. Sampling Rates, Batching & Latency Budgets

| Transport | Default IMU ODR | Configurable ODRs | Samples per Packet | Packet Rate | Target Transport Latency |
|---|---|---|---|---|---|
| **USB 2.0 (Wired Splitter)** | **250 Hz** | `100, 250, 500, 1000 Hz` | `1` (at ≤ 250 Hz) or `2–4` (at 500–1000 Hz) | 100–250 pkt/s | **≤ 2 ms** |
| **BLE 5.x (2M PHY, 7.5–15 ms CI)** | **100 Hz** | `50, 100, 200 Hz` | `1–2` (packed in single 244 B GATT Notify) | 50–100 pkt/s | **≤ 15 ms** |

### 4.1 Sensor-Specific Configuration (`LSM6DSV16X`)
- Internal Accel & Gyro ODR: `480 Hz` (or `960 Hz`), Full Scale: `±4 g` / `±2000 dps`.
- **SFLP (Sensor Fusion Low Power):** Enabled (`SFLP_GAME_EN = 1`) at `240 Hz` or `480 Hz` into Smart FIFO (tag `0x13` Game Rotation Vector + tag `0x16` Gyro Bias).
- MCU reconstructs scalar $w = \sqrt{\max(0, 1 - x^2 - y^2 - z^2)}$ from the 3 half-precision float components, applies `q_mount` and `q_recenter`, quantizes to `Q1.15`, and stamps with hardware timer `t_us` captured on the IMU `INT1/INT2` data-ready edge!

---

## 5. Calibration, Drift Management & Recentering

### 5.1 Gyro Bias & Drift Targets
- **Initial Startup Calibration:** On boot, if stationary for `1.5 s`, sample gyro bias and store RAM offset; otherwise load last NVM temperature-binned bias (`bias(T)`).
- **Continuous Runtime ZUPT / SFLP Bias Tracking:** Whenever angular rate norm `< 0.8 dps` and accel variance `< 0.015 g` for `≥ 1.0 s`, update running gyro bias smoothly (and enable LSM6DSV16X internal SFLP bias estimation).
- **Drift Target (6-Axis, No Magnetometer):**
  - Pitch & Roll static error: **≤ 0.5°** (gravity-referenced — zero long-term drift).
  - Yaw drift after 60 s thermal warm-up: **≤ 1.5° / minute** (target **≤ 0.5° / minute** with `LSM6DSV16X` / `ICM-45686` + ZUPT).

### 5.2 Zero-Latency Recentering (`CMD_RECENTER_3DOF`)
When the user triggers **Recenter** (hotkey `Ctrl+Alt+0`, phone pad `0,0`, or configured triple-blink):
- Firmware captures the current yaw-only (or full pitch+yaw) reference quaternion $q_{\text{ref}}$ and emits all subsequent orientations relative to it:
  $$q_{\text{out}} = q_{\text{ref}}^{-1} \otimes q_{\text{glasses}}$$
  *(Default recenter mode: **Yaw + Pitch recenter while preserving gravity-level Roll** so the virtual horizon never tilts awkwardly if the user recenters with a slight head tilt!)*
- Toggles `RECENTER_EPOCH` bit (`0x04`) in `imu_flags` on the very next packet.

---

## 6. Timestamp Synchronization

- Both `EVT_BLINK` and `STR_IMU_QUAT` carry `uint32_t timestamp_us` from the **same 1 MHz hardware monotonic timer** on the Sensor Pod MCU (wraps every `4294.967 s` ≈ `71.58 min`; Android unwraps to 64-bit monotonic nanoseconds).
- On connect (and every 60 s thereafter), Android sends `CMD_TIME_SYNC` (`t_host_tx_us`), Pod immediately replies `RSP_TIME_SYNC` (`t_host_tx_us`, `t_pod_rx_us`, `t_pod_tx_us`), and Android records `t_host_rx_us` to compute NTP-style clock offset and RTT (`< 1 ms` error on USB, `< 5 ms` on BLE).

---

## 7. Mapping 3DoF to `AndBlink` (`OffsetGLRenderer`)

For reference integration with `AndBlink`'s existing `InputCoordinateMapper` and `OffsetStore`:
- **VITURE Pro 2 Optical Geometry:** `1920 × 1080` native panel over ~46° diagonal FOV (~40.1° horizontal × ~22.6° vertical FOV) → **`~47.9 px / deg`** (configurable per glasses model in Android).
- **Direct 2D Pixel-Offset Head Tracking (Zero-Warp Phase 1):**
  - Extract relative `yaw_deg` and `pitch_deg` from `q_out`:
    $$\Delta \text{offsetX} = +\text{yaw\_deg} \times K_{\text{px/deg}}, \quad \Delta \text{offsetY} = +\text{pitch\_deg} \times K_{\text{px/deg}}$$
  - Supports three Android viewing modes:
    1. **Body-Locked (Off):** Static `OffsetStore` offsets (current `AndBlink` behavior).
    2. **Smooth-Follow (Anti-Jolt):** Low-pass damped head follow with configurable deadzone so small micro-movements stay rock-steady while big head turns smoothly bring edges into view.
    3. **3DoF Pinned (World-Locked):** Full 1:1 head-locked panning (plus optional 3D perspective quad projection in `OffsetGLRenderer` using the full quaternion $q_{\text{out}}$ including roll!).

---

## 8. Coexistence with VITURE Pro 2 Built-In IMU (`VID 0x35CA`)

| Capability | AndBlink Pod IMU (`LSM6DSV16X`) | VITURE Pro 2 Native IMU (`0x35CA`) |
|---|---|---|
| Works over BLE (wireless)? | **Yes** | No (USB-C wired only) |
| Works on other glasses brands? | **Yes** | No (VITURE SDK only) |
| Hardware-synced with blink `t_us`? | **Yes** | No (separate USB clock domain) |
| Zero extra weight on glasses? | +0.5 g (already on Pod PCB) | Built-in |
| Preserved through Module B Splitter? | Yes (USB Hub Port 2) | **Yes (USB Hub Port 1 — untouched)** |

**Policy:** `AndBlink` defaults to **AndBlink Pod IMU** whenever the Sensor Pod is connected, with an optional developer setting to switch to **VITURE Native IMU** when tethered over USB.
