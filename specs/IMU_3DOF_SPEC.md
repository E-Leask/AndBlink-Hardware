# 3DoF Head-Tracking Specification (VITURE Pro 2 Onboard IMU + Blink-Sync Snap)

**Version:** 0.3 (Draft — Simplified to Use VITURE Pro 2 Built-In IMU Directly on Android)  
**Scope:** Android-side acquisition of VITURE Pro 2's built-in 3DoF IMU (`VID 0x35CA`), timestamped ring buffering, cross-device clock correlation with Module A's `BLINK_OCCLUDED` events, and closest-integer-pixel screen snapping in `AndBlink`.  
**Companion Specifications:** [`specs/BLINK_DETECTION_SPEC.md`](BLINK_DETECTION_SPEC.md), [`specs/WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md), [`ADR-004`](../docs/decisions/ADR-004-imu-3dof-selection.md)

> **Design History Note:** An earlier specification for integrating a custom IMU (`LSM6DSV16X`/`ICM-45686`) directly on Module A is preserved in git commit [`ffcad27`](https://github.com/E-Leask/AndBlink-Hardware/commit/ffcad27) should non-IMU display glasses ever be targeted.

---

## 1. Functional Goals

1. **Zero custom IMU hardware:** Acquire 3DoF head orientation directly from the **VITURE Pro 2's built-in factory-calibrated IMU** over USB 2.0 (`VID 0x35CA`), via either the direct phone USB-C connection (BLE-Pod mode) or Port 1 of the Module B USB 2.0 Hub (Wired-Splitter mode).
2. **Continuous background pose buffering:** Store incoming VITURE 3DoF quaternions in a lock-free Android ring buffer (`VitureImuRingBuffer`, ~500 ms history) stamped with Android's monotonic clock (`SystemClock.elapsedRealtimeNanos()`).
3. **Cross-device timestamp correlation:** Align Module A's `BLINK_OCCLUDED` timestamp (`t_event_us`) into Android monotonic time using `CMD_TIME_SYNC`, and SLERP-interpolate the exact VITURE 3DoF orientation `q_viture(t_occluded_host_us)` at the moment the eyelid closed.
4. **Closest-integer-pixel snap during the blink:** Convert the relative head rotation to `(ΔoffsetX, ΔoffsetY)`, round to the **closest integer pixel**, update `OffsetStore`, and redraw 1 frame in `OffsetGLRenderer` while the eyelid is occluded.

---

## 2. Canonical Coordinate System (Glasses / OpenGL Frame)

All `ImuPoseSource` implementations on Android **MUST** normalize incoming vendor SDK orientation (VITURE SDK quaternion/Euler output) into the canonical **Right-Handed Glasses Frame** (matching `OffsetGLRenderer` screen coordinates):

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

> **Factory Alignment Benefit:** Because VITURE Pro 2's IMU is rigidly mounted inside the glasses optical chassis at the factory, `VitureImuPoseSource` requires only a fixed static axis-remapping constant from VITURE SDK axes → OpenGL Glasses Frame — **no per-user clip mounting calibration (`q_mount`) is required!**

---

## 3. Android `ImuPoseSource` & VITURE Pro 2 Acquisition

### 3.1 `VitureImuPoseSource` (`VID 0x35CA`, Protocol V2 — Direct USB HID)
- **Hardware Interface:** USB 2.0 HID interface (Interface 0, Interrupt OUT `EP 0x01`, Interrupt IN `EP 0x81`) on VITURE Pro 2 (`VID 0x35CA`, `PID 0x1301`), accessed directly on Android via `android.hardware.usb.host` (`UsbDeviceConnection.claimInterface(iface, true)`) with **zero closed-source binary SDK dependency**:
  - **Frame layout (little-endian, ≤ 64 B):** `u16 preamble (0x0010)`, `u16 msgId`, `u16 payloadLen`, `u16 checksum (byte-sum of payload)`, `payload`.
  - **Enable Fused Pose Stream (`240 Hz`):** Send `msgId = 0x0301` (`IMU_CTRL`), payload `[0x01 (POSE), 0x03 (240 Hz)]` (note: send `POSE` only, not `POSE | RAW`).
  - **Disable on Stop:** Send `msgId = 0x0301`, payload `[0x00 (OFF), 0x00]`.
  - **Incoming Pose Event (`msgId = 0x7308`, 24 B payload):** `u32 reserved`, `u32 tick`, `4× float32 [w, x, y, z]` in Y-up world coordinates.
- **Iteration 0 Phone IMU Fallback (`PhoneSensorImuSource`):** When VITURE Pro 2 USB HID is not attached (e.g., testing in Local Preview), `AndBlink` optionally reads Android's `Sensor.TYPE_GAME_ROTATION_VECTOR` through the exact same `ImuPoseRingBuffer` and `BlinkSync3DoFController`.

### 3.2 `VitureImuRingBuffer` Data Contract
Each incoming VITURE IMU callback appends a lightweight record into a fixed-size circular buffer (e.g., **256 entries** → ~500 ms history @ 500 Hz):

| Field | Type | Description |
|---|---|---|
| `host_timestamp_us` | `Long` (`int64_t`) | `SystemClock.elapsedRealtimeNanos() / 1000L` at USB HID packet receipt |
| `qw, qx, qy, qz` | `Float[4]` | Normalized canonical Glasses-Frame unit quaternion (`qw ≥ 0`) |
| `ang_vel_dps` | `Float` | Instantaneous angular speed `2·acos(|q_cur · q_prev|) / dt` in deg/s (used for shock gating!) |

---

## 4. Cross-Device Timestamp Correlation (`Blink Pod ⇄ VITURE IMU`)

Because Module A (Blink Pod) and VITURE Pro 2 are separate USB (or BLE + USB) devices, they do not share a hardware timer. Android bridges the two clock domains cleanly:

1. **Clock Sync Handshake (`CMD_TIME_SYNC` / `RSP_TIME_SYNC`):**
   - Run on connection and every **30–60 s** (to track crystal skew, typically < 50 ppm = < 3 ms/min).
   - Android sends `t_host_tx_us`, Pod replies with `t_pod_rx_us` and `t_pod_tx_us`, Android records `t_host_rx_us`:
     $$\text{RTT} = (t_{\text{host\_rx}} - t_{\text{host\_tx}}) - (t_{\text{pod\_tx}} - t_{\text{pod\_rx}})$$
     $$\text{clock\_offset\_us} = \frac{(t_{\text{host\_tx}} - t_{\text{pod\_rx}}) + (t_{\text{host\_rx}} - t_{\text{pod\_tx}})}{2}$$
   - Keep a filtered minimum-RTT estimate (`< 1 ms` accuracy over USB, `< 5 ms` over BLE).
2. **Pose Lookup at Blink Occlusion:**
   - When `EVT_BLINK` (`BLINK_OCCLUDED`) arrives carrying `t_event_us`:
     $$t_{\text{occluded\_host\_us}} = \text{unwrap64}(t_{\text{event\_us}}) + \text{clock\_offset\_us}$$
   - Query `VitureImuRingBuffer.sampleAt(t_occluded_host_us)`:
     - If bounded by two samples `[t_0, t_1]`, perform spherical linear interpolation (**SLERP**) at $\alpha = \frac{t - t_0}{t_1 - t_0}$.
     - If `t_occluded_host_us` is slightly newer than the newest sample (e.g., `< 10 ms` ahead due to BLE jitter), use the latest ring-buffer sample.
     - If `VitureImuRingBuffer` is stale (`> 100 ms` since last VITURE IMU packet), skip the snap and flag `IMU_STALE` in telemetry.

---

## 5. Closest-Integer-Pixel Mapping & Shock Gating (`AndBlink`)

Given the interpolated pose $q_{\text{cur}} = q_{\text{viture}}(t_{\text{occluded\_host\_us}})$ and the active reference pose $q_{\text{ref}}$:

1. **Compute Relative Rotation:**
   $$q_{\text{rel}} = q_{\text{ref}}^{-1} \otimes q_{\text{cur}}$$
2. **Android-Side Shock Gate:**
   - Check maximum `ang_vel_dps` in `VitureImuRingBuffer` over `[t_occluded - 40 ms, t_occluded + 10 ms]`.
   - If `max_ang_vel_dps > 250 °/s` (default threshold — wearer physically bumped or adjusted the glasses frame), **suppress the snap** so mechanical bumps don't jump the desktop.
3. **Extract Relative Yaw & Pitch (intrinsic Y-X-Z Euler):**
   $$\text{yaw\_rad} = \operatorname{atan2}(2(w y + x z),\; 1 - 2(x^2 + y^2))$$
   $$\text{pitch\_rad} = \operatorname{asin}(\operatorname{clamp}(2(w x - y z), -1, 1))$$
4. **Convert Angular Movement to Display Pixels:**
   - **VITURE Pro 2 Geometry:** `1920 × 1080` native panel over ~46° diagonal FOV (~40.1° H × ~22.6° V) → default gain **$K_x = K_y = 47.9\;\text{px/deg}$** (or tangent projection $\Delta x_{\text{float}} = f_{\text{px}} \tan(\text{yaw\_rad})$ with $f_{\text{px}} \approx 2630\;\text{px}$, configurable via FOV/gain slider in `AndBlink`).
5. **Snap to Closest Integer Pixel:**
   $$\text{offsetX}_{\text{new}} = \operatorname{round}(\text{baseOffsetX} + \Delta x_{\text{float}})$$
   $$\text{offsetY}_{\text{new}} = \operatorname{round}(\text{baseOffsetY} + \Delta y_{\text{float}})$$
   - Clamp to `OffsetStore` bounds (`±1.25 × virtualW`, `±1.25 × virtualH`).
   - **Deadband Check:** If `|offsetX_new - currentOffsetX| < deadbandPx` and `|offsetY_new - currentOffsetY| < deadbandPx` (default `deadbandPx = 1`, configurable `1..4 px`), skip the redraw.
   - **Atomic 1-Frame Render:** Commit integer `(offsetX_new, offsetY_new)` to `OffsetStore` → `OffsetGLRenderer` draws **one crisp 1:1 native-pixel frame** (zero bilinear sub-pixel blur!) while the eyelid is closed.

---

## 6. Recentering & Drift Handling (Purely on Android)

Because 3DoF state lives in `AndBlink` on Android, recentering requires **zero wire round-trips to Module A**:
- Triggering **Reset / Recenter** (phone floating pad **`0,0`**, keyboard **`Ctrl+Alt+0`**, or controller **`L1 + L3/Start`**) immediately captures the latest VITURE orientation into $q_{\text{ref}}$ (yaw + pitch zeroed while preserving gravity-level roll) and resets `(baseOffsetX, baseOffsetY) = (0, 0)`.
- Any manual nudge or preset recall (`P1`–`P4`) updates `(baseOffsetX, baseOffsetY)` and optionally re-anchors $q_{\text{ref}}$ to the current head pose so manual adjustments and blink-3DoF work together seamlessly.

---

## 7. Verification Targets

| Metric | Target | Measurement Method |
|---|---|---|
| **VITURE IMU Buffer Rate** | ≥ 240 Hz (up to 1000 Hz) | Callback interval histogram from `libglasses` |
| **Clock Sync Error (`USB` / `BLE`)** | ≤ 1 ms (USB) / ≤ 5 ms (BLE) | `CMD_TIME_SYNC` RTT/2 logs over 30 min session |
| **Pixel Rounding Accuracy** | Exact integer (`offsetX % 1 == 0`) | Unit tests on `BlinkSync3DoFMapper` |
| **Closed-Eye Snap Completion Rate** | ≥ 95% of snaps scan out before `BLINK_OPEN` | Compare `glSwapDoneHostUs < blinkOpenHostUs` telemetry |
| **USB Splitter IMU Compatibility** | 100% identical `VID 0x35CA` enumeration via Module B Port 1 | Compare direct USB-C vs. Module B hub throughput & packet drop rate |
