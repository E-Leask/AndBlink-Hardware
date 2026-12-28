# System Architecture — AndBlink-Hardware

**Companion Specifications:**
- [`docs/IC_PROPOSALS.md`](IC_PROPOSALS.md) — IC selection & simplified BOM stacks (Blink Pod + USB-C Splitter)
- [`specs/BLINK_DETECTION_SPEC.md`](../specs/BLINK_DETECTION_SPEC.md) — Monocular singular-blink occlusion contract
- [`specs/IMU_3DOF_SPEC.md`](../specs/IMU_3DOF_SPEC.md) — VITURE Pro 2 onboard 3DoF IMU + closest-integer-pixel snap contract
- [`specs/WIRE_PROTOCOL_SPEC.md`](../specs/WIRE_PROTOCOL_SPEC.md) — Binary USB + BLE Blink Pod packet contract

---

## 1. Core Concept: Blink-Synchronous 3DoF Using VITURE Pro 2's Built-In IMU

Continuous 3DoF head-tracking on micro-OLED display glasses suffers from sub-pixel text shimmering, motion-to-photon swim, and high continuous GPU churn. **AndBlink** solves this with minimal custom hardware by pairing a featherweight **Monocular Blink Pod** with the **3DoF IMU already built into the VITURE Pro 2**:

1. **Between blinks (Eyes Open):** `AndBlink` on Android continuously buffers the VITURE Pro 2's factory-calibrated 3DoF orientation (`VID 0x35CA` over USB 2.0) in a lightweight ~500 ms timestamped ring buffer (`VitureImuRingBuffer`), while the virtual desktop stays **100% locked at exact integer pixel coordinates `(offsetX, offsetY)`** (`OffsetGLRenderer` stays idle in `RENDERMODE_WHEN_DIRTY`).
2. **At blink occlusion (`BLINK_OCCLUDED`):** The instant Module A's monocular NIR camera detects the eyelid closing past `T_close`, the MCU immediately sends a compact 28-byte **`EVT_BLINK` (`BLINK_OCCLUDED`)** packet stamped with its monotonic clock `t_event_us`.
3. **Cross-device pose lookup & snap during the closed-eye window (~60–150 ms full occlusion):** Android maps `t_event_us` to host monotonic time via `CMD_TIME_SYNC` (`t_host = t_event_us + clock_offset_us`), looks up (or SLERPs) `q_viture(t_host)` from `VitureImuRingBuffer`, **rounds the target offset to the closest integer pixel** (`round(targetX)`, `round(targetY)`), updates `OffsetStore`, and scans out a single updated OpenGL ES frame to the VITURE Pro 2 **before the eyelid reopens**.
4. **On eyelid reopening (`BLINK_OPEN`):** The wearer opens their eye to a razor-sharp, 1:1 native-pixel virtual desktop seamlessly repositioned to match their head movement — with zero custom IMU on the clip-on pod and zero mounting-angle calibration!

---

## 2. Two-Module Physical Partitioning

1. **Module A — Monocular Blink Pod (~3–6 g, clipped to one glasses temple):**
   - Houses **only** the **monocular NIR eye camera + 940 nm eye-safe LED** and **Compute/Radio MCU** (plus optional tiny LiPo for BLE-only mode).
   - Because there is **no custom IMU on Module A**, the mechanical clip does not need rigid gyro coupling or PCB-to-glasses angle calibration (`q_mount`) — only stable optical framing of one eye!
   - Connects downward via a thin 4-wire flexible cable (`5V`, `GND`, `USB D+`, `USB D-`, ~2.5 mm OD) **OR** operates completely untethered over **BLE 5.x**.
2. **Module B — Inline USB-C DP Alt Mode Splitter Puck (~15–25 g, sits near phone or along cable):**
   - Connects `Phone USB-C ⇄ Splitter ⇄ VITURE Pro 2 USB-C` (plus optional `PD Charge-In` USB-C port).
   - Passes 4-lane DP Alt Mode video + SBU AUX straight to the glasses while fanning out USB 2.0 (`D+/D-`) via a 2-port hub to **Port 1 (VITURE Pro 2 onboard IMU/audio `0x35CA`)** and **Port 2 (Module A Blink Pod)**.

