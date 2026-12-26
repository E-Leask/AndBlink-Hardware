# System Architecture — AndBlink-Hardware

**Companion Specifications:**
- [`docs/IC_PROPOSALS.md`](IC_PROPOSALS.md) — IC selection & reference BOM stacks
- [`specs/BLINK_DETECTION_SPEC.md`](../specs/BLINK_DETECTION_SPEC.md) — Monocular singular-blink occlusion contract
- [`specs/IMU_3DOF_SPEC.md`](../specs/IMU_3DOF_SPEC.md) — 3DoF orientation & closest-integer-pixel snap contract
- [`specs/WIRE_PROTOCOL_SPEC.md`](../specs/WIRE_PROTOCOL_SPEC.md) — Binary USB + BLE packet contract

---

## 1. Core Concept: Blink-Synchronous 3DoF Integer-Pixel Screen Update

Continuous 3DoF head-tracking on micro-OLED display glasses suffers from sub-pixel text shimmering, motion-to-photon swim, and high continuous GPU/radio overhead. **AndBlink** solves this by exploiting natural human blink suppression:

1. **Between blinks (Eyes Open):** The Sensor Pod continuously tracks 3DoF head orientation internally on the `LSM6DSV16X` SFLP core, while the virtual desktop on the glasses remains **completely stationary at exact integer pixel coordinates `(offsetX, offsetY)`** (`OffsetGLRenderer` stays idle in `RENDERMODE_WHEN_DIRTY`).
2. **At blink occlusion (`BLINK_OCCLUDED`):** The instant the monocular NIR camera detects the eyelid closing past the occlusion threshold (`T_close`), the MCU immediately sends an **atomic `EVT_BLINK` packet embedding the exact 3DoF quaternion snapshot captured at that microsecond**.
3. **During the closed-eye window (~60–150 ms full occlusion):** `AndBlink` computes the new 3DoF target offset, **rounds to the closest integer pixel** (`round(targetX)`, `round(targetY)`), updates `OffsetStore`, and scans out a single updated OpenGL ES frame to the VITURE Pro 2 micro-OLED **before the eyelid reopens**.
4. **On eyelid reopening (`BLINK_OPEN`):** The wearer opens their eye to a crisp, 1:1 native-pixel virtual desktop seamlessly repositioned to match where they moved their head — with zero perceived jump and zero sub-pixel blur.

---

## 2. Two-Module Physical Partitioning

Mounting high-speed USB-C DP Alt Mode silicon directly onto display glasses adds unacceptable bulk, heat, and stiff cable torque near the wearer's face. Instead, AndBlink-Hardware splits cleanly into **two physically decoupled modules**:

1. **Module A — Monocular Glasses Sensor Pod (~5–8 g, clipped to one glasses temple):**
   - Houses **one NIR eye camera + 940 nm eye-safe LED**, **6-axis 3DoF IMU**, and **Compute/Radio MCU** (plus optional 150 mAh LiPo + PMIC for BLE-only mode).
   - Connects downward via a thin, ultra-flexible 4-wire cable (`5V`, `GND`, `USB D+`, `USB D-`, ~2.5 mm OD) **OR** operates untethered over **BLE 5.x**.
2. **Module B — Inline USB-C DP Alt Mode Splitter Puck (~15–25 g, sits near phone or along cable):**
   - Connects `Phone USB-C ⇄ Splitter ⇄ VITURE Pro 2 USB-C` (plus optional `PD Charge-In` USB-C port).
   - Passes 4-lane DP Alt Mode video + SBU AUX straight to the glasses while fanning out USB 2.0 (`D+/D-`) via a 2-port hub to both the glasses and Module A.

---

## 3. End-to-End Hardware & Software Data Flow

