# System Architecture — AndBlink-Hardware

**Companion Specifications:**
- [`docs/IC_PROPOSALS.md`](IC_PROPOSALS.md) — IC selection & reference BOM stacks
- [`specs/BLINK_DETECTION_SPEC.md`](../specs/BLINK_DETECTION_SPEC.md) — Blink sensing & state machine contract
- [`specs/IMU_3DOF_SPEC.md`](../specs/IMU_3DOF_SPEC.md) — 3DoF orientation & coordinate contract
- [`specs/WIRE_PROTOCOL_SPEC.md`](../specs/WIRE_PROTOCOL_SPEC.md) — Binary USB + BLE packet contract

---

## 1. Two-Module Physical Partitioning

Mounting high-speed USB-C DP Alt Mode silicon directly onto display glasses adds unacceptable bulk, heat, and stiff cable torque near the wearer's face. Instead, AndBlink-Hardware splits cleanly into **two physically decoupled modules**:

1. **Module A — Glasses Sensor Pod (~5–10 g, clipped to glasses temple/frame):**
   - Houses the **NIR eye camera + 940 nm eye-safe LED**, **6-axis 3DoF IMU**, and **Compute/Radio MCU** (plus optional 150 mAh LiPo + PMIC for BLE-only mode).
   - Connects downward via a thin, ultra-flexible 4-wire cable (`5V`, `GND`, `USB D+`, `USB D-`, ~2.5 mm OD) **OR** operates completely untethered over **BLE 5.x**.
2. **Module B — Inline USB-C DP Alt Mode Splitter Puck (~15–25 g, sits near phone or along cable):**
   - Connects `Phone USB-C ⇄ Splitter ⇄ VITURE Pro 2 USB-C` (plus optional `PD Charge-In` USB-C port).
   - Passes 4-lane DP Alt Mode video + SBU AUX straight to the glasses while fanning out USB 2.0 (`D+/D-`) via a 2-port hub to both the glasses and Module A.

---

## 2. End-to-End Hardware & Software Data Flow

```mermaid
flowchart TB
    subgraph POD["Module A: Glasses Sensor Pod (MCU Clock Domain: t_us)"]
        direction TB
        LED["940 nm NIR LED\n+ HW Current Limit & Watchdog\n(IEC 62471 Exempt)"]
        CAM["Eye Camera\n(HM0360 / GC0308)\n60-120 FPS ROI"]
        IMU["6-Axis 3DoF IMU\n(LSM6DSV16X SFLP)\n100-500 Hz"]
        FW_BLINK["Blink Detection Pipeline\n(ROI -> Aperture -> State Machine\nSingle/Double/Long Blink)"]
        FW_IMU["IMU Acquisition & Sync\n(Quaternion + Bias + Timestamp)"]
        FRAMER["Unified Binary Framer\n(COBS / Length-Prefixed + CRC-16)"]
        USB_DEV["USB 2.0 FS Device\n(Vendor Bulk / HID)"]
        BLE_DEV["BLE 5.x GATT Server\n(2M PHY, DLE 244B)"]

        LED -.->|"Exposure-Synced Strobe"| CAM
        CAM --> FW_BLINK
        IMU --> FW_IMU
        FW_BLINK --> FRAMER
        FW_IMU --> FRAMER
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
        OLED["Dual Sony Micro-OLED\n1920x1080 @ 120Hz\n(#000000 = Transparent)"]
        V_USB["VITURE USB 2.0 Device (VID 0x35CA)\nAudio + Tint + Native IMU"]
    end

    subgraph ANDROID["Android Phone — AndBlink App"]
        TRANSPORT["AndBlink Hardware Service\n(UsbHardwareTransport / BleHardwareTransport)"]
        PARSER["Packet Decoder + Clock Offset Estimator"]
        ACTIONS["Blink Action Router\n(Hide/Show Toggle, Preset Switch,\n3DoF Recenter, Fatigue Telemetry)"]
        DOF_CTRL["3DoF Viewport Controller\n(Head-Locked / Smooth-Follow Offset)"]
        STORE["OffsetStore -> OffsetGLRenderer\n(OpenGL ES Zero-Copy Compositor)"]

        TRANSPORT --> PARSER
        PARSER -->|"BlinkEvent"| ACTIONS
        PARSER -->|"ImuQuaternion"| DOF_CTRL
        ACTIONS --> STORE
        DOF_CTRL --> STORE
    end

    USB_DEV <-->|"4-Wire Flexible Cable"| DFP_POD
    DFP_GLASS ==>|"DP Video"| OLED
    DFP_GLASS <-->|"USB 2.0"| V_USB
    UFP <==>|"Phone USB-C Port"| ANDROID
    BLE_DEV -.->|"Wireless Fallback"| TRANSPORT
    STORE ==>|"Android Display G\n(DP Alt Mode)"| UFP
```

---

## 3. USB-C Splitter Signal & Power Architecture (Module B)