---

## 3. End-to-End Hardware & Software Data Flow

```mermaid
flowchart TB
    subgraph POD["Module A: Monocular Blink Pod (~3-6 g, No Custom IMU)"]
        direction TB
        LED["940 nm NIR LED<br/>+ HW Current Limit & Watchdog<br/>(IEC 62471 Exempt)"]
        CAM["Monocular Eye Camera<br/>(HM0360 / OV7251 / GC0308)<br/>60-120 FPS ROI"]
        FW_BLINK["Singular Blink Occlusion Detector<br/>(ROI → Aperture → Hysteresis<br/>Immediate BLINK_OCCLUDED + BLINK_OPEN)"]
        FRAMER["Unified Binary Framer<br/>(28 B EVT_BLINK + CMD_TIME_SYNC, CRC-16)"]
        USB_DEV["USB 2.0 FS Device<br/>(Vendor Bulk)"]
        BLE_DEV["BLE 5.x GATT Server<br/>(2M PHY, 7.5 ms CI)"]

        LED -.->|"Exposure-Synced Strobe"| CAM
        CAM --> FW_BLINK --> FRAMER
        FRAMER --> USB_DEV
        FRAMER --> BLE_DEV
    end

    subgraph SPLITTER["Module B: Inline USB-C Splitter Puck (Wired Mode)"]
        direction TB
        UFP["USB-C UFP (To Phone)"]
        CHG_IN["USB-C PD Charge-In<br/>(Optional 45-65W)"]
        PD_CTRL["PD & DP Alt Mode Controller<br/>(TI TPS65988)"]
        MUX["DP 1.4 Crossbar Redriver<br/>(TI TUSB1046A-DCI)"]
        USB_HUB["2-Port USB 2.0 HS Hub<br/>(Microchip USB2512B)"]
        DFP_GLASS["USB-C DFP (To VITURE Pro 2)"]
        DFP_POD["Micro-USB-C / JST Port<br/>(To Module A Pod)"]

        UFP <-->|"CC1/CC2 + VBUS"| PD_CTRL
        CHG_IN -->|"5-20V PD Sink"| PD_CTRL
        UFP <-->|"TX1/RX1/TX2/RX2 + SBU"| MUX
        PD_CTRL -->|"I2C Mux Control<br/>+ Orientation"| MUX
        MUX ==>|"DP Alt Mode Video"| DFP_GLASS
        PD_CTRL -->|"5V VBUS (Protected)"| DFP_GLASS
        PD_CTRL -->|"5V VBUS (500 mA Limit)"| DFP_POD
        UFP <-->|"USB 2.0 D+/D-"| USB_HUB
        USB_HUB <-->|"Port 1 D+/D-<br/>(Preserves VITURE IMU)"| DFP_GLASS
        USB_HUB <-->|"Port 2 D+/D-"| DFP_POD
    end

    subgraph VITURE["VITURE Pro 2 Display Glasses"]
        OLED["Dual Sony Micro-OLED<br/>1920x1080 @ 120Hz (8.3 ms/frame)<br/>(Pure Black = Transparent)"]
        V_IMU["Built-In Factory-Calibrated 3DoF IMU<br/>+ Audio & Tint (USB 2.0 VID 0x35CA)"]
    end

    subgraph ANDROID["Android Phone — AndBlink App"]
        VIT_SRC["VitureImuPoseSource (VID 0x35CA)<br/>Timestamped Ring Buffer (~500 ms)"]
        TRANSPORT["BlinkHardwareTransport<br/>(USB Bulk or BLE 5.x GATT)"]
        SYNC["Clock Sync & Parser<br/>(t_host = t_event_us + offset)"]
        SNAP["Blink-Sync 3DoF Snap Controller<br/>Lookup q_viture(t_host) → Shock Check<br/>→ round(offsetX, offsetY) to Closest Int Px"]
        STORE["OffsetStore → OffsetGLRenderer<br/>(Single-Frame Integer-Pixel Redraw)"]

        V_IMU -->|"USB 2.0 HID (Direct or Hub Port 1)"| VIT_SRC
        TRANSPORT --> SYNC
        SYNC -->|"BLINK_OCCLUDED (t_host)"| SNAP
        VIT_SRC -->|"SLERP q_viture(t_host)"| SNAP
        SNAP -->|"Integer (offsetX, offsetY)"| STORE
    end

    USB_DEV <-->|"4-Wire Flexible Cable"| DFP_POD
    DFP_GLASS ==>|"DP Video"| OLED
    DFP_GLASS <-->|"USB 2.0"| V_IMU
    UFP <-->|"Phone USB-C Port"| TRANSPORT
    BLE_DEV -.->|"Wireless Mode<br/>(Day-1 Rev A)"| TRANSPORT
    STORE ==>|"Android Display G<br/>(DP Alt Mode)"| UFP
```

