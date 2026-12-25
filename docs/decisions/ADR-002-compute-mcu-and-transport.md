# ADR-002: Compute MCU & Dual-Transport Strategy (USB 2.0 + BLE 5.x)

- **Status:** Proposed
- **Date:** 2026-12-25
- **Related Docs:** [`IC_PROPOSALS.md`](../IC_PROPOSALS.md), [`WIRE_PROTOCOL_SPEC.md`](../../specs/WIRE_PROTOCOL_SPEC.md)

## Context

The Sensor Pod must run real-time eye-blink detection (< 15 ms per frame), sample and timestamp the 3DoF IMU (100–500 Hz), and send data to the Android phone. Two transport options are requested:
1. **Wired USB 2.0** over the same USB-C cable as the VITURE Pro 2 display glasses (via an inline splitter).
2. **Bluetooth Low Energy (BLE)** if viable.

## Decision

1. **Support BOTH USB 2.0 and BLE 5.x via one unified binary wire protocol** (defined in [`specs/WIRE_PROTOCOL_SPEC.md`](../../specs/WIRE_PROTOCOL_SPEC.md)).
   - **BLE 5.x is viable** for blink events (7.5–15 ms latency) and 100–200 Hz 3DoF quaternion streaming (using BLE 5.0 2M PHY + DLE up to 244 B). It enables zero-cable prototyping and works immediately with VITURE Pro 2 + any existing charging adapter.
   - **USB 2.0 is preferred for wired daily use** because it eliminates any battery/charging on the glasses, cuts latency to 1–2 ms, and supports 250–1000 Hz 3DoF streaming.
2. **Adopt a phased MCU strategy:**
   - **Phase 1 (Rev A — Prototype) & Phase 2 (Rev B — Wired Single-Cable):** **Espressif ESP32-S3** — single-chip solution with native 8-bit DVP camera interface, SIMD vector extensions (`ESP-NN`), native **USB 2.0 FS OTG**, **BLE 5.0**, and **Wi-Fi** (invaluable during development to stream a live eye-camera preview over HTTP/MJPEG for lens aiming and dataset capture!).
   - **Phase 3 (Rev C — Optional Ultra-Low-Power Wireless):** **Himax WiseEye2 (HX6538)** (Cortex-M55 + Ethos-U55 microNPU, ~1.2–15 mW active vision) paired over SPI with **Nordic nRF52840** (BLE 5.3 + USB 2.0 FS) for 15–20 hour wireless runtime on a tiny 150 mAh LiPo.

## Alternatives Considered

1. **Nordic nRF5340 as Rev A MCU:**
   - *Pros:* Superb BLE 5.3 + native USB 2.0 FS + ultra-low power.
   - *Cons:* No native DVP or MIPI camera peripheral (forces SPI/QSPI camera hacks with tight bandwidth ceilings) and no Wi-Fi debug camera stream.
   - *Verdict:* Better suited as a companion radio/USB bridge alongside `HX6538`, or if the sensing modality were non-imaging (VCNL4040).

2. **STM32H7 / STM32N6 (Wired-Only):**
   - *Pros:* Native DCMI / MIPI CSI-2 (can drive 120 FPS OV7251) + USB 2.0 HS.
   - *Cons:* No integrated BLE — blocks wireless testing until the custom USB-C DP Alt Mode splitter PCB is working.
   - *Verdict:* Deferred unless 120 FPS global-shutter OV7251 proves necessary beyond 60 FPS HM0360.

3. **Raw Eye Video Streaming to Phone (Offload Vision to Android):**
   - *Pros:* Tiny MCU firmware, phone has huge GPU/NPU.
   - *Cons:* Impossible over BLE (60 FPS grayscale requires > 4–15 Mbps); consumes USB 2.0 bandwidth alongside VITURE audio/IMU; adds phone CPU/battery drain and privacy concerns (raw eye video leaving the pod).
   - *Verdict:* Rejected for runtime operation. All blink inference runs **on-device on the Sensor Pod**; raw/downsampled eye frames are transmitted **only** when explicitly enabled in **Calibration / Alignment Debug Mode**.

## Consequences

- **Positive:**
  - Rev A can be prototyped in days using a ~$14 Seeed XIAO ESP32S3 Sense + LSM6DSV16X breakout over BLE while Module B (USB-C splitter) is still in PCB design.
  - Privacy by design: no raw eye imagery leaves the pod during normal use.
  - Identical Android parser works for both BLE and USB transports.
- **Negative / Mitigations:**
  - ESP32-S3 draws ~300–500 mW active with camera + BLE (only ~1.5–2 hrs on a 200 mAh LiPo). *Mitigation:* Totally acceptable for wired USB-bus-powered operation and Rev A bench validation; Phase 3 migration path to `HX6538 + nRF52840` solves all-day battery life without changing the wire protocol.
