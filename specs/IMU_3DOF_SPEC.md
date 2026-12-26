# 3DoF Head-Tracking IMU Specification (Blink-Synchronous Integer-Pixel Snap)

**Version:** 0.2 (Draft — Refined for Blink-Synchronous Closest-Integer-Pixel Updates)  
**Scope:** Coordinate frame conventions, atomic 3DoF quaternion snapshotting at blink occlusion, closest-integer-pixel mapping to `AndBlink`, drift/recenter behavior, and VITURE Pro 2 coexistence.  
**Companion Specifications:** [`specs/BLINK_DETECTION_SPEC.md`](BLINK_DETECTION_SPEC.md), [`specs/WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md)

---

## 1. Functional Goals

1. Continuously maintain an accurate, low-drift **6-axis 3DoF head orientation** on the Sensor Pod (`LSM6DSV16X` on-chip SFLP at 240–480 Hz).
2. **Primary Mode — Blink-Synchronous Integer-Pixel Snap:** At the exact microsecond a singular blink occludes the eye (`t_occluded_us`), snapshot the latest 3DoF quaternion `q(t_occluded)` and embed it atomically inside `EVT_BLINK` (`BLINK_OCCLUDED`) so `AndBlink` snaps the virtual desktop to the **closest integer pixel `(round(offsetX), round(offsetY))`** before the eyelid reopens.
3. **Optional Secondary Mode — Continuous 3DoF Stream:** Also support continuous quaternion streaming (`STR_IMU_QUAT` @ 50–1000 Hz) for testing, smooth-follow experiments, or diagnostics.
4. Remain **immune to magnetic distortion** from glasses temple speakers, VITURE's magnetic pogo connector, and indoor wiring by defaulting to 6-axis **Game Rotation Vector** fusion.

---

## 2. Canonical Coordinate System (Glasses / OpenGL Frame)

All orientation quaternions and calibrated raw vectors reported over the wire **MUST** be transformed by firmware into the canonical **Right-Handed Glasses Frame** (matching Android OpenGL ES / `OffsetGLRenderer` coordinates):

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
| Axis | Positive Rotation (Right-Hand Rule) | Physical Head Motion | Screen Snap Effect (World-Anchored Desktop) |
|---|---|---|---|
| **+X (Pitch)** | Looking **UP** (chin rises) | Head pitches upward | Virtual desktop snaps **DOWN (`+offsetY` px)** |
| **+Y (Yaw)** | Looking **LEFT** (CCW from above) | Head yaws left | Virtual desktop snaps **RIGHT (`+offsetX` px)** |
| **+Z (Roll)** | Tilting head **LEFT** (left ear down) | Head rolls CCW | Roll ignored in 2D integer-pixel snap mode (reserved for optional 3D quad mode) |

### 2.2 PCB-to-Glasses Mounting Transform
Because the monocular Sensor Pod may clip onto either the **left** or **right** temple at a non-zero mounting angle, firmware stores a mounting quaternion `q_mount` in NVM (configured by factory CAD default and refinable via `CMD_CALIBRATE_IMU`):

$$q_{\text{glasses}} = q_{\text{sensor}} \otimes q_{\text{mount}}$$

---

## 3. Orientation & Raw Data Formats

### 3.1 Unit Quaternion Representation (`Q1.15`, 8 Bytes)
Used identically inside **both** atomic `EVT_BLINK` (`0x10`) pose snapshots and optional continuous `STR_IMU_QUAT` (`0x20`) packets:
- **Mathematical form:** Hamilton unit quaternion $q = (w, x, y, z)$ from the **Reference Frame** (gravity-aligned `+Y` up, yaw/pitch zeroed at startup or last `CMD_RECENTER_3DOF`) to the **Glasses Frame**.
- **Hemisphere Canonicalization:** Firmware MUST enforce $w \ge 0$ before quantization.
- **Wire Quantization (`Q1.15` signed 16-bit integer):**
  $$q_{\text{int16}} = \text{round}(\text{clamp}(q_f, -1.0, +1.0) \times 32767)$$
  $$q_f = \frac{q_{\text{int16}}}{32767.0}, \quad q_{\text{norm}} = \frac{q_f}{\|q_f\|}$$
- **Angular Resolution:** `≈ 0.0035°` — over 5× finer than a single VITURE Pro 2 pixel (`~0.021°/px`), guaranteeing exact integer-pixel rounding with zero quantization error.

### 3.2 Optional Raw 6-Axis IMU (`STR_IMU_RAW`, `0x21`)
Used for calibration, logging, or host-side fusion experiments:

| Field | Type | Full-Scale Range | Scale Factor (LSB) |
|---|---|---|---|
| `accel_x, y, z` | `int16_t[3]` | `±4 g` | `0.122 mg/LSB` |
| `gyro_x, y, z` | `int16_t[3]` | `±2000 dps` | `61.035 mdps/LSB` |
| `temp_c_x100` | `int16_t` | `-40.00 °C .. +85.00 °C` | `0.01 °C/LSB` |

### 3.3 IMU Quality & Status Flags (`uint8_t imu_flags`)
| Bit | Mask | Meaning |
|---|---|---|
| 0 | `0x01` | `STATIONARY` — Head is detected still (ZUPT active) |
| 1 | `0x02` | `BIAS_CONVERGED` — Gyroscope zero-rate bias calibration has converged |
| 2 | `0x04` | `RECENTER_EPOCH` — Toggles each time `CMD_RECENTER_3DOF` executes |
| 3 | `0x08` | `MAG_FUSED` — `0` = 6-axis Game Rotation Vector (default); `1` = 9-axis |
| 4 | `0x10` | `SATURATED` — Accel or gyro clipped full-scale rail |
| 5 | `0x20` | `GYRO_APPENDED` — `STR_IMU_QUAT` payload includes `(gx, gy, gz)` |
| 6–7 | `0xC0` | Reserved (`0`) |

---

## 4. Blink-Synchronous Closest-Integer-Pixel Mapping (`AndBlink`)

When `AndBlink` receives `EVT_BLINK` (`event_type = BLINK_OCCLUDED`) containing `q_out = (qw, qx, qy, qz)`:

1. **Extract Head Yaw & Pitch (in degrees) from `q_out`** (intrinsic Y-X-Z Euler decomposition so yaw and pitch remain well-behaved across normal viewing angles):
   $$\text{yaw\_rad} = \operatorname{atan2}(2(w y + x z),\; 1 - 2(x^2 + y^2))$$
   $$\text{pitch\_rad} = \operatorname{asin}(\operatorname{clamp}(2(w x - y z), -1, 1))$$
2. **Convert Angular Movement to Display Pixels:**
   - **VITURE Pro 2 Geometry:** `1920 × 1080` native panel over ~46° diagonal FOV (~40.1° H × ~22.6° V) → default gain **$K_x = K_y = 47.9\;\text{px/deg}$** (user-configurable per glasses model or via FOV slider in `AndBlink`).
   - Optionally use tangent projection for large angles: $\Delta x_{\text{float}} = f_{\text{px}} \cdot \tan(\text{yaw\_rad})$, where $f_{\text{px}} = \frac{1920 / 2}{\tan(20.05^\circ)} \approx 2630\;\text{px}$ (linear at small angles, geometrically accurate across wide virtual canvases).
3. **Snap to Closest Integer Pixel:**
   $$\text{offsetX}_{\text{new}} = \operatorname{round}(\text{baseOffsetX} + \Delta x_{\text{float}})$$
   $$\text{offsetY}_{\text{new}} = \operatorname{round}(\text{baseOffsetY} + \Delta y_{\text{float}})$$
   - Clamp to `OffsetStore` bounds (`±1.25 × virtualW`, `±1.25 × virtualH`).
   - **Deadband Check:** If `|offsetX_new - currentOffsetX| < deadbandPx` and `|offsetY_new - currentOffsetY| < deadbandPx` (default `deadbandPx = 1`, configurable `1..4 px`), skip the redraw.
   - **Atomic 1-Frame Render:** Commit integer `(offsetX_new, offsetY_new)` to `OffsetStore` → `OffsetGLRenderer` draws **one crisp 1:1 native-pixel frame** (zero bilinear sub-pixel blur!) while the eyelid is closed.

### 4.1 Why Integer-Pixel Snapping Matters for `AndBlink`
- Micro-OLED text on 1080p birdbath glasses looks dramatically sharper at exact integer `(offsetX, offsetY)` shifts (`scale = 1.0`) because every virtual desktop pixel lands 1:1 on a physical OLED subpixel triad with zero OpenGL linear interpolation blur.
- Updating strictly on `BLINK_OCCLUDED` keeps `InputCoordinateMapper` and `OffsetGLRenderer` completely still between blinks, eliminating cursor/click drift while pointing and keeping Android GPU usage near 0% idle.

---

## 5. Operating Modes & Transport Rates

| IMU Reporting Mode (`imu_odr_hz` in `CMD_SET_CONFIG`) | Internal IMU Fusion Rate | Wire Packets Sent | Best Use Case |
|---|---|---|---|
| **Blink-Triggered Pose Only (`0xFFFF`, Default)** | 240–480 Hz (`LSM6DSV16X` SFLP) | **Only embedded inside `EVT_BLINK`** (~12–20 pkt/min) + 1 Hz health | **Primary AndBlink mode** — lowest power, minimal BLE radio traffic, zero continuous jitter |
| **Continuous BLE (`50 / 100 / 200 Hz`)** | 240–480 Hz | Batched `STR_IMU_QUAT` (1–2 samples/pkt) + `EVT_BLINK` | Diagnostics, smooth-follow comparison, calibration UI |
| **Continuous USB (`100 / 250 / 500 / 1000 Hz`)** | 480–960 Hz | `STR_IMU_QUAT` (1–4 samples/pkt) + `EVT_BLINK` | Wired low-latency continuous 3DoF experiments |
| **Off (`0`)** | Powered down | None (blink detection only) | Static offset mode without 3DoF |

---

## 6. Calibration, Drift Management & Recentering

### 6.1 Gyro Bias & Drift Targets
- **Startup Calibration:** On boot, if stationary for `1.5 s`, sample gyro bias; otherwise load NVM temperature-binned bias `bias(T)`.
- **Continuous ZUPT + SFLP Bias Tracking:** Whenever angular rate `< 0.8 dps` and accel variance `< 0.015 g` for `≥ 1.0 s`, smoothly update running gyro bias (and enable `LSM6DSV16X` SFLP internal gyro-bias estimation).
- **Drift Targets (6-Axis, No Magnetometer):**
  - Pitch & Roll static error: **≤ 0.5°** (gravity-referenced — zero long-term drift).
  - Yaw drift after 60 s thermal warm-up: **≤ 1.5° / min** (target **≤ 0.5° / min**).
  - *Note:* In Blink-Synchronous mode, tiny slow yaw drift between blinks can be trivially reset at any time via `CMD_RECENTER_3DOF` (phone floating pad `0,0`, keyboard `Ctrl+Alt+0`, or optional drift-bleed anchor).

### 6.2 Recentering (`CMD_RECENTER_3DOF`)
- Captures current yaw+pitch reference $q_{\text{ref}}$ (preserving gravity-level roll by default) so subsequent `q_out = conj(q_ref) * q_glasses` resets to `(1, 0, 0, 0)` at the wearer's current comfortable head pose.
- Toggles `RECENTER_EPOCH` (`0x04`) in `imu_flags`.

---

## 7. Timestamp Synchronization & VITURE Pro 2 Coexistence

- **Unified Clock:** Both `EVT_BLINK` (`t_event_us`) and IMU samples share the same 1 MHz hardware monotonic timer on the Pod MCU (`CMD_TIME_SYNC` computes host clock offset to `< 1 ms` USB / `< 5 ms` BLE).
- **VITURE Pro 2 Native IMU (`VID 0x35CA`):** Preserved completely untouched on Port 1 of the Module B USB 2.0 hub. `AndBlink` defaults to the Pod's `LSM6DSV16X` (works over BLE, works on any glasses, atomically snapshotted at `t_occluded_us`), with an optional setting to read VITURE's native IMU when tethered over USB.