---

## 4. Closed-Eye Update Sequence & Latency Budget

To reposition the screen **invisibly during a natural single blink**, the entire pipeline from eyelid occlusion to micro-OLED panel scanout must complete inside the natural full-occlusion window (typically **60–150 ms** for a physiological 150–300 ms blink):

```mermaid
sequenceDiagram
    participant Eye as Wearer's Eye
    participant Pod as Blink Pod (Module A)
    participant Viture as VITURE Pro 2 IMU (0x35CA)
    participant App as AndBlink (Android GL)
    participant OLED as VITURE Pro 2 (120 Hz)

    loop Continuous Background Buffering (No Screen Redraw)
        Viture-->>App: USB HID 3DoF Pose q_viture(t_host) → RingBuffer
    end

    Note over Eye,OLED: Head turns +2.4 deg left while eye is open.<br/>RingBuffer records pose while glasses display stays 100% locked.

    Eye->>Pod: Eyelid crosses T_close (t = 0 ms, pupil occluded)
    Note over Pod: Capture + debounce + aperture (~8-16 ms)
    Pod->>App: EVT_BLINK (BLINK_OCCLUDED, t_event_us) [28 B]
    Note over App: Map t_host = t_event_us + clock_offset_us<br/>SLERP q_viture(t_host) from RingBuffer<br/>Check angular-shock gate → round(+114.9 px) = +115 px<br/>Commit integer (offsetX, offsetY) → requestRender()
    App->>OLED: GL swap + SurfaceFlinger + DP scanout (~8-16 ms @ 120Hz)
    Note over OLED: Screen updated at t = 18-34 ms (USB) / 26-48 ms (BLE)<br/>WELL BEFORE eyelid begins reopening (~60-150 ms)
    Eye->>Pod: Eyelid reopens past T_open (t = ~110 ms)
    Pod->>App: EVT_BLINK (BLINK_OPEN, dur_ms=110)
    Note over App: Log closed-eye margin (t_open - t_swap)
```

### Latency Budget Breakdown (Target: Beat Eyelid Reopening)
| Stage | Wired USB (120 FPS / 60 FPS Cam) | BLE 5.x (60 FPS Cam) | Notes |
|---|---|---|---|
| Camera exposure + readout + debounce | 8–17 ms | 12–17 ms | 1–2 frame confirmation at 60–120 FPS |
| On-device aperture inference | 2–6 ms | 2–6 ms | INT8 Tiny-CNN / ROI estimator |
| Transport (Pod → Android) | 1–2 ms | 8–15 ms | Single 28 B packet (7.5–15 ms BLE CI) |
| Android `VitureImuRingBuffer` lookup + GL draw + OLED scanout | 8–16 ms (120 Hz) / 16–25 ms (60 Hz) | 8–16 ms (120 Hz) / 16–25 ms (60 Hz) | `RENDERMODE_WHEN_DIRTY` wakes immediately |
| **Total Occlusion-to-Photon** | **~19–41 ms** | **~30–54 ms** | Fits cleanly inside ~60–150 ms full-occlusion window |

---

## 5. USB-C Splitter Signal & Power Architecture (Module B)

