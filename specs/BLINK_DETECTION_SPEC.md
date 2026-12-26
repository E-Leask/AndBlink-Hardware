# Blink Detection Specification (Monocular Singular-Blink Update)

**Version:** 0.2 (Draft — Refined for Monocular Blink-Synchronous 3DoF Screen Updates)  
**Scope:** On-device monocular eye viewing, eyelid aperture estimation, immediate singular-blink occlusion detection (`BLINK_OCCLUDED` / `BLINK_OPEN`), false-snap prevention, and calibration for **AndBlink-Hardware**.  
**Companion Specifications:** [`specs/IMU_3DOF_SPEC.md`](IMU_3DOF_SPEC.md), [`specs/WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md)

> **Design History Note:** An earlier draft describing multi-blink gestures (`DOUBLE_BLINK`, `TRIPLE_BLINK`, `LONG_BLINK`) and binocular left/right winks is preserved in git commit [`813f60d`](https://github.com/E-Leask/AndBlink-Hardware/commit/813f60df9a050399136fcc71006f4d512d953fd2) for potential future extensions. This baseline specification focuses on the core **AndBlink** mechanism: detecting **singular natural blinks** on **one eye** fast enough to snap the virtual display to the closest integer pixel **while the eyelid is closed**.

---

## 1. Functional Goals

0. **Iteration 0 (Software-Only Emulated Blink in `AndBlink`):** Before Module A hardware is built, a keyboard press (**`Ctrl+Alt+Space`** / **`Ctrl+Alt+B`**, bare **`Space`** in Offset-Lock mode, or the phone dashboard **"Emulate Blink (Snap)"** button) injects a synthetic `BLINK_OCCLUDED` event directly into `BlinkSync3DoFController` at `t_host_us` — exercising the exact same VITURE Pro 2 3DoF IMU lookup and closest-integer-pixel snap path that Module A will later trigger automatically.
1. **Observe one eye continuously (monocular)** at ≥ 60 FPS (target **60–120 FPS**) using a miniature NIR camera ([ADR-001](../docs/decisions/ADR-001-eye-sensing-modality.md)) under IEC 62471 Exempt Group illumination ([ADR-005](../docs/decisions/ADR-005-nir-eye-safety.md)).
2. **Detect singular blink occlusion as early as reliably possible** — emitting an immediate **`BLINK_OCCLUDED`** event (carrying its synchronized monotonic timestamp `t_event_us`) the moment the eyelid fully covers the pupil, rather than waiting for the blink to finish. Android correlates `t_event_us` with the VITURE Pro 2's built-in 3DoF IMU ring buffer ([`IMU_3DOF_SPEC.md`](IMU_3DOF_SPEC.md)).
3. **Complete the screen reposition before the eyelid reopens:** A natural human blink lasts ~150–300 ms, with full visual occlusion lasting ~60–150 ms. On-device detection + transport + Android OpenGL ES redraw + VITURE Pro 2 120 Hz scanout must finish well within that closed window (`≤ 35 ms` USB, `≤ 50 ms` BLE).
4. **Prevent false open-eye snaps:** Because moving the screen while the eye is *open* is immediately noticeable and jarring, the detector prioritizes **very high occlusion precision** (rejecting squints, downward gaze, and glasses slip) even if that costs 1 extra confirmation frame (~8–16 ms).
5. **Preserve privacy:** Raw eye imagery stays strictly on the Sensor Pod MCU during normal operation; downsampled alignment thumbnails are sent only when explicitly enabled in **Alignment / Calibration Mode**.

---

## 2. Eyelid Aperture Metric (`aperture_permille`)

Every captured eye frame produces a normalized monocular scalar:

| Field | Type | Range | Semantics |
|---|---|---|---|
| `aperture_permille` | `uint16_t` | `0..1000` | `0` = fully closed eyelid (pupil completely occluded); `1000` = wearer's calibrated natural open eye. |
| `confidence` | `uint8_t` | `0..255` | Estimator confidence (`0` = tracking lost / glasses off; `≥ 160` = reliable tracking). |
| `eye_id` | `uint8_t` | `0` or `1` | Monocular mounting side configured in NVM: `0 = LEFT`, `1 = RIGHT`. |

### 2.1 Recommended On-Device Estimation Pipeline
Designed to run within **≤ 6 ms** per frame on **ESP32-S3** (`96×96` or `128×128` 8-bit NIR ROI) or **≤ 2 ms** on **Himax HX6538 (Ethos-U55 NPU)**:
1. **ROI Capture & Exposure Check:** Grab monochrome NIR ROI; flag blown-out or dark frames (`mean_luma < 15` or `> 245`) as low confidence.
2. **Aperture & Occlusion Classifier:**
   - Quantized INT8 Micro-CNN (~15–40 KB) regressing `[aperture_permille, pupil_visible_prob, confidence]`, OR a lightweight classical dark-pupil/eyelid-edge estimator for Rev A bench bring-up.
   - Using both `aperture_permille` **and** closing velocity (`d(aperture)/dt < -V_min_close`) cleanly separates fast involuntary blinks from slow squints or looking downward!
3. **Zero-Lag Spike Guard:** Confirm occlusion across `N_confirm` consecutive frames (`default = 1` at 60 FPS or `2` at 120 FPS → `8–17 ms`) so single-frame glints never trigger a false open-eye screen snap.

---

## 3. Singular-Blink State Machine

Uses a **Schmitt-trigger hysteresis state machine** with fast occlusion confirmation and a post-blink refractory lockout:

- **Occlusion Threshold (`T_close`):** `220` (default `22%` open — tighter than a generic blink counter so the pupil is genuinely occluded before snapping the screen!)
- **Reopen Threshold (`T_open`):** `600` (default `60%` open)
- **Confirmation Frames (`N_confirm`):** `1` @ 60 FPS / `2` @ 120 FPS (consecutive frames ≤ `T_close`)
- **Refractory Lockout (`D_refractory_ms`):** `180 ms` after `BLINK_OPEN` (prevents double-snapping during fluttery blinks)
- **Rest / Glasses-Off Timeout (`D_closed_timeout_ms`):** `1500 ms` (if eyes remain shut > 1.5 s, emit `EYE_CLOSED_TIMEOUT` and suppress further updates until cleanly reopened)

```mermaid
stateDiagram-v2
    [*] --> TRACKING_LOST
    TRACKING_LOST --> OPEN : confidence >= 160 & aperture >= T_open
    TRACKING_LOST --> RESTING : confidence >= 160 & aperture <= T_close

    OPEN --> CLOSING : aperture < T_open
    CLOSING --> OPEN : aperture >= T_open (squint / gaze down — NO SNAP)
    CLOSING --> OCCLUDED : aperture <= T_close for N_confirm frames\n[IMMEDIATE: emit BLINK_OCCLUDED (t_event_us)]

    OCCLUDED --> OPENING : aperture > T_close
    OCCLUDED --> RESTING : closed_dur >= D_closed_timeout_ms\n[emit EYE_CLOSED_TIMEOUT]

    OPENING --> OCCLUDED : aperture <= T_close
    OPENING --> OPEN : aperture >= T_open\n[emit BLINK_OPEN + dur_ms, start refractory timer]

    RESTING --> OPEN : aperture >= T_open\n[emit BLINK_OPEN, resume tracking]

    OPEN --> TRACKING_LOST : confidence < 100 for > 250 ms
    OCCLUDED --> TRACKING_LOST : confidence < 100 for > 250 ms
    RESTING --> TRACKING_LOST : confidence < 100 for > 250 ms
```

---

## 4. Event Taxonomy (Singular-Blink Baseline)

Every `EVT_BLINK` packet ([`WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md#41-evt_blink-0x10)) carries the blink event metadata and synchronized pod timestamp `t_event_us` (16 B payload / 28 B wire frame):

| Enum ID | Event Name | When Emitted | Action in `AndBlink` Android App |
|---|---|---|---|
| `0x01` | `BLINK_OCCLUDED` | **Immediately** upon `N_confirm` frames `≤ T_close` (with `confidence ≥ 160` and outside refractory window) | **PRIMARY TRIGGER:** Map `t_event_us → t_host`, look up VITURE Pro 2's onboard 3DoF pose `q_viture(t_host)`, round target offset to **closest integer pixel** `(round(offsetX), round(offsetY))`, update `OffsetStore`, and redraw 1 frame while the eyelid is closed |
| `0x02` | `BLINK_OPEN` | When eye reopens `≥ T_open` after `BLINK_OCCLUDED` (carries total `duration_ms` and `min_aperture`) | Telemetry & margin verification (`render_done_us < t_open_host_us`); confirms blink was a normal singular blink (e.g., `60–500 ms`) |
| `0x09` | `EYE_CLOSED_TIMEOUT` | Eye remains continuously occluded `≥ D_closed_timeout_ms` (default `1500 ms`) | Wearer is resting eyes or glasses are off; pause updates until `BLINK_OPEN` |
| `0x0A` | `TRACKING_LOST` | Estimator confidence `< 100` for `> 250 ms` | Show subtle warning on phone dashboard; keep display locked at current integer offset |
| `0x0B` | `TRACKING_RECOVERED` | Estimator confidence `≥ 160` for `> 150 ms` | Resume normal blink-synchronous 3DoF updates |

*(Enum IDs `0x03..0x08` remain reserved for optional future multi-blink/gesture extensions previously drafted in commit `813f60d`.)*

### 4.1 Guardrails Against Visible "Open-Eye" Snaps
Because snapping the screen while the eye is open is far worse than missing one occasional blink (the next natural blink arrives ~3–5 seconds later anyway!):
1. **Precision > Recall bias:** Tune `T_close` conservatively (`~200–250` permille) so downward gaze or squinting never crosses `T_close`.
2. **Closing-Velocity Gate (Optional):** Reject slow eyelid drift (`|vel| < V_min_close`) unless aperture reaches near-zero (`≤ 100`), preventing drowsy drooping lids from firing prematurely.
3. **Android-Side IMU Shock Gate:** Because `AndBlink` already buffers VITURE Pro 2's built-in 3DoF IMU, Android checks angular velocity/jerk in `VitureImuRingBuffer` around `t_occluded_host_us` — if the wearer just bumped or physically adjusted the glasses (`|ω| > ω_shock`), Android suppresses that snap cleanly without needing an IMU on Module A.
4. **Minimum Pixel Delta Deadband (on Android):** Even when `BLINK_OCCLUDED` fires, Android only triggers a GL redraw if the rounded integer offset actually changed (`|newX - curX| ≥ 1 px` or `|newY - curY| ≥ 1 px`, or user-configured deadband e.g. `≥ 2 px`).

---

## 5. Calibration & Glasses-Slip Adaptation

### 5.1 Guided User Calibration (`CMD_CALIBRATE_BLINK`)
A 5-second setup flow triggered from the `AndBlink` phone dashboard (persisted in Sensor Pod NVM):
1. **Step 1 (2.0 s) — Natural Open Gaze:** Look at all four corners of the glasses display (top/bottom/left/right) so downward gaze aperture is measured — ensures `T_close` sits **safely below** the lowest open-eye gaze aperture!
2. **Step 2 (1.5 s) — Closed Eye:** Close eyes naturally for ~1 s; records closed floor `A_closed_raw`.
3. **Step 3 (1.5 s) — 2 Natural Blinks:** Verifies SNR (`A_open_min_gaze - A_closed_raw ≥ SNR_min`) and locks wearer-specific `T_close` and `T_open`.

### 5.2 Online Drift & Slip Compensation
- While in `OPEN` state with high confidence (`≥ 180`), a slow leaky baseline tracker (`τ ≈ 15 s`) adapts to gradual lighting changes and 1–3 mm nose-bridge slip.
- If the eye approaches the ROI boundary, firmware asserts `ALIGN_WARNING` in `EVT_HEALTH_STATUS`.

---

## 6. Performance & Verification Targets

| Metric | Rev A (Proto) Target | Rev B (Production) Target | Measurement Method |
|---|---|---|---|
| **Sensor Capture Rate** | ≥ 60 FPS | 60–120 FPS | MCU frame-timestamp delta histogram |
| **Occlusion-to-Packet Latency (Pod)** | ≤ 18 ms | ≤ 10 ms | True eyelid occlusion → `EVT_BLINK` queued |
| **Occlusion-to-OLED Latency (USB, 120 Hz)** | ≤ 40 ms | ≤ 28 ms | High-speed external camera or photodiode vs. eye video |
| **Occlusion-to-OLED Latency (BLE, 120 Hz)** | ≤ 55 ms | ≤ 42 ms | Verified against `t_open_us` (target ≥ 95% of snaps finish before reopen) |
| **Open-Eye False-Snap Rate (Precision)** | **< 0.5 / hour** | **< 0.1 / hour** | 2-hour active reading/coding/looking-down test on VITURE Pro 2 |
| **Natural Singular Blink Recall (TPR)** | ≥ 90% | ≥ 96% | Ground-truth labeled 60–120 FPS eye recordings (remember: precision beats recall!) |
| **Continuous Aperture Stream Rate** | Optional 30 Hz | Optional 30 / 60 Hz | Debug/calibration only (default OFF) |
