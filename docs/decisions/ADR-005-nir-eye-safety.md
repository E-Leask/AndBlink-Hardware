# ADR-005: Near-Infrared (NIR) Illumination & IEC 62471 Photobiological Eye Safety

- **Status:** Proposed (Mandatory Safety Gate — Must Be Verified Before Human Wearing)
- **Date:** 2026-12-25
- **Related Docs:** [`IC_PROPOSALS.md`](../IC_PROPOSALS.md), [`BLINK_DETECTION_SPEC.md`](../../specs/BLINK_DETECTION_SPEC.md)

## Context

Viewing the eye at close range (10–25 mm from the cornea) inside dark/shaded display glasses requires active Near-Infrared (NIR) illumination. Because 850 nm and 940 nm light are invisible (or nearly invisible), the human blink/aversion reflex does **not** protect the wearer from over-exposure. Prolonged chronic exposure to excessive NIR irradiance risks corneal/lens heating (cataractogenesis) and retinal thermal injury.

## Decision

Every hardware revision that illuminates the eye **must** be engineered to remain strictly within **IEC 62471 Exempt Group** limits under **both normal operation and single-fault firmware failure** (e.g., MCU hang with GPIO stuck high):

1. **Wavelength & Package Choice:**
   - Prefer **940 nm wide-angle incoherent LEDs** (e.g., [**ams OSRAM SFH 4043**](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4043), 0402 CHIPLED, 140° flat-top beam angle — maximizes apparent source size and avoids retinal hot spots) over lasers/VCSELs (which trigger IEC 60825-1 Class 1 rules) or narrow-lens LEDs (such as 20° lensed 1206 emitters).
   - **850 nm wide-angle LEDs** (e.g., [**ams OSRAM SFH 4053**](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4053), 0402 CHIPLED, 140° beam angle) are permitted for Rev A prototyping if sensor QE requires it, subject to the same strict hardware irradiance ceiling.
2. **Design Irradiance Ceiling (With ≥ 4× Safety Margin):**
   - IEC 62471 / ICNIRP chronic (> 1000 s) limits: Corneal `E_IR ≤ 10 mW/cm²`, worst-case retinal thermal guidance `≤ 4 mW/cm²`.
   - **AndBlink-Hardware Design Target:** Maintain time-averaged corneal irradiance at minimum wearing distance (10 mm) strictly **≤ 1.0 mW/cm²** (≥ 4× below retinal thermal limit, ≥ 10× below corneal limit), and peak worst-case continuous-fault irradiance **≤ 2.5 mW/cm²**.
3. **Mandatory Hardware-Enforced Safety Controls (Never Firmware-Only):**
   - **Fixed Hardware Current Limit:** Series current-limiting resistor or constant-current LED driver sets hard maximum LED current so that even at **100% DC duty cycle (stuck-on fault)**, corneal irradiance at 10 mm remains safely below 2.5 mW/cm² (typically `I_LED_max ≤ 3–8 mA` for a single wide-angle 0402/0603 NIR LED at 15–20 mm, verified radiometrically per exact LED part & geometry).
   - **Exposure-Synced Pulsed Strobe:** Drive the LED only during the camera sensor's active exposure window (e.g., 1–3 ms per 16.6 ms frame at 60 FPS → 6–18% duty cycle), cutting average corneal irradiance and power draw by 5–15×.
   - **Hardware Duty-Cycle Watchdog / AC-Coupled Gate (Rev B):** Insert a simple RC high-pass + monostable / comparator cutoff on the LED enable pin so a stuck-HIGH MCU GPIO automatically turns off the NIR LED within < 10 ms.
4. **Bench Verification Gate:**
   - Before any human wearing of Rev A or Rev B hardware, verify LED current on a bench oscilloscope (normal + forced stuck-HIGH fault) and confirm optical power at 10 mm using an optical power meter (or calibrated photodiode + datasheet radiant-intensity geometry calculation).

## Consequences

- **Positive:**
  - Eliminates single-point firmware failure risk to the wearer's eyes.
  - Wide-angle 940 nm strobed illumination gives clean, glare-free eye images with zero distracting red glow and negligible heat (< 5 mW average LED power).
- **Negative / Mitigations:**
  - Lower LED brightness requires higher-sensitivity BSI sensors (like **HM0360** or **OV7251**) and a matching **940 nm bandpass filter** to keep SNR high without cranking LED power. This reinforces [ADR-001](ADR-001-eye-sensing-modality.md).
