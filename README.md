# AndBlink-Hardware — Monocular Blink Detection & USB-C Splitter for VITURE Pro 2 Display Glasses

**AndBlink-Hardware** is the companion hardware repository to [**AndBlink**](https://github.com/E-Leask/AndBlink) (Android Desktop Mode display-offset compositor for micro-OLED display glasses).

While the Android app shifts and masks the virtual desktop over `#000000` black (turning micro-OLED pixels transparent/off), this hardware adds **Blink-Synchronous 3DoF Screen Positioning** with minimal on-glasses hardware by **reusing the VITURE Pro 2's built-in 3DoF IMU**:

1. **Monocular Eye Viewing & Singular Blink Detection (Module A — ~3–6 g):** Observes one eye in near-infrared (NIR) and emits an ultra-low-latency **`BLINK_OCCLUDED`** trigger (with synchronized timestamp) the instant the wearer's eyelid closes during a natural single blink. **No custom IMU IC is needed on the pod.**
2. **3DoF Head Tracking via VITURE Pro 2 Onboard IMU → Closest Integer-Pixel Snap:** `AndBlink` reads the VITURE Pro 2's factory-calibrated internal IMU (`VID 0x35CA`, USB 2.0 HID) into a rolling timestamped buffer. The instant `BLINK_OCCLUDED` arrives from Module A, Android samples the VITURE 3DoF orientation at `t_occluded`, rounds the resulting screen offset to the **closest integer pixel**, and updates `OffsetGLRenderer` **while the eyelid is still closed**.
3. **Dual-Transport Phone Connectivity (USB-C Inline Splitter + BLE 5.x):**
   - **Primary target (wired):** An inline **USB-C DP Alt Mode + USB 2.0 Splitter (Module B)** connecting `Phone ⇄ AndBlink Splitter ⇄ VITURE Pro 2` over one USB-C cable (passing DP video + VITURE's USB 2.0 IMU/audio untouched on Hub Port 1 while connecting the Blink Pod on Hub Port 2 — zero battery on glasses, ~1–2 ms latency, optional PD charge-through).
   - **Secondary / Day-1 target (wireless):** **Bluetooth Low Energy (BLE 5.x GATT)** sending tiny 28-byte blink packets (~12–20/min) directly to the phone while VITURE Pro 2 plugs normally into the phone's USB-C port for DP video + onboard IMU!

> **History Note:** Earlier drafts exploring multi-blink/wink gestures (`813f60d`) and a custom onboard Pod IMU (`LSM6DSV16X`/`ICM-45686`, `ffcad27`) are preserved in git commit history if ever needed for non-IMU display glasses.

---

## High-Level System Architecture

```mermaid
flowchart LR
    PHONE["Android Phone (AndBlink App)<br/>Correlates BLINK_OCCLUDED + VITURE 3DoF IMU<br/>→ Snaps OffsetStore to Closest Integer Pixel"]

    subgraph SPLITTER["Module B: Inline USB-C Splitter Puck (Wired Mode)"]
        PD["USB-C PD & DP Alt-Mode<br/>Controller + HS Mux/Redriver<br/>(TPS65988 + TUSB1046A / VL105)"]
        HUB["USB 2.0 HS Hub<br/>(USB2512B / FE1.1s)"]
        CHG["Optional USB-C PD<br/>Charge-In (45-65W)"]
        CHG --> PD
    end

    GLASSES["VITURE Pro 2 Glasses<br/>DP Video (1080p@120Hz)<br/>+ Built-In 3DoF IMU & Audio (USB 2.0 VID 0x35CA)"]

    subgraph POD["Module A: Monocular Blink Pod (~3-6 g, No Custom IMU)"]
        CAM["Monocular NIR Eye Camera<br/>HM0360 / OV7251<br/>+ 940 nm Eye-Safe LED"]
        MCU["Compute & Radio MCU<br/>ESP32-S3 (Rev A Proto)<br/>or HX6538 + nRF52840 (Rev C)"]
        CAM --> MCU
    end

    PHONE <-->|"Single USB-C Cable<br/>(DP Alt Mode + USB 2.0 + PD)"| PD
    PD ==>|"DP Alt Mode Lanes + SBU + 5V"| GLASSES
    PD <-->|"USB 2.0 D+/D-"| HUB
    HUB <-->|"Port 1: USB 2.0<br/>(VITURE Onboard IMU 0x35CA)"| GLASSES
    HUB <-->|"Port 2: USB 2.0 + 5V<br/>(Blink Triggers)"| MCU
    MCU -.->|"BLE 5.x GATT<br/>(Tiny 28 B Blink Triggers)"| PHONE
```

---

## Repository Structure

| Document | Purpose |
|---|---|
| [`docs/IC_PROPOSALS.md`](docs/IC_PROPOSALS.md) | Trade-off matrices and IC proposals for Monocular Eye Sensing, Compute/Connectivity MCU, and the USB-C DP Alt Mode Splitter, plus 3 simplified BOM stacks (no custom IMU needed) |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System architecture, Android-side VITURE IMU + Blink correlation pipeline, closed-eye latency budget, and power budgets |
| [`docs/decisions/README.md`](docs/decisions/README.md) | Architecture Decision Records (ADRs) capturing the *why* behind each hardware and protocol choice |
| [`specs/BLINK_DETECTION_SPEC.md`](specs/BLINK_DETECTION_SPEC.md) | Monocular singular-blink occlusion detector (`BLINK_OCCLUDED` / `BLINK_OPEN`), timing budget to beat eyelid reopening, false-snap guardrails, and calibration |
| [`specs/IMU_3DOF_SPEC.md`](specs/IMU_3DOF_SPEC.md) | 3DoF head-tracking specification using **VITURE Pro 2's built-in IMU (`0x35CA`)** on Android, timestamp ring-buffer lookup via `CMD_TIME_SYNC`, and closest-integer-pixel mapping (`round(ΔoffsetX, ΔoffsetY)`) |
| [`specs/WIRE_PROTOCOL_SPEC.md`](specs/WIRE_PROTOCOL_SPEC.md) | Unified binary wire protocol shared across USB (Vendor Bulk) and BLE GATT for the Blink Pod (`EVT_BLINK` = 16 B payload / 28 B frame, `CMD_TIME_SYNC`, calibration & health) |
| [`hardware/README.md`](hardware/README.md) | Interactive KiCad 8/9 schematics, PCBs, and shared symbol/footprint libraries for all 4 hardware options (`Stack 1 Rev A`, `Stack 2 Rev B`, `Stack 3 Rev C`, and `Module B USB-C Splitter`) |

---

## Phased Bring-Up Roadmap

0. **Iteration 0 (Software-Only Prototype — Implemented in `AndBlink`):** Zero custom hardware! Emulate the singular blink trigger with a keyboard press (**`Ctrl+Alt+Space`** / **`Ctrl+Alt+B`**, or bare **`Space`** in Offset-Lock mode, plus an on-screen button) while reading the **VITURE Pro 2's built-in 3DoF IMU** over USB HID (`VID 0x35CA`, Protocol V2 `0x0301` / `0x7308`) — with a **Phone IMU (`TYPE_GAME_ROTATION_VECTOR`)** fallback for Local Preview testing. Validates the entire closest-integer-pixel 3DoF snap experience before ordering any PCBs or cameras!
1. **Phase 0 (Spec & IC Selection):** Lock simplified Blink-Only Pod IC proposals, ADRs, VITURE IMU + blink correlation specs, and wire protocol.
2. **Phase 1 (Rev A — Bench & Clip-On Prototype):** Build **Module A (Monocular Blink Pod)** using a single off-the-shelf dev board (**Seeed XIAO ESP32S3 Sense** + IR-cut removed lens + 940 nm eye-safe LED) connected over **BLE 5.x** while VITURE Pro 2 plugs straight into the phone's USB-C port (supplying DP video + onboard 3DoF IMU!). Validate closed-eye update latency, IEC 62471 NIR safety, and blink-synchronous 3DoF snapping in `AndBlink`.
3. **Phase 2 (Rev B — Custom Blink Pod PCB + Inline USB-C Splitter):** Design a featherweight clip-on Blink Pod PCB and bring up **Module B (Inline USB-C DP Alt Mode + USB 2.0 Splitter)** so VITURE Pro 2 + Blink Pod share one phone USB-C cable with zero battery on the glasses.
4. **Phase 3 (Rev C — Ultra-Low-Power Wireless Option):** Optionally migrate Module A compute to **Himax WiseEye2 (HX6538) + HM0360** (+ nRF52840) for multi-day wireless battery life.