### 3.1 Lane Partitioning
| USB-C Signals | Direction / Handling inside Module B | Impedance / Notes |
|---|---|---|
| `TX1±`, `RX1±`, `TX2±`, `RX2±` | Phone UFP → **TUSB1046A-DCI** → VITURE DFP | **85 Ω differential**, length-matched (±5 mil intra-pair), 100 nF AC coupling caps per DP Alt Mode spec |
| `SBU1`, `SBU2` (DP AUX±) | Routed via **TPS65988 / TUSB1046A** polarity switch | Handles cable flip orientation automatically; 20 V ESD/short protection |
| `D+`, `D-` (USB 2.0) | Phone UFP → **USB2512B** → Port 1 (VITURE DFP) + Port 2 (Sensor Pod) | **90 Ω differential**; keeps VITURE `VID 0x35CA` completely transparent to Android |
| `CC1`, `CC2` | Terminated/managed independently by **TPS65988** on UFP, Charge-In, and Glasses DFP | Manages USB PD DRP role swaps (Host = DFP data / Sink power when charger plugged in; Source power when unplugged) |
| `VBUS` | **No charger:** Phone sources 5 V → supplies Glasses (~0.5–0.8 A) + Splitter (~0.1 A) + Pod (~0.06–0.1 A).<br>**Charger attached:** Charge-In supplies 5–20 V (up to 65 W) upstream to Phone + regulated 5 V buck to Glasses & Pod. | Current-limited load switch (e.g., 500 mA limit) protects Phone/Glasses from any short in the Pod cable |

### 3.2 Power Budget Summary

| Operating Mode | Component | Typical Power | Peak Power | Power Source |
|---|---|---|---|---|
| **Wired Mode (Rev B — ESP32-S3 + HM0360)** | VITURE Pro 2 Glasses | 2.5 W | 4.0 W | Phone VBUS (or PD Charger) |
| | Module B Splitter (TPS65988 + TUSB1046A + USB2512B) | 0.35 W | 0.55 W | Phone VBUS (or PD Charger) |
| | Module A Sensor Pod (ESP32-S3 + HM0360 + LSM6DSV16X + LED) | 0.25 W | 0.45 W | Splitter 5 V Port 2 |
| | **Total Added Overhead (excluding glasses)** | **~0.60 W** | **~1.00 W** | ~12–20% of glasses draw |
| **BLE Mode (Rev A — ESP32-S3 Proto)** | Module A Sensor Pod (BLE 5.0 + Camera + IMU + LED) | 0.35 W | 0.60 W | 200 mAh LiPo (~1.5–2 hrs) |
| **BLE Mode (Rev C — HX6538 + nRF52840)** | Module A Sensor Pod (BLE 5.3 + HM0360 + LSM6DSV16X + LED) | **~0.025 W** | **~0.08 W** | 150 mAh LiPo (~15–20 hrs) |

---

## 4. Android (`AndBlink`) Integration Boundary

The Android app (`com.andblink.displayoffset`) consumes hardware events through a transport-agnostic interface (`BlinkHardwareSource`) so USB and BLE look identical above the transport layer:

```mermaid
sequenceDiagram
    participant Pod as Sensor Pod (MCU)
    participant Link as USB 2.0 / BLE 5.x
    participant App as AndBlink HardwareService
    participant Store as OffsetStore & GLRenderer

    Note over Pod,App: Connection & Capability Handshake
    App->>Link: CMD_GET_INFO (0x01)
    Link->>Pod: CMD_GET_INFO
    Pod-->>App: RSP_DEVICE_INFO (FW ver, sensors, caps, clock_us)
    App->>Pod: CMD_SET_CONFIG (blink thresholds, IMU 200Hz, aperture off/on)
    Pod-->>App: RSP_ACK

    Note over Pod,App: Runtime Streaming
    loop Every 4-10 ms (100-250 Hz)
        Pod-->>App: PKT_IMU_QUAT (seq, t_us, qw, qx, qy, qz, flags)
        App->>Store: Update 3DoF smooth-follow / virtual offset
    end

    Note over Pod: Wearer performs intentional Double-Blink
    Pod-->>App: PKT_BLINK_EVENT (seq, t_us, DOUBLE_BLINK, dur_ms, conf)
    App->>Store: Execute mapped action (e.g., Blink-Hide / Toggle Desktop Off-Screen)
    Store-->>App: Render pure #000000 black (micro-OLED transparent)
```

---

## 5. PCB & Mechanical Constraints Checklist

1. **Module A (Sensor Pod PCB):**
   - Rigid-flex or tiny 2-piece rigid PCB (main board ~18×12 mm on glasses temple + tiny ~6×6 mm camera/LED flex stalk curving toward the lower-outer corner of the eye).
   - **IMU placement:** Rigidly coupled to the glasses temple (never on the flexible camera stalk!) so head rotation reflects true display pose with zero flex resonance.
   - **Thermal isolation:** Keep MCU/regulator facing outward away from skin; minimize continuous current in the camera stalk.
2. **Module B (Inline USB-C Splitter PCB):**
   - **4-layer or 6-layer controlled-impedance stackup** (JLC04161H-3313 or JLC06161H-3313): unbroken ground reference plane directly beneath `TX/RX` DP differential pairs (85 Ω) and `D+/D-` (90 Ω).
   - **ESD protection:** Low-capacitance (< 0.25 pF) TVS arrays (e.g., TI TPD4E05U06 / ESD122) on all USB-C high-speed and CC/SBU pins.
   - **Thermal dissipation:** Thermal vias + silicone/graphite pad from TPS65988 & buck converter to aluminum/enclosure shell when 65 W PD charge-through is active.
