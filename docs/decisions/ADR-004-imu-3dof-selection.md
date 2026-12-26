# ADR-004: 3DoF Head Tracking via VITURE Pro 2 Built-In IMU (No Custom Pod IMU)

- **Status:** Proposed (Supersedes Onboard IMU Proposal in commit `ffcad27`)
- **Date:** 2026-12-26
- **Related Docs:** [`IC_PROPOSALS.md`](../IC_PROPOSALS.md), [`IMU_3DOF_SPEC.md`](../../specs/IMU_3DOF_SPEC.md), [`ARCHITECTURE.md`](../ARCHITECTURE.md)

## Context

Our primary display-glasses target — the **VITURE Pro 2** — already includes a factory-calibrated **6-axis IMU + magnetometer** rigidly integrated into the glasses frame and exposed to Android over USB 2.0 HID (`VID 0x35CA`, via the official VITURE XR Glasses SDK / `libglasses`) at up to 1000 Hz.

Earlier drafts (commits `813f60d` and `ffcad27`) proposed integrating a separate 6-axis IMU (`LSM6DSV16X` or `ICM-45686`) onto Module A (the Blink Sensor Pod). Re-evaluating the hardware complexity against the VITURE Pro 2 target shows that duplicating an IMU on the clip-on pod adds unnecessary BOM cost, firmware complexity (SFLP/ZUPT bias tracking), and mechanical rigidity/mounting-angle calibration constraints.

## Decision

1. **Remove the dedicated IMU IC from Module A (Blink Sensor Pod):**
   - Module A becomes a pure, ultra-lightweight **Monocular Blink Sensor Pod** (NIR camera + eye-safe 940 nm LED + Compute/Radio MCU).
   - Eliminates IMU BOM cost, SPI/I²C routing, sensor-fusion firmware, gyro-bias NVM management, and PCB-to-glasses mounting alignment (`q_mount`).
2. **Use the VITURE Pro 2 Built-In IMU (`VID 0x35CA`) Directly on Android:**
   - `AndBlink` reads VITURE Pro 2's continuous 3DoF orientation stream over USB 2.0 via the VITURE Android SDK (or community `0x35CA` HID driver) into a short timestamped ring buffer (`VitureImuRingBuffer`, ~500 ms history).
   - When Module A emits `EVT_BLINK` (`BLINK_OCCLUDED`) with its synchronized timestamp `t_event_us`, Android maps `t_event_us` into host monotonic time via `CMD_TIME_SYNC`, samples/SLERPs the VITURE 3DoF orientation at that exact instant, and snaps `(offsetX, offsetY)` to the **closest integer pixel** while the eyelid is closed.
3. **Require Non-Destructive USB 2.0 Passthrough in Module B (Inline Splitter):**
   - Port 1 of the Module B USB 2.0 Hub (`USB2512B`) MUST transparently pass VITURE Pro 2's `D+/D-` channel (`VID 0x35CA`) to Android so VITURE's built-in IMU works identically in both BLE-Pod mode and Wired-Splitter mode.
4. **Preserve Future Hardware Abstraction on Android:**
   - Android consumes 3DoF pose behind a clean `ImuPoseSource` interface (`VitureImuPoseSource` first), keeping the option to plug in other glasses SDKs (e.g., XREAL/Rokid) or revisit an external pod IMU (archived in commit `ffcad27`) only if non-IMU display glasses are ever targeted.

## Alternatives Considered

1. **Dedicated Onboard `LSM6DSV16X` / `ICM-45686` on Module A** *(archived in commit `ffcad27`)*:
   - *Pros:* Glasses-agnostic; atomic hardware-synced quaternion inside `EVT_BLINK`.
   - *Cons:* Duplicates hardware already built into VITURE Pro 2; requires rigid temple mounting, factory/user mounting-angle (`q_mount`) calibration, gyro-bias/ZUPT firmware, and extra PCB area/cost.
   - *Verdict:* Deferred/superseded to simplify Rev A and Rev B hardware.

2. **CEVA / Hillcrest `BNO086` on Module A:**
   - *Verdict:* Rejected for the same duplication, size, power, and cost reasons.

## Consequences

- **Positive:**
  - **Simpler, lighter Module A (~3–6 g):** Only eye sensing + MCU + optional battery/USB. No rigid IMU alignment requirement on the clip-on mount.
  - **Factory-aligned optics-to-IMU geometry:** VITURE's internal IMU is rigidly coupled to the micro-OLED chassis at the factory — zero `q_mount` calibration needed.
  - **Smaller, faster blink packets:** `EVT_BLINK` drops from 24 B to 16 B payload (28 B total wire frame), cutting wire/BLE overhead further.
  - **Day-1 BLE prototype works immediately:** Phone connects to VITURE Pro 2 over USB-C (for DP video + VITURE IMU) and to Module A over BLE 5.x (for `EVT_BLINK` only) — zero custom USB-C splitter needed to validate the full blink-synchronous 3DoF experience!
- **Negative / Mitigations:**
  - **Two separate clock domains** (VITURE USB IMU vs. Module A blink clock). *Mitigation:* Periodic lightweight `CMD_TIME_SYNC` aligns Module A's `timestamp_us` to Android monotonic time within `< 1 ms` (USB) / `< 5 ms` (BLE), allowing exact timestamp lookup in `VitureImuRingBuffer`.
  - **Tied to glasses with an accessible onboard IMU** (e.g., VITURE Pro 2). *Mitigation:* Matches the stated primary use case; onboard IMU specs (`LSM6DSV16X`/`ICM-45686`) remain preserved in commit `ffcad27` if ever needed later.

## Field Observations & Watch Items

- **2026-12-26 (Third-Party Dongle USB 2.0 Drop):** Bench testing confirmed that third-party USB-C video dongles can deliver working DP Alt Mode display output to VITURE Pro 2 while failing to pass USB 2.0 (`D+/D-`), silently blocking access to VITURE's onboard IMU (`VID 0x35CA`).
  - **Tracking Decision:** Leave the software-only Iteration 0 driver unchanged and keep watching this constraint. As long as users connect directly (BLE Blink Pod mode) or via a verified USB-2.0-preserving splitter (Module B, [ADR-003](ADR-003-usbc-dp-alt-mode-splitter.md)), VITURE's onboard IMU remains ideal. If compatibility with generic video-only third-party dongles becomes a hard requirement later, revisit adding `LSM6DSV16X` back onto Module A (see commit `ffcad27`).