```mermaid
flowchart TB
    subgraph POD["Module A: Monocular Glasses Sensor Pod (MCU Clock Domain: t_us)"]
        direction TB
        LED["940 nm NIR LED\n+ HW Current Limit & Watchdog\n(IEC 62471 Exempt)"]
        CAM["Monocular Eye Camera\n(HM0360 / OV7251 / GC0308)\n60-120 FPS ROI"]
        IMU["6-Axis 3DoF IMU\n(LSM6DSV16X SFLP)\n240-480 Hz Internal Fusion"]
        FW_BLINK["Singular Blink Occlusion Detector\n(ROI -> Aperture -> Hysteresis\nImmediate BLINK_OCCLUDED + BLINK_OPEN)"]
        FW_IMU["3DoF Pose Tracker\n(Latest Quaternion + ZUPT Bias\nSnapshotted at t_occluded_us)"]
        FRAMER["Unified Binary Framer\n(Atomic EVT_BLINK + Quat, CRC-16)"]
        USB_DEV["USB 2.0 FS Device\n(Vendor Bulk)"]
        BLE_DEV["BLE 5.x GATT Server\n(2M PHY, DLE 244B)"]

        LED -.->|"Exposure-Synced Strobe"| CAM
        CAM --> FW_BLINK
        IMU --> FW_IMU
        FW_IMU -->|"Snapshot q(t_occluded)"| FW_BLINK
        FW_BLINK --> FRAMER
        FW_IMU -.->|"Optional Continuous Stream"| FRAMER
        FRAMER --> USB_DEV
        FRAMER --> BLE_DEV
    end

    subgraph SPLITTER["Module B: Inline USB-C Splitter Puck"]
        direction TB
        UFP["USB-C UFP (To Phone)"]
        CHG_IN["USB-C PD Charge-In\n(Optional 45-65W)"]
        PD_CTRL["PD & DP Alt Mode Controller\n(TI TPS65988)"]
        MUX["DP 1.4 Crossbar Redriver\n(TI TUSB1046A-DCI)"]
        USB_HUB["2-Port USB 2.0 HS Hub\n(Microchip USB2512B)"]
        DFP_GLASS["USB-C DFP (To VITURE Pro 2)"]
        DFP_POD["Micro-USB-C / JST Port\n(To Module A Pod)"]

        UFP <-->|"CC1/CC2 + VBUS"| PD_CTRL
        CHG_IN -->|"5-20V PD Sink"| PD_CTRL
        UFP <==>|"TX1/RX1/TX2/RX2 + SBU"| MUX
        PD_CTRL -->|"I2C Mux Control\n+ Orientation"| MUX
        MUX ==>|"DP Alt Mode Video"| DFP_GLASS
        PD_CTRL -->|"5V VBUS (Protected)"| DFP_GLASS
        PD_CTRL -->|"5V VBUS (500 mA Limit)"| DFP_POD
        UFP <-->|"USB 2.0 D+/D-"| USB_HUB
        USB_HUB <-->|"Port 1 D+/D-"| DFP_GLASS
        USB_HUB <-->|"Port 2 D+/D-"| DFP_POD
    end

    subgraph VITURE["VITURE Pro 2 Display Glasses"]
        OLED["Dual Sony Micro-OLED\n1920x1080 @ 120Hz (8.3 ms/frame)\n(#000000 = Transparent)"]
        V_USB["VITURE USB 2.0 Device (VID 0x35CA)\nAudio + Tint + Native IMU"]
    end

    subgraph ANDROID["Android Phone — AndBlink App"]
        TRANSPORT["AndBlink Hardware Service\n(UsbHardwareTransport / BleHardwareTransport)"]
        PARSER["Packet Decoder + Clock Offset Estimator"]
        SNAP["Blink-Sync 3DoF Snap Controller\n(Delta Yaw/Pitch -> round to closest int px)"]
        STORE["OffsetStore -> OffsetGLRenderer\n(Single-Frame Integer-Pixel Redraw)"]

        TRANSPORT --> PARSER
        PARSER -->|"EVT_BLINK (BLINK_OCCLUDED + q)"| SNAP
        SNAP -->|"Integer (offsetX, offsetY)"| STORE
    end

    USB_DEV <-->|"4-Wire Flexible Cable"| DFP_POD
    DFP_GLASS ==>|"DP Video"| OLED
    DFP_GLASS <-->|"USB 2.0"| V_USB
    UFP <==>|"Phone USB-C Port"| ANDROID
    BLE_DEV -.->|"Wireless Fallback"| TRANSPORT
    STORE ==>|"Android Display G\n(DP Alt Mode)"| UFP
```

