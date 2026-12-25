# Blink Detection Specification

**Version:** 0.1 (Draft)  
**Scope:** On-device eye viewing, eyelid aperture estimation, blink event classification, calibration, and Android reporting contract for **AndBlink-Hardware**.  
**Companion Protocol:** [`specs/WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md)

---

## 1. Functional Goals

1. **Observe the eye(s) continuously** at ≥ 60 FPS (target 60–120 FPS) using a miniature NIR camera ([ADR-001](../docs/decisions/ADR-001-eye-sensing-modality.md)) under IEC 62471 Exempt Group illumination ([ADR-005](../docs/decisions/ADR-005-nir-eye-safety.md)).
2. **Estimate normalized eyelid aperture** (`0` = fully closed, `1000` = baseline fully open) on every captured frame.
3. **Classify discrete blink events** on-device with low latency and high false-positive immunity, distinguishing natural involuntary blinks from intentional control gestures (double-blink, triple-blink, long blink, and optional left/right winks).
4. **Report structured blink events** (and optional continuous aperture) to the `AndBlink` Android app with microsecond timestamps synchronized to the 3DoF IMU clock.
5. **Preserve privacy:** Raw eye imagery stays strictly on the Sensor Pod MCU during normal operation; low-resolution alignment frames are transmitted only when the user explicitly enters **Alignment / Calibration Mode**.

---

## 2. Eyelid Aperture Metric (`aperture_permille`)

Every processed eye frame produces a normalized scalar per monitored eye (`LEFT`, `RIGHT`):

| Field | Type | Range | Semantics |
|---|---|---|---|
| `aperture_permille` | `uint16_t` | `0..1000` | `0` = fully closed eyelid; `1000` = wearer's calibrated natural open eye. Values slightly above baseline (wide-eyed) clamp to `1000` (or `1200` in raw debug telemetry). |
| `confidence` | `uint8_t` | `0..255` | Estimator confidence (`0` = tracking lost / glasses off; `≥ 160` = reliable tracking). |
| `eye_id` | `uint8_t` | `0, 1, 2` | `0 = LEFT`, `1 = RIGHT`, `2 = BINOCULAR_COMBINED`. |

### 2.1 Recommended On-Device Estimation Pipeline
Designed to run comfortably within `< 8 ms` per frame on an **ESP32-S3** (cropped `96×96` or `128×128` 8-bit grayscale ROI) or `< 2 ms` on **Himax HX6538 (Ethos-U55 NPU)**:
1. **ROI Capture & Exposure Check:** Grab monochrome NIR ROI frame; reject saturated/dark frames (`mean_luma < 15` or `> 245`) as low confidence.
2. **Aperture Estimator (Pluggable Backend):**
   - *Rev A (Lightweight Classical / Tiny-CNN):* Compact quantized INT8 MobileNet/Micro-CNN (~15–40 KB weights) regressing `[aperture, eye_center_x, eye_center_y, confidence]`, OR fallback classical iris/pupil dark-pixel-area + vertical projection ratio for zero-ML bring-up.
3. **Temporal Conditioning:**
   - Apply a minimal-lag 3-sample median spike filter (rejects 1-frame glint/motion artifacts without adding > 1 frame delay) followed by mild exponential smoothing only for display telemetry (the state machine uses the unfiltered/median-filtered aperture for minimum onset lag).

---

## 3. Blink Detection State Machine

To avoid chattering around a single threshold, the detector uses a **dual-threshold Schmitt-trigger hysteresis state machine** with configurable thresholds:

- **Default Close Threshold (`T_close`):** `300` (30% open)
- **Default Open Threshold (`T_open`):** `600` (60% open)
- **Minimum Valid Closure (`D_min_blink`):** `45 ms` (rejects sub-frame noise; human physiological blinks last ~100–350 ms)
- **Natural/Single Blink Max (`D_max_single`):** `400 ms`
- **Long Blink Threshold (`D_long_blink`):** `450 ms` (configurable `350–1200 ms`)
- **Glasses-Off / Rest Timeout (`D_closed_timeout`):** `3000 ms`
- **Multi-Blink Window (`W_multi_blink`):** `420 ms` max inter-blink open interval (between end of blink *N* and start of blink *N+1*)

```mermaid
stateDiagram-v2
    [*] --> TRACKING_LOST
    TRACKING_LOST --> OPEN : confidence >= 160 & aperture >= T_open
    TRACKING_LOST --> CLOSED : confidence >= 160 & aperture <= T_close

    OPEN --> CLOSING : aperture < T_open
    CLOSING --> OPEN : aperture >= T_open (squint / abort)
    CLOSING --> CLOSED : aperture <= T_close [emit BLINK_START]

    CLOSED --> LONG_HOLD : closed_dur >= D_long_blink [emit LONG_BLINK_START]
    CLOSED --> OPENING : aperture > T_close
    OPENING --> CLOSED : aperture <= T_close
    OPENING --> OPEN : aperture >= T_open & closed_dur >= D_min_blink [classify SINGLE / MULTI]

    LONG_HOLD --> RESTING : closed_dur >= D_closed_timeout [emit EYE_CLOSED_TIMEOUT]
    LONG_HOLD --> OPEN : aperture >= T_open [emit LONG_BLINK_END]
    RESTING --> OPEN : aperture >= T_open [resume normal]

    OPEN --> TRACKING_LOST : confidence < 100 for > 250 ms
    CLOSED --> TRACKING_LOST : confidence < 100 for > 250 ms
    LONG_HOLD --> TRACKING_LOST : confidence < 100 for > 250 ms
```

---

## 4. Blink Event Taxonomy

Every emitted `EVT_BLINK` packet ([`WIRE_PROTOCOL_SPEC.md`](WIRE_PROTOCOL_SPEC.md#41-evt_blink-0x10)) carries an `event_type` enum, onset timestamp (`t_onset_us`), duration (`duration_ms`), minimum aperture reached (`min_aperture`), peak closing velocity, and confidence:

| Enum ID | Event Name | Trigger Condition | Primary Use in `AndBlink` |
|---|---|---|---|
| `0x01` | `BLINK_START` | Eye crosses `T_close` downward (emitted immediately if `emit_raw_edges` flag enabled) | Ultra-low-latency telemetry, research logging |
| `0x02` | `SINGLE_BLINK` | Valid closure `45–400 ms` followed by `W_multi_blink` expiry without a 2nd blink (or emitted immediately when multi-blink deferral is disabled) | Blink-rate / ocular fatigue monitoring (never bound to destructive UI actions by default!) |
| `0x03` | `DOUBLE_BLINK` | Two valid blinks (`45–400 ms` each) with open gap `60–420 ms` | **Default intentional trigger** (e.g., toggle "Blink/Hide" desktop off-screen `#000000` transparent) |
| `0x04` | `TRIPLE_BLINK` | Three valid blinks within consecutive `60–420 ms` gaps | Secondary intentional trigger (e.g., **Recenter 3DoF** or reset offset to `0,0`) |
| `0x05` | `LONG_BLINK_START` | Eye remains below `T_close` continuously for `≥ D_long_blink` (default `450 ms`) | Momentary "peek through glasses" / hold-to-hide |
| `0x06` | `LONG_BLINK_END` | Eye reopens (`≥ T_open`) after `LONG_BLINK_START` (reports total `duration_ms`) | Release momentary action or commit long-blink toggle |
| `0x07` | `WINK_LEFT` | *(Binocular mode only)* Left eye closed `180–1200 ms` while right eye maintains `aperture ≥ 700` | Cycle preset left / previous slot |
| `0x08` | `WINK_RIGHT` | *(Binocular mode only)* Right eye closed `180–1200 ms` while left eye maintains `aperture ≥ 700` | Cycle preset right / next slot |
| `0x09` | `EYE_CLOSED_TIMEOUT` | Eye remains closed `≥ 3000 ms` | User resting eyes or glasses placed face-down; suppresses gestures until reopened |
| `0x0A` | `TRACKING_LOST` | Estimator confidence `< 100` for `> 250 ms` | Notify Android HUD; pause blink triggers |
| `0x0B` | `TRACKING_RECOVERED` | Estimator confidence `≥ 160` for `> 150 ms` | Restore normal operation |

### 4.1 Multi-Blink Timing & False-Positive Guardrails
- **Natural blinks happen ~12–20 times per minute** (~every 3–5 seconds). Therefore, `SINGLE_BLINK` must **not** trigger UI actions by default.
- **`DOUBLE_BLINK` and `LONG_BLINK` trade-off:**
  - `DOUBLE_BLINK` requires two crisp closures separated by `60–420 ms`, with an optional **post-gesture cooldown** (`default 600 ms`) to prevent bouncing.
  - Because `DOUBLE_BLINK` is detected at the completion of the 2nd blink, it adds zero wait time if triple-blink is disabled (or adds `W_multi_blink` only when `TRIPLE_BLINK` is explicitly enabled).
  - **IMU Motion Gating (Optional):** Because the IMU shares the MCU clock, firmware can optionally flag or dampen false triggers during extreme head-impact shocks (e.g., adjusting/removing glasses, `|accel| > 2.5 g`).

---

## 5. Calibration & Glasses-Slip Adaptation

### 5.1 Guided User Calibration (`CMD_CALIBRATE_BLINK`)
A 5-second routine triggered from the `AndBlink` phone dashboard (and persisted in Sensor Pod NVM):
1. **Step 1 (2.0 s) — Natural Open Gaze:** Look straight ahead at the glasses display; records open-eye baseline `A_open_raw` (90th percentile).
2. **Step 2 (1.5 s) — Firm Closure:** Close eye(s) comfortably for ~1 s; records closed-eye floor `A_closed_raw` (10th percentile).
3. **Step 3 (1.5 s) — 2 Natural Blinks:** Verifies dynamic range `A_open_raw - A_closed_raw ≥ SNR_min` and computes wearer-specific `T_close` and `T_open`.

### 5.2 Online Drift & Slip Compensation
- Glasses inevitably slip 1–3 mm down the nose over a session.
- While in `OPEN` state with high confidence (`≥ 180`), a slow asymmetric leaky tracker (time constant `τ ≈ 15 s`) gently tracks the 90th-percentile open aperture so gradual lighting or slip shifts never starve the blink detector.
- If the eye shifts near the edge of the sensor ROI, the estimator flags `ALIGN_WARNING` in `EVT_HEALTH_STATUS` so the Android app can prompt a quick adjustment.

---

## 6. Performance & Verification Targets

| Metric | Rev A (Proto) Target | Rev B (Production) Target | Measurement Method |
|---|---|---|---|
| **Sensor Capture Rate** | ≥ 60 FPS | 60–120 FPS | MCU frame-timestamp delta histogram |
| **On-Device Processing Latency** | ≤ 15 ms | ≤ 8 ms | Frame exposure end → `EVT_BLINK` queued |
| **End-to-End Reporting Latency (USB)** | ≤ 20 ms | ≤ 12 ms | Exposure end → Android callback |
| **End-to-End Reporting Latency (BLE)** | ≤ 35 ms | ≤ 25 ms | Exposure end → Android GATT callback |
| **Natural Blink Recall (TPR)** | ≥ 95% | ≥ 98.5% | Ground-truth labeled 60 FPS eye recordings across ≥ 5 lighting conditions |
| **Intentional Double-Blink Precision** | ≥ 95% | ≥ 99% | Guided gesture test + 2-hour passive reading test |
| **Unintended Gesture False Triggers** | < 1.0 / hour | < 0.2 / hour | Passive reading/video session wearing VITURE Pro 2 |
| **Continuous Aperture Stream Rate** | Optional 30 Hz | Optional 30 / 60 Hz | Configurable via `CMD_SET_CONFIG` (default OFF to save bandwidth) |
