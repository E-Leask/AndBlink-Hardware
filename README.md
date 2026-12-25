# AndBlink-Hardware — Eye-Blink Detection, 3DoF Head Tracking & USB-C Splitter for Display Glasses

**AndBlink-Hardware** is the companion hardware repository to [**AndBlink**](https://github.com/E-Leask/AndBlink) (Android Desktop Mode display-offset compositor for micro-OLED display glasses).

While the Android app shifts and masks the virtual desktop over `#000000` black (turning micro-OLED pixels transparent/off), this hardware module adds:
1. **Eye Viewing & Blink Detection** — Observes the wearer's eye(s) in near-infrared (NIR), detects natural blinks, intentional double-blinks, long blinks/winks, and continuous eyelid aperture, and reports low-latency events to the phone.
2. **3DoF Head Tracking (IMU)** — Provides low-drift, hardware-timestamped 6-axis orientation quaternions (pitch, yaw, roll) synchronized with blink events so AndBlink can stabilize or head-pan the virtual desktop across any display glasses.
3. **Dual-Transport Phone Connectivity (USB-C Inline Splitter + BLE 5.x)** —
   - **Primary target (wired):** An inline **USB-C DP Alt Mode + USB 2.0 Splitter** connecting `Phone ⇄ AndBlink Splitter ⇄ VITURE Pro 2` over the single USB-C cable already used by the glasses (zero battery on glasses, ~1–2 ms latency, optional PD charge-through).
   - **Secondary / Day-1 target (wireless):** **Bluetooth Low Energy (BLE 5.x GATT)** so the lightweight glasses sensor pod works immediately with *any* phone, glasses, or third-party charging adapter without waiting on high-speed DP Alt Mode PCB bring-up.

---

## High-Level System Architecture

```mermaid
flowchart LR
    PHONE["Android Phone\n(AndBlink App)\nUSB-C DP Alt Mode + USB 2.0 / BLE 5.x"]

    subgraph SPLITTER["Module B: Inline USB-C Splitter Puck (Wired Mode)"]
        PD["USB-C PD & DP Alt-Mode\nController + HS Mux/Redriver\n(TPS65988 + TUSB1046A / VL105)"]
        HUB["USB 2.0 HS Hub\n(USB2512B / FE1.1s)"]
        CHG["Optional USB-C PD\nCharge-In (45-65W)"]
        CHG --> PD
    end

    GLASSES["VITURE Pro 2 Glasses\nDP Video (1080p@120Hz)\n+ USB 2.0 (Audio / Native IMU 0x35CA)"]

    subgraph POD["Module A: Clip-On Glasses Sensor Pod (~5-10 g)"]
        CAM["NIR Eye Sensor\nHM0360 / OV7251\n+ 940 nm Eye-Safe LED"]
        IMU["6-Axis 3DoF IMU\nLSM6DSV16X (SFLP)\nor ICM-45686"]
        MCU["Compute & Radio MCU\nESP32-S3 (Rev A Proto)\nor HX6538 + nRF52840 (Rev B)"]
        CAM --> MCU
        IMU --> MCU
    end

    PHONE <==>|"Single USB-C Cable\n(DP Alt Mode + USB 2.0 + PD)"| PD
    PD ==>|"DP Alt Mode Lanes + SBU + 5V"| GLASSES
    PD <-->|"USB 2.0 D+/D-"| HUB
    HUB <-->|"Port 1: USB 2.0"| GLASSES
    HUB <-->|"Port 2: USB 2.0 + 5V"| MCU
    MCU -.->|"BLE 5.x GATT Fallback\n(Direct to Phone)"| PHONE
```

---

## Repository Structure

| Document | Purpose |
|---|---|
| [`docs/IC_PROPOSALS.md`](docs/IC_PROPOSALS.md) | Trade-off matrices and IC proposals for Eye Sensing, Compute/Connectivity MCU, 3DoF IMU, and the USB-C DP Alt Mode Splitter, plus 3 complete reference BOM stacks |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Detailed hardware/firmware/Android system architecture, power budgets, mechanical split (Pod vs. Splitter), and VITURE Pro 2 integration diagrams |
| [`docs/decisions/README.md`](docs/decisions/README.md) | Architecture Decision Records (ADRs) capturing the *why* behind each major hardware and protocol choice |
| [`specs/BLINK_DETECTION_SPEC.md`](specs/BLINK_DETECTION_SPEC.md) | Functional & algorithmic specification for eye viewing, blink state machine, event taxonomy (single/double/long blink, wink, aperture), calibration, and latency/accuracy targets |
| [`specs/IMU_3DOF_SPEC.md`](specs/IMU_3DOF_SPEC.md) | Coordinate frame convention, 3DoF quaternion & raw sample specification, drift/recenter/calibration behavior, sampling rates, and VITURE Pro 2 native IMU coexistence |
| [`specs/WIRE_PROTOCOL_SPEC.md`](specs/WIRE_PROTOCOL_SPEC.md) | Unified binary wire protocol shared across USB (HID / Vendor Bulk / CDC-ACM) and BLE GATT, including packet layouts, CRC-16, clock sync, and host commands |

---

## Phased Bring-Up Roadmap

1. **Phase 0 (Current — Spec & IC Selection):** Lock IC proposals, ADRs, blink/IMU data specs, and binary wire protocol (shared contract with the `AndBlink` Android repo).
2. **Phase 1 (Rev A — Bench & Clip-On Prototype):** Build **Module A (Sensor Pod)** using off-the-shelf dev hardware (**ESP32-S3** + NIR camera + **LSM6DSV16X** breakout) connected to the phone over **BLE 5.x** (or a COTS USB-C hub). Validate blink detection accuracy, IEC 62471 NIR irradiance, and 3DoF streaming in `AndBlink`.
3. **Phase 2 (Rev B — Custom Sensor Pod PCB + Inline USB-C Splitter):** Design a miniaturized flex/rigid-flex clip-on Sensor Pod PCB and bring up **Module B (Inline USB-C DP Alt Mode + USB 2.0 Splitter)** with controlled-impedance 4/6-layer routing for VITURE Pro 2 single-cable operation (with optional PD charge-through).
4. **Phase 3 (Rev C — Ultra-Low-Power Production Option):** Optionally migrate Module A compute to **Himax WiseEye2 (HX6538) + HM0360** (+ nRF52840/nRF54L15) for sub-15 mW all-day wireless battery life.