---

## 4. Closed-Eye Update Sequence & Latency Budget

To reposition the screen **invisibly during a natural single blink**, the entire pipeline from eyelid occlusion to micro-OLED panel scanout must complete inside the natural full-occlusion window (typically **60–150 ms** for a physiological 150–300 ms blink):

```mermaid
sequenceDiagram
    participant Eye as Wearer's Eye
    participant Pod as Sensor Pod (MCU + IMU)
    participant Link as USB 2.0 / BLE 5.x
    participant App as AndBlink (Android GL)
    participant OLED as VITURE Pro 2 (120 Hz)

    Note over Pod: Head turns +2.4 deg left while eye is open.<br/>LSM6DSV16X tracks pose internally; display stays locked.

    Eye->>Pod: Eyelid crosses T_close (t = 0 ms, pupil occluded)
    Note over Pod: Capture + debounce + aperture (~8-16 ms)<br/>Snapshot latest 3DoF quaternion q(t_occluded)
    Pod->>Link: EVT_BLINK (BLINK_OCCLUDED + q_snapshot)
    Link->>App: Packet arrives (+1-2 ms USB / +8-15 ms BLE)
    Note over App: Compute delta offset -> round(+114.9 px) = +115 px<br/>Commit integer (offsetX, offsetY) -> requestRender()
    App->>OLED: GL swap + SurfaceFlinger + DP scanout (~8-16 ms @ 120Hz)
    Note over OLED: Screen updated at t = 18-34 ms (USB) / 26-48 ms (BLE)<br/>WELL BEFORE eyelid begins reopening (~60-150 ms)!
    Eye->>Pod: Eyelid reopens past T_open (t = ~110 ms)
    Pod->>Link: EVT_BLINK (BLINK_OPEN, dur_ms=110)
    Link->>App: Confirm blink closed cleanly & log timing margin
```

### Latency Budget Breakdown (Target: Beat Eyelid Reopening)
| Stage | Wired USB (120 FPS / 60 FPS Cam) | BLE 5.x (60 FPS Cam) | Notes |
|---|---|---|---|
| Camera exposure + readout + debounce | 8–17 ms | 12–17 ms | 1-frame confirmation at 60–120 FPS |
| On-device aperture inference | 2–6 ms | 2–6 ms | INT8 Tiny-CNN / ROI estimator |
| Transport (Pod → Android) | 1–2 ms | 8–15 ms | Single 24 B atomic packet (7.5–15 ms BLE CI) |
| Android `OffsetStore` + GL draw + OLED scanout | 8–16 ms (120 Hz) / 16–25 ms (60 Hz) | 8–16 ms (120 Hz) / 16–25 ms (60 Hz) | `RENDERMODE_WHEN_DIRTY` wakes immediately |
| **Total Occlusion-to-Photon** | **~19–41 ms** | **~30–54 ms** | Fits cleanly inside ~60–150 ms full-occlusion window |

---

## 5. USB-C Splitter Signal & Power Architecture (Module B)

