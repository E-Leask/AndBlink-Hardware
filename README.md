# AndBlink-Hardware — Monocular Blink Detection, 3DoF Head Tracking & USB-C Splitter for Display Glasses

**AndBlink-Hardware** is the companion hardware repository to [**AndBlink**](https://github.com/E-Leask/AndBlink) (Android Desktop Mode display-offset compositor for micro-OLED display glasses).

While the Android app shifts and masks the virtual desktop over `#000000` black (turning micro-OLED pixels transparent/off), this hardware module enables **Blink-Synchronous 3DoF Screen Positioning**:

1. **Monocular Eye Viewing & Singular Blink Detection** — Observes one eye in near-infrared (NIR) and emits an ultra-low-latency **blink-occluded trigger** the instant the wearer's eyelid closes during a natural single blink.
2. **3DoF Head Tracking → Closest Integer-Pixel Snap During Blinks** — Continuously tracks 6-axis 3DoF head orientation on-device; the moment a singular blink occludes the eye, `AndBlink` snaps the virtual desktop's `(offsetX, offsetY)` to the **closest integer pixel** matching the accumulated 3DoF head movement — **completing the screen update while the eyelid is closed**. Between blinks the image stays 100% locked at crisp 1:1 native pixels with zero jitter, zero sub-pixel blur, and zero continuous GPU churn.
3. **Dual-Transport Phone Connectivity (USB-C Inline Splitter + BLE 5.x)** —
   - **Primary target (wired):** An inline **USB-C DP Alt Mode + USB 2.0 Splitter** connecting `Phone ⇄ AndBlink Splitter ⇄ VITURE Pro 2` over the single USB-C cable already used by the glasses (zero battery on glasses, ~1–2 ms transport latency, optional PD charge-through).
   - **Secondary / Day-1 target (wireless):** **Bluetooth Low Energy (BLE 5.x GATT)** so the lightweight monocular sensor pod works immediately with *any* phone, glasses, or third-party charging adapter — and with Blink-Triggered Pose Mode, radio traffic drops to tiny bursts on each blink.

> **History Note:** Multi-blink gestures (`DOUBLE_BLINK`, `TRIPLE_BLINK`, `LONG_BLINK`) and binocular wink concepts from the initial draft are preserved in commit [`813f60d`](https://github.com/E-Leask/AndBlink-Hardware/commit/813f60df9a050399136fcc71006f4d512d953fd2) as optional future extensions. The active baseline specification focuses on **monocular singular-blink occlusion detection** driving **blink-synchronous 3DoF integer-pixel updates**.

---

## High-Level System Architecture

```mermaid
flowchart LR
    PHONE["Android Phone\n(AndBlink App)\nSnaps OffsetStore to Closest Integer Pixel\nDuring Closed-Eye Window"]

    subgraph SPLITTER["Module B: Inline USB-C Splitter Puck (Wired Mode)"]
        PD["USB-C PD & DP Alt-Mode\nController + HS Mux/Redriver\n(TPS65988 + TUSB1046A / VL105)"]
        HUB["USB 2.0 HS Hub\n(USB2512B / FE1.1s)"]
        CHG["Optional USB-C PD\nCharge-In (45-65W)"]
        CHG --> PD
    end

    GLASSES["VITURE Pro 2 Glasses\nDP Video (1080p@120Hz)\n+ USB 2.0 (Audio / Native IMU 0x35CA)"]

    subgraph POD["Module A: Monocular Clip-On Sensor Pod (~5-8 g)"]
        CAM["Monocular NIR Eye Camera\nHM0360 / OV7251\n+ 940 nm Eye-Safe LED"]
        IMU["6-Axis 3DoF IMU\nLSM6DSV16X (SFLP)\nor ICM-45686"]
        MCU["Compute & Radio MCU\nESP32-S3 (Rev A Proto)\nor HX6538 + nRF52840 (Rev C)"]
        CAM --> MCU
        IMU --> MCU
    end

    PHONE <==>|"Single USB-C Cable\n(DP Alt Mode + USB 2.0 + PD)"| PD
    PD ==>|"DP Alt Mode Lanes + SBU + 5V"| GLASSES
    PD <-->|"USB 2.0 D+/D-"| HUB
    HUB <-->|"Port 1: USB 2.0"| GLASSES
    HUB <-->|"Port 2: USB 2.0 + 5V"| MCU
    MCU -.->|"BLE 5.x GATT\n(Atomic Blink + 3DoF Pose)"| PHONE
```

---

## Repository Structure

| Document | Purpose |
|---|---|
| [`docs/IC_PROPOSALS.md`](docs/IC_PROPOSALS.md) | Trade-off matrices and IC proposals for Monocular Eye Sensing, Compute/Connectivity MCU, 3DoF IMU, and the USB-C DP Alt Mode Splitter, plus 3 complete reference BOM stacks |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Detailed hardware/firmware/Android system architecture, blink-occlusion latency budget, power budgets, and VITURE Pro 2 integration diagrams |
| [`docs/decisions/README.md`](docs/decisions/README.md) | Architecture Decision Records (ADRs) capturing the *why* behind each major hardware and protocol choice |
| [`specs/BLINK_DETECTION_SPEC.md`](specs/BLINK_DETECTION_SPEC.md) | Monocular singular-blink occlusion detector (`BLINK_OCCLUDED` / `BLINK_OPEN`), timing budget to beat eyelid reopening, false-snap guardrails, and calibration |
| [`specs/IMU_3DOF_SPEC.md`](specs/IMU_3DOF_SPEC.md) | Coordinate frame convention, 3DoF quaternion snapshotting at blink onset, closest-integer-pixel mapping (`round(ΔoffsetX, ΔoffsetY)`), drift/recenter, and VITURE Pro 2 coexistence |
| [`specs/WIRE_PROTOCOL_SPEC.md`](specs/WIRE_PROTOCOL_SPEC.md) | Unified binary wire protocol shared across USB (Vendor Bulk) and BLE GATT, featuring atomic `EVT_BLINK` packets with embedded 3DoF quaternion snapshots |

---

## Phased Bring-Up Roadmap

1. **Phase 0 (Current — Spec & IC Selection):** Lock IC proposals, ADRs, monocular singular-blink + 3DoF integer-pixel snap specs, and binary wire protocol.
2. **Phase 1 (Rev A — Bench & Clip-On Prototype):** Build **Module A (Monocular Sensor Pod)** using off-the-shelf dev hardware (**ESP32-S3** + NIR camera + **LSM6DSV16X** breakout) connected over **BLE 5.x** (or a COTS USB-C hub). Validate closed-eye update latency, IEC 62471 NIR irradiance, and blink-synchronous 3DoF snapping in `AndBlink`.
3. **Phase 2 (Rev B — Custom Sensor Pod PCB + Inline USB-C Splitter):** Design a miniaturized clip-on Sensor Pod PCB and bring up **Module B (Inline USB-C DP Alt Mode + USB 2.0 Splitter)** with controlled-impedance 4/6-layer routing for VITURE Pro 2 single-cable operation (with optional PD charge-through).
4. **Phase 3 (Rev C — Ultra-Low-Power Wireless Option):** Optionally migrate Module A compute to **Himax WiseEye2 (HX6538) + HM0360** (+ nRF52840) for all-day battery life.
