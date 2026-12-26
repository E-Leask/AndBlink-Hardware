# ADR-004: 3DoF Head-Tracking IMU Selection & VITURE Pro 2 Coexistence

- **Status:** Proposed
- **Date:** 2026-12-25
- **Related Docs:** [`IC_PROPOSALS.md`](../IC_PROPOSALS.md), [`IMU_3DOF_SPEC.md`](../../specs/IMU_3DOF_SPEC.md)

## Context

AndBlink-Hardware tracks **3DoF head orientation** (pitch, yaw, roll) so that **during each singular blink**, `AndBlink` updates the virtual desktop's screen location `(offsetX, offsetY)` to the **closest integer pixel** matching the wearer's head movement since the reference pose. Although VITURE Pro 2 includes an internal 6-axis IMU + magnetometer (`VID 0x35CA`), relying exclusively on VITURE's proprietary IMU would break hardware portability across other glasses, fail in wireless BLE mode, and prevent atomic hardware-synchronized pose snapshotting at the exact microsecond of eyelid occlusion (`t_occluded_us`).

## Decision

1. **Include a dedicated 6-axis IMU on Module A (Sensor Pod), rigidly mounted to the glasses temple:**
   - **Primary IC:** **STMicroelectronics LSM6DSV16X** — tiny (2.5×3.0 mm), ~0.65 mA active, low noise, strong thermal stability, and features **on-chip SFLP (Sensor Fusion Low Power)** that outputs 6-axis Game Rotation Vector quaternions, gravity vector, and dynamic gyro-bias estimates directly from FIFO while still exposing raw accel/gyro up to 7.68 kHz if custom host-side fusion (VQF/EKF) is desired later.
   - **High-Precision Alternative (Pin-Compatible Layout Option):** **TDK InvenSense ICM-45686** (*BalancedGyro™*, lowest raw yaw drift) if Rev B firmware moves to host-side VQF/Madgwick fusion on the MCU.
2. **Use 6-Axis Game Rotation Vector (No Magnetometer) as the Primary 3DoF Mode:**
   - Magnetometers mounted on display glasses suffer severe hard/soft-iron distortion from the glasses' temple speakers, VITURE's magnetic pogo connector, and indoor steel/electronics. 6-axis fusion completely avoids magnetic yaw jumping, paired with fast one-action recentering (via keyboard hotkey, phone pad, or blink gesture).
3. **Preserve VITURE Pro 2 Native IMU Passthrough:**
   - Because Module B forwards USB 2.0 `D+/D-` cleanly to the glasses, the Android app may optionally choose between **AndBlink Pod IMU** (default, synced with blinks) and **VITURE Native IMU** (`VID 0x35CA`) in software settings.

## Alternatives Considered

1. **CEVA / Hillcrest BNO086 (9-Axis Fusion SiP):**
   - *Pros:* Turnkey 1 kHz VR quaternions out of the box.
   - *Cons:* 2.5× larger PCB footprint, 5–10× higher power draw (3–10 mA), 3× unit cost (~$9–12), black-box fusion firmware.
   - *Verdict:* Acceptable for a quick Phase 1 breadboard benchmark, not chosen as the target PCB IC.

2. **Bosch BMI270:**
   - *Pros:* Low cost and power.
   - *Cons:* Higher filter phase delay and faster yaw drift accumulation compared to LSM6DSV16X and ICM-45686.
   - *Verdict:* Rejected for AR 3DoF head tracking.

3. **No Onboard IMU (Use VITURE Pro 2 Built-In IMU Only):**
   - *Pros:* Saves ~$3.50 and 1 chip.
   - *Cons:* Locks AndBlink-Hardware strictly to VITURE Pro 2 + wired USB; breaks 3DoF in BLE mode and on non-VITURE glasses; loses hardware clock synchronization between IMU pose and blink timestamps.
   - *Verdict:* Rejected.

## Consequences

- **Positive:**
  - Low-power (< 2.5 mW), MCU-offloaded 6-axis quaternions out of the box via LSM6DSV16X SFLP.
  - Zero magnetic jitter near VITURE's magnetic pogo connector and speakers.
  - Identical 3DoF behavior across both USB and BLE transports and across any brand of display glasses.
- **Negative / Mitigations:**
  - Without a magnetometer, slow yaw drift (~0.5–3°/min depending on calibration) will accumulate over long sessions.
  - *Mitigation:* Run stationary auto-zero gyro bias calibration (built into LSM6DSV16X SFLP + firmware ZUPT), thermally stabilize on startup, and expose a zero-latency **Recenter 3DoF** command in [`specs/WIRE_PROTOCOL_SPEC.md`](../../specs/WIRE_PROTOCOL_SPEC.md) (triggerable by hotkey, phone button, or configured blink gesture).