### 5.1 Lane Partitioning
| USB-C Signals | Direction / Handling inside Module B | Impedance / Notes |
|---|---|---|
| `TX1±`, `RX1±`, `TX2±`, `RX2±` | Phone UFP → **TUSB1046A-DCI** → VITURE DFP | **85 Ω differential**, length-matched (±5 mil intra-pair), 100 nF AC coupling caps per DP Alt Mode spec |
| `SBU1`, `SBU2` (DP AUX±) | Routed via **TPS65988 / TUSB1046A** polarity switch | Handles cable flip orientation automatically; 20 V ESD/short protection |
| `D+`, `D-` (USB 2.0) | Phone UFP → **USB2512B** → Port 1 (VITURE DFP) + Port 2 (Blink Pod) | **90 Ω differential**; **mission-critical** to preserve VITURE's onboard 3DoF IMU (`VID 0x35CA`) + audio on Port 1! |
| `CC1`, `CC2` | Terminated/managed independently by **TPS65988** on UFP, Charge-In, and Glasses DFP | Manages USB PD DRP role swaps (Host = DFP data / Sink power when charger plugged in; Source power when unplugged) |
| `VBUS` | **No charger:** Phone sources 5 V → supplies Glasses (~0.5–0.8 A) + Splitter (~0.1 A) + Blink Pod (~0.06–0.1 A).<br>**Charger attached:** Charge-In supplies 5–20 V (up to 65 W) upstream to Phone + regulated 5 V buck to Glasses & Pod. | Current-limited load switch (500 mA limit) protects Phone/Glasses from any short in the Pod cable |

### 5.2 Power Budget Summary

| Operating Mode | Component | Typical Power | Peak Power | Power Source |
|---|---|---|---|---|
| **Wired Mode (Rev B — ESP32-S3 + HM0360)** | VITURE Pro 2 Glasses (incl. onboard IMU) | 2.5 W | 4.0 W | Phone VBUS (or PD Charger) |
| | Module B Splitter (TPS65988 + TUSB1046A + USB2512B) | 0.35 W | 0.55 W | Phone VBUS (or PD Charger) |
| | Module A Monocular Blink Pod (ESP32-S3 + HM0360 + LED) | 0.21 W | 0.39 W | Splitter 5 V Port 2 |
| | **Total Added Overhead (excluding glasses)** | **~0.56 W** | **~0.94 W** | ~12–18% of glasses draw |
| **BLE Mode (Rev A — ESP32-S3 Proto, Blink-Only)** | Module A Blink Pod (BLE 5.0 low-duty + Camera + LED) | 0.27 W | 0.48 W | 200 mAh LiPo (~2–2.5 hrs) |
| **BLE Mode (Rev C — HX6538 + nRF52840, Blink-Only)** | Module A Blink Pod (BLE 5.3 + HM0360 + LED) | **~0.012 W** | **~0.05 W** | 150 mAh LiPo (~30–40 hrs) |

---

## 6. PCB & Mechanical Constraints Checklist

1. **Module A (Monocular Blink Pod PCB):**
   - Ultra-compact rigid-flex or 2-piece rigid PCB (main board ~15×10 mm on one temple + tiny ~6×6 mm camera/LED flex stalk angled at the lower-outer corner of the eye).
   - **Relaxed mechanical constraint:** Because 3DoF orientation comes from VITURE Pro 2's internal factory-mounted IMU, Module A needs only stable optical framing of the eye (no rigid gyro alignment required!).
   - **Thermal isolation:** Keep MCU/regulator facing outward away from skin; keep NIR LED strobed per [ADR-005](decisions/ADR-005-nir-eye-safety.md).
2. **Module B (Inline USB-C Splitter PCB):**
   - **4-layer or 6-layer controlled-impedance stackup** (e.g., JLC04161H-3313 or JLC06161H-3313): unbroken ground reference plane directly beneath `TX/RX` DP differential pairs (85 Ω) and `D+/D-` (90 Ω).
   - **ESD protection:** Low-capacitance (< 0.25 pF) TVS arrays (e.g., TI TPD4E05U06 / ESD122) on all USB-C high-speed and CC/SBU pins.
   - **Thermal dissipation:** Thermal vias + silicone/graphite pad from TPS65988 & buck converter to enclosure shell when 65 W PD charge-through is active.
