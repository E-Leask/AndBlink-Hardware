# ADR-001: Eye Sensing Modality (NIR Camera vs. IR Proximity / Multi-Zone ToF)

- **Status:** Proposed
- **Date:** 2026-12-25
- **Related Docs:** [`IC_PROPOSALS.md`](../IC_PROPOSALS.md), [`BLINK_DETECTION_SPEC.md`](../../specs/BLINK_DETECTION_SPEC.md)

## Context

The core requirement of AndBlink-Hardware is to *"view the eye, observe singular blinks, and trigger an immediate screen-offset update to the closest integer pixel based on 3DoF head movement during the blink"* while mounted on display glasses (initially VITURE Pro 2). Display glasses shift slightly on the wearer's nose bridge during normal use, are worn under changing indoor and outdoor lighting, and must reliably detect **exact eyelid occlusion onset** (not false-trigger on squints, eyebrow raises, or frame slip, which would visibly snap the display while the eye is open).

## Decision

Adopt a **monocular miniature Near-Infrared (NIR) CMOS image sensor** optimized for **singular blink occlusion detection**:
- **Channel Count (Confirmed Baseline):** **Monocular (single eye)** — cuts weight, flex wiring, optical alignment, and compute in half. Because natural blinks are bilateral and the core goal is singular-blink screen updates (not left/right wink gestures), one eye is sufficient. *(Binocular wink & multi-blink gesture concepts remain archived in initial commit `813f60d` for optional future reference.)*
- **Rev A (Bench & Clip-On Prototype):** **GC0308 / OV2640 (IR-cut removed)** or **Himax HM01B0** paired with an 850/940 nm LED + IR-pass filter.
- **Rev B (Target Production):** **Himax HM0360** (640×480 monochrome BSI, ~14 mW @ 60 FPS, 940 nm responsive, compact CSP/module) — or **OmniVision OV7251** (640×480 global shutter, 100–120 FPS) if even faster blink-onset capture (8.3 ms frame period) is needed to maximize closed-eye rendering margin.

## Alternatives Considered

1. **Single-Channel IR Reflective Proximity IC (Vishay VCNL4040 / VCNL36825T):**
   - *Pros:* Ultra-low power (< 1 mW), tiny footprint, < 3 ms latency, trivial I²C readout.
   - *Cons:* Cannot actually "view" the eye; outputs only a 1D reflected-intensity scalar. Highly sensitive to glasses sliding down the nose, cheek/eyelash reflection changes, squinting, and sunlight saturation. Cannot support eyelid aperture calibration or future gaze/wink features.
   - *Verdict:* Rejected as primary sensor; retained only as an optional wake-trigger idea for a future battery-constrained variant.

2. **Multi-Zone Direct Time-of-Flight (ST VL53L5CX / ams TMF8821):**
   - *Pros:* 940 nm Class 1 eye-safe VCSEL, immune to ambient visible light, no lens focus calibration.
   - *Cons:* Coarse spatial grid (4×4 @ 60 Hz or 8×8 @ 15 Hz) cannot resolve fine eyelid margins reliably at 15–25 mm close range, draws 15–40 mW average, and has a larger package (6.4×3.0 mm) than a miniature camera stalk.
   - *Verdict:* Rejected; inferior spatial and temporal precision compared to a 60–120 FPS NIR camera at comparable power.

3. **Electrooculography (EOG) Skin Electrodes (e.g., JINS MEME style):**
   - *Pros:* Non-optical.
   - *Cons:* Requires persistent conductive nose-pad/temple skin contact, degrades with sweat/makeup/hair, and cannot be clipped non-invasively onto VITURE Pro 2 frames.
   - *Verdict:* Rejected.

## Consequences

- **Positive:**
  - Directly satisfies *"view eye"* — enables live alignment preview during setup, continuous eyelid aperture (`0–1000`), high-confidence blink classification, and future gaze/pupil-dilation features without redesigning the optical path.
  - Resilient to glasses slip (algorithm tracks eye ROI dynamically rather than relying on a fixed reflectance baseline).
- **Negative / Mitigations:**
  - Requires a miniature lens + IR bandpass filter + eye-safe NIR LED (mitigated via [ADR-005](ADR-005-nir-eye-safety.md)).
  - Higher compute and power than a 1D proximity IC (mitigated by processing small cropped ROIs, e.g., `96×96` or `128×128` @ 60 FPS on ESP32-S3, and migrating to Himax HX6538 + HM0360 if all-day battery life is required).