### 5.1 Lane Partitioning
| USB-C Signals | Direction / Handling inside Module B | Impedance / Notes |
|---|---|---|
| `TX1±`, `RX1±`, `TX2±`, `RX2±` | Phone UFP → **TUSB1046A-DCI** → VITURE DFP | **85 Ω differential**, length-matched (±5 mil intra-pair), 100 nF AC coupling caps per DP Alt Mode spec |
| `SBU1`, `SBU2` (DP AUX±) | Routed via **TPS65988 / TUSB1046A** polarity switch | Handles cable flip orientation automatically; 20 V ESD/short protection |
| `D+`, `D-` (USB 2.0) | Phone UFP → **USB2512B** → Port 1 (VITURE DFP) + Port 2 (Sensor Pod) | **90 Ω differential**; keeps VITURE `VID 0x35CA` completely transparent to Android |
| `CC1`, `CC2` | Terminated/managed independently by **TPS65988** on UFP, Charge-In, and Glasses DFP | Manages USB PD DRP role swaps (Host = DFP data / Sink power when charger plugged in; Source power when unplugged) |
| `VBUS` | **No charger:** Phone sources 5 V → supplies Glasses (~0.5–0.8 A) + Splitter (~0.1 A) + Pod (~0.06–0.1 A).<br>**Charger attached:** Charge-In supplies 5–20 V (up to 65 W) upstream to Phone + regulated 5 V buck to Glasses & Pod. | Current-limited load switch (500 mA limit) protects Phone/Glasses from any short in the Pod cable |

### 5.2 Power Budget Summary

| Operating Mode | Component | Typical Power | Peak Power | Power Source |
|---|---|---|---|---|
| **Wired Mode (Rev B — ESP32-S3 + HM0360)** | VITURE Pro 2 Glasses | 2.5 W | 4.0 W | Phone VBUS (or PD Charger) |
| | Module B Splitter (TPS65988 + TUSB1046A + USB2512B) | 0.35 W | 0.55 W | Phone VBUS (or PD Charger) |
| | Module A Monocular Pod (ESP32-S3 + HM0360 + LSM6DSV16X + LED) | 0.22 W | 0.40 W | Splitter 5 V Port 2 |
| | **Total Added Overhead (excluding glasses)** | **~0.57 W** | **~0.95 W** | ~12–18% of glasses draw |
| **BLE Mode (Rev A — ESP32-S3 Proto, Blink-Triggered Pose)** | Module A Pod (BLE 5.0 low-duty + Camera + IMU + LED) | 0.28 W | 0.50 W | 200 mAh LiPo (~2–2.5 hrs) |
| **BLE Mode (Rev C — HX6538 + nRF52840, Blink-Triggered Pose)** | Module A Pod (BLE 5.3 + HM0360 + LSM6DSV16X + LED) | **~0.015 W** | **~0.06 W** | 150 mAh LiPo (~25–35 hrs) |

---

## 6. PCB & Mechanical Constraints Checklist

1. **Module A (Monocular Sensor Pod PCB):**
   - Rigid-flex or tiny 2-piece rigid PCB (main board ~18×12 mm on one glasses temple + tiny ~6×6 mm camera/LED flex stalk curving toward the lower-outer corner of the eye).
   - **IMU placement:** Rigidly coupled to the glasses temple (never on the flexible camera stalk!) so head rotation reflects true display pose with zero flex resonance.
   - **Thermal isolation:** Keep MCU/regulator facing outward away from skin; minimize continuous current in the camera stalk.
2. **Module B (Inline USB-C Splitter PCB):**
   - **4-layer or 6-layer controlled-impedance stackup** (e.g., JLC04161H-3313 or JLC06161H-3313): unbroken ground reference plane directly beneath `TX/RX` DP differential pairs (85 Ω) and `D+/D-` (90 Ω).
   - **ESD protection:** Low-capacitance (< 0.25 pF) TVS arrays (e.g., TI TPD4E05U06 / ESD122) on all USB-C high-speed and CC/SBU pins.
   - **Thermal dissipation:** Thermal vias + silicone/graphite pad from TPS65988 & buck converter to enclosure shell when 65 W PD charge-through is active.
