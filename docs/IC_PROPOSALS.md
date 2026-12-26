# IC Proposals & Component Trade-Off Analysis

**Status:** Draft v0.1 — Initial Proposal for Review  
**Target Companion App:** [AndBlink](https://github.com/E-Leask/AndBlink) (Android 15–17)  
**Primary Glasses Use Case:** VITURE Pro 2 XR Display Glasses (USB-C DP Alt Mode + USB 2.0)

---

## 1. Design Requirements Summary

| Requirement | Priority | Target / Constraint |
|---|---|---|
| **Monocular eye viewing & singular blink onset** | Core | Direct NIR observation of **1 eye**; ultra-low-latency `BLINK_OCCLUDED` trigger (< 20 ms USB / < 35 ms BLE) so the screen snaps **while the eyelid is closed**; high precision to avoid false open-eye snaps |
| **3DoF head tracking → closest integer-pixel snap** | Core | Continuous on-device 6-axis 3DoF orientation; atomic pose snapshot bundled into each `BLINK_OCCLUDED` packet (plus optional continuous 100–500 Hz stream) so Android updates `(offsetX, offsetY)` to the closest integer pixel during the blink |
| **Single USB-C splitter with VITURE Pro 2** | Nice-to-have (High Value) | Pass through 2/4-lane DP Alt Mode (1080p@120Hz / 3840×1080) + split USB 2.0 (`D+/D-`) so VITURE audio/IMU (`VID 0x35CA`) and AndBlink Pod share one phone USB-C port; optional PD charge-through |
| **Bluetooth (BLE) connectivity** | Nice-to-have (Viability Check) | Viable standalone wireless link for prototyping & glasses/adapter independence; Blink-Triggered Pose Mode keeps BLE traffic minimal |
| **Weight & Thermal at Glasses** | Physical | Monocular Sensor Pod mounted on one temple ≤ 8 g; surface temp rise < 5 °C; IEC 62471 Exempt Group NIR eye safety |

---

## 2. Subsystem 1: Eye Viewing & Blink Sensing ICs

To fulfill *"view eye, observe blinks"*, we evaluate three optical sensing modalities: **Miniature NIR CMOS Cameras** (true imaging), **Multi-Zone Time-of-Flight (ToF)** (coarse depth map), and **IR Reflective Proximity ICs** (single-channel non-imaging).

### 2.1 Candidate Comparison

| IC / Sensor | Modality | Resolution / Rate | Interface | Active Power | Package / Optics | Eye-Viewing Capability | Key Pros & Cons |
|---|---|---|---|---|---|---|---|
| **Himax HM0360** *(Recommended Target)* | Monochrome BSI CMOS (NIR-capable) | 640×480 (VGA) up to 60 FPS; QVGA/QQVGA higher | 1/4/8-bit Parallel, SPI, MIPI | ~14 mW @ VGA 60 FPS; ~0.4 mW AoS monitor | CSP / miniature lens module (~3.5×3.5 mm) | **Full eye image** (eyelid contour, aperture, future gaze) | **Pro:** Ultra-low power, built-in motion/ROI wake, great 850/940 nm QE. **Con:** Rolling shutter; module sourcing requires partner/breakout (e.g., Seeed/SparkFun). |
| **OmniVision OV7251** *(Recommended High-Speed)* | Monochrome **Global Shutter** CMOS | 640×480 up to 100–120 FPS (higher in ROI) | MIPI CSI-2 (1-lane) | ~60–110 mW | CSP + M5/M6 miniature lens | **Full eye image** (zero motion blur on fast blinks/saccades) | **Pro:** Proven in open-source eye trackers (EyeTrackVR / Pupil Labs); 120 FPS catches exact blink velocity. **Con:** MIPI CSI-2 only (limits MCU choice); higher power than HM0360. |
| **Himax HM01B0** | Ultra-Low-Power Monochrome CMOS | 320×320 @ 30–60 FPS | 1/4/8-bit Parallel, SPI | < 2 mW @ QVGA 30 FPS | Tiny CSP / miniature lens | **Full eye image** (compact) | **Pro:** Lowest-power true camera; easy 8-bit DVP/SPI hookup to ESP32-S3 or nRF5340. **Con:** Lower 940 nm QE than BSI HM0360; 30–60 FPS cap. |
| **GalaxyCore GC0308 / OmniVision OV2640** *(Proto Only)* | General-purpose CMOS (RGB/YUV, IR-cut removed) | 640×480 / 1600×1200 (25–60 FPS QQVGA) | 8-bit DVP Parallel | 80–150 mW | Cheap 6–8 mm flex modules | **Full eye image** | **Pro:** Widely available on XIAO ESP32S3 Sense & EyeTrackVR kits for $2–5. **Con:** High power, hot near face, rolling shutter, larger module; **prototyping only**. |
| **STMicroelectronics VL53L5CX** | 8×8 Multi-Zone Direct ToF (940 nm VCSEL) | 64 zones @ 15 Hz, or 16 zones (4×4) @ 60 Hz | I²C (1 MHz) | ~200 mW peak / ~15–40 mW avg | 6.4 × 3.0 × 1.5 mm LGA | Coarse depth grid (no eye image) | **Pro:** Immune to ambient visible light; no external LED/lens needed; Class 1 eye-safe. **Con:** 15–60 Hz limits fine blink edge precision; cannot distinguish subtle winks/gaze; larger footprint. |
| **Vishay VCNL4040 / VCNL36825T** | Single-Channel 940 nm IR Proximity + ALS | 1 value up to ~200–400 Hz | I²C | < 1 mW (pulsed) | 4.0×2.0 mm (4040) / 1.6×1.2 mm (36825T) | **None** (1D reflectance waveform) | **Pro:** Tiny, µA-class power, < 3 ms latency, zero CV needed. **Con:** Cannot truly "view" the eye; vulnerable to glasses slip, cheek movement, sunlight saturation, and false triggers. |

### 2.2 NIR Illumination & Optical Filter Pairing (for Camera Options)
- **Emitter:** **ams OSRAM SFH 4059** (940 nm, 0402/0603 package) or **SFH 4043** (850 nm).
  - **940 nm** is preferred for consumer comfort (completely invisible — no dim red glow distracting the wearer in dark rooms) and slightly friendlier IEC 62471 retinal margins; requires a BSI sensor like **HM0360** or high-QE **OV7251** to maintain short exposure times.
  - **850 nm** offers ~1.8–2.2× higher silicon quantum efficiency on lower-cost sensors (e.g., GC0308/HM01B0) at the cost of a faint red dot visible in dark environments.
- **Bandpass Filter:** Narrow 850 nm or 940 nm (±25 nm) IR-pass filter integrated into the miniature lens stack to reject outdoor sunlight and display-glasses stray visible light.
- **Hardware Eye-Safety Circuit:** Fixed hardware current-limiting resistor/driver + exposure-synced strobe + hardware duty-cycle watchdog (see [ADR-005](decisions/ADR-005-nir-eye-safety.md)).

### 2.3 Eye Sensing Recommendation
- **Rev A (Prototype):** **GC0308 / OV2640 (IR-cut removed) or HM01B0** with 850/940 nm LED — instant off-the-shelf bench validation with ESP32-S3.
- **Rev B (Target Production):** **Himax HM0360** (best balance of 60 FPS VGA, 940 nm BSI sensitivity, tiny size, and ~14 mW power) — or **OV7251** if 100–120 FPS global-shutter speed is prioritized on a MIPI-capable MCU.
- **Optional Hybrid Enhancement:** Keep a footprint for a **VCNL36825T** IR proximity IC only if ultra-low-power wake-on-blink is later needed for a battery-only variant.

---

## 3. Subsystem 2: Compute & Connectivity MCU Proposals

The MCU must capture eye frames (or proximity samples), execute real-time blink classification (< 15 ms processing time), read/timestamp the 3DoF IMU, and report packets over **USB 2.0** and/or **BLE 5.x**.

### 3.1 Candidate Comparison

| MCU / SoC | CPU / AI Acceleration | Camera Interface | USB | Wireless | Active Vision Power | Ecosystem & Cost | Best Fit |
|---|---|---|---|---|---|---|---|
| **Espressif ESP32-S3** *(Recommended Rev A)* | Dual Xtensa LX7 @ 240 MHz + SIMD/Vector (`ESP-NN`, `ESP-DSP`), up to 8 MB PSRAM | **Native 8/16-bit LCD/CAM DVP** | **Native USB 2.0 FS OTG** (HID / CDC / Vendor) | **BLE 5.0 + Wi-Fi 4** | ~250–500 mW (w/ camera) | Mature (ESP-IDF / Arduino); ~$3–5 (XIAO Sense ~$14) | **Rev A Dual-Transport Prototype** & wired USB-powered Rev B. Wi-Fi makes live eye-camera aiming/debug effortless! |
| **Himax WiseEye2 HX6538** *(Recommended Production Vision)* | Dual Arm Cortex-M55 @ 400 MHz + **Arm Ethos-U55 microNPU** | **Native MIPI CSI-2 + Parallel** (native HM0360/HM01B0) | None native (SPI/UART to bridge MCU) | None native | **~1.2–15 mW** (continuous CNN inference!) | Good (Seeed Grove Vision AI V2 SDK, TFLM); ~$5–8 | **Ultra-low-power production vision engine** paired with an nRF52840/nRF54L15 for USB + BLE. |
| **Nordic nRF5340** | Dual Arm Cortex-M33 (128 MHz App + 64 MHz Net) | SPI/QSPI only (no DVP/MIPI) | **Native USB 2.0 FS** | **BLE 5.3 (2M PHY, Isochronous)** | ~15–40 mW | Excellent (Zephyr / nRF Connect SDK); ~$5–7 | Best single-chip MCU if using **VCNL4040 / VL53L5CX** or **HM01B0 over QSPI**; also ideal companion radio/USB chip to HX6538. |
| **Nordic nRF52840 / nRF54L15** | Cortex-M4F (64 MHz) / Cortex-M33 (128 MHz) | SPI only | **USB 2.0 FS** (nRF52840; nRF54L15 has no USB) | **BLE 5.3 / 5.4** | ~10–25 mW | Excellent (Zephyr); ~$3–5 | **Companion transport bridge** (`nRF52840` gives both USB 2.0 FS and BLE 5.3 alongside `HX6538`). |
| **STMicroelectronics STM32H7 / STM32N6** | Cortex-M7 (480 MHz) / Cortex-M55 + NPU (STM32N6) | **DCMI / MIPI CSI-2** (supports OV7251 directly!) | **USB 2.0 HS / FS** | None (external needed) | ~100–350 mW | Strong (STM32Cube / Zephyr); ~$8–15 | High-speed **wired-only** 120 FPS OV7251 vision + 1000 Hz USB IMU. |
| **Raspberry Pi RP2350** | Dual Cortex-M33 @ 150 MHz + PIO state machines | PIO-emulated 8-bit DVP/SPI | **Native USB 2.0 FS** | None | ~40–100 mW | Great (Pico SDK); ~$1 | Lowest-cost wired-only MCU for HM01B0/HM0360 over PIO; lacks BLE and vector/NPU acceleration. |

### 3.2 Transport Viability: USB-C vs. Bluetooth Low Energy (BLE)

| Metric | Wired USB 2.0 (via Inline Splitter) | Bluetooth Low Energy (BLE 5.0/5.3, 2M PHY) |
|---|---|---|
| **Blink-Occluded + 3DoF Snap Latency** | **1–2 ms transport** (~19–41 ms total occlusion-to-OLED @ 120 Hz) | **7.5–15 ms transport** (~30–54 ms total occlusion-to-OLED @ 120 Hz — still fits inside ~60–150 ms closed-eye window!) |
| **3DoF IMU Traffic (Blink-Triggered Mode)** | Atomic pose inside `EVT_BLINK` (~0.3 pkt/s) + optional 250–1000 Hz continuous | Atomic pose inside `EVT_BLINK` (~0.3 pkt/s, ultra-low radio power!) + optional 100–200 Hz continuous |
| **Power / Battery on Glasses** | **Zero battery!** Bus-powered from phone VBUS (~0.1–0.4 W) | Requires onboard LiPo (~100–200 mAh, +4–6 g); ~2–2.5 hrs on ESP32-S3, **25–35 hrs** on HX6538+nRF in Blink-Triggered Mode |
| **VITURE Pro 2 Compatibility** | Requires custom DP Alt Mode + USB 2.0 splitter PCB (Phase 2) | **100% immediate compatibility** with VITURE Pro 2, VITURE charging adapters, and any other glasses |
| **Android Permissions** | `android.hardware.usb.host` (USB permission prompt once per VID/PID) | `BLUETOOTH_CONNECT` / `BLUETOOTH_SCAN` (standard Android BLE GATT) |

**Verdict:** **BLE is completely viable** — and even better suited to **Blink-Synchronous 3DoF** than continuous head-tracking, because sending an atomic `EVT_BLINK` + 3DoF quaternion only when a blink occurs slashes BLE radio overhead while still landing inside the natural blink occlusion window! **USB 2.0 via the inline splitter** remains the ideal daily-use wired target for the tightest closed-eye timing margin (~1–2 ms transport) and zero battery on the glasses. Using a **dual-transport MCU** (`ESP32-S3` in Rev A; `HX6538 + nRF52840` in Rev C) with one unified binary protocol supports both seamlessly.

---

## 4. Subsystem 3: 3DoF Head-Tracking IMU Proposals

AR/display glasses demand ultra-low gyro noise, thermal stability, low latency, and **immunity to magnetic interference** (micro-OLED speakers, magnetic pogo cables like VITURE's, and indoor wiring corrupt magnetometers). Therefore, **6-axis Game Rotation Vector** (accelerometer + gyroscope fusion without magnetometer yaw) is the preferred primary 3DoF mode, paired with fast one-tap/blink-triggered yaw recentering.

### 4.1 Candidate Comparison

| IMU IC | Axes & Fusion | Gyro Noise / Drift | Max ODR / Fusion Rate | Active Current | Package | Approx. Unit Cost | Key Pros & Cons |
|---|---|---|---|---|---|---|---|
| **STMicroelectronics LSM6DSV16X** *(Recommended Primary)* | 6-axis + **On-chip SFLP** (Game Rotation Vector quaternion, gravity, gyro bias) | Very low noise (~2.8 mdps/√Hz) & strong thermal stability | Raw up to 7.68 kHz; **SFLP up to 480 Hz** | **~0.65 mA** (high-perf + SFLP) | 2.5 × 3.0 × 0.83 mm LGA-14 | ~$3–4 | **Pro:** Best all-around balance — tiny, < 2.5 mW, built-in 6-axis SFLP quaternion + dynamic gyro-bias estimation offloads MCU, AND outputs raw data if custom VQF/EKF fusion is ever wanted. |
| **TDK InvenSense ICM-45686** *(Recommended Highest Precision)* | Raw 6-axis (*BalancedGyro™*, APEX) | **Best-in-class** thermal stability & lowest yaw drift | Up to 32 kHz (typical 1 kHz) | ~0.7–1.2 mA | 2.5 × 3.0 × 0.81 mm LGA-14 | ~$3–5 | **Pro:** Top choice in open-source VR tracking (SlimeVR) for minimal yaw drift and vibration immunity. **Con:** No on-chip quaternion fusion — host MCU must run VQF/Madgwick/Mahony. |
| **CEVA / Hillcrest BNO086** | 9-axis SiP (Accel + Gyro + Mag + Cortex-M0+ *MotionEngine*) | Good (hardware-managed dynamic calibration) | Up to **1 kHz** (Gyro-Integrated Rotation Vector) | ~3–10 mA | 3.8 × 5.2 × 1.13 mm LGA-28 | ~$9–12 | **Pro:** Turnkey VR/AR quaternions out of the box (Game Rotation Vector ignores mag). **Con:** Larger, 5–10× higher power, 3× cost, black-box firmware. |
| **TDK InvenSense ICM-42688-P** | Raw 6-axis | Ultra-low noise (~2.8 mdps/√Hz) | Up to 32 kHz | ~0.88 mA | 2.5 × 3.0 mm LGA-14 | ~$3 | **Pro:** Mature, widely available. **Con:** Superseded by ICM-45686; more sensitive to PCB mechanical stress and thermal drift. |
| **Bosch Sensortec BMI270** | Raw 6-axis (wearable smart features) | Moderate (higher drift & filter phase delay) | Up to 1.6 kHz | ~0.68 mA | 2.5 × 3.0 mm LGA-14 | ~$2 | **Pro:** Cheap and low-power. **Con:** Higher yaw drift and group delay make it less suitable for AR head tracking than LSM6DSV16X or ICM-45686. |

### 4.2 VITURE Pro 2 Built-In IMU Coexistence
VITURE Pro 2 already includes an internal 6-axis IMU + magnetometer exposed over USB HID (`VID 0x35CA`, accessed via VITURE's SDK). We **still include a dedicated IMU on the AndBlink Sensor Pod** because:
1. **Glasses-agnostic:** Works identically on VITURE Pro 2, XREAL, Rokid, RayNeo, or future waveguide glasses.
2. **BLE standalone support:** Works even when the glasses are connected through a non-data adapter or when AndBlink operates wirelessly.
3. **Hardware timestamp synchronization:** Blink events and 3DoF orientation share the exact same microsecond MCU clock (`timestamp_us`), enabling gaze/head-motion-compensated blink filtering and synced triggers.
4. **Non-destructive passthrough:** Our inline USB 2.0 hub preserves VITURE's `D+/D-` channel untouched, allowing the Android app to select **Pod IMU** or **VITURE Native IMU** in settings.

---

## 5. Subsystem 4: Inline USB-C DP Alt Mode + USB 2.0 Splitter ICs (VITURE Pro 2)

### 5.1 Electrical Reality of VITURE Pro 2 over USB-C
VITURE Pro 2 connects to an Android phone over USB-C using:
- **DisplayPort Alt Mode** on the 4 high-speed differential pairs (`TX1/RX1/TX2/RX2`) + `SBU1/SBU2` (AUX channel) — 2-lane or 4-lane HBR2/HBR3 supporting 1080p@120Hz or 3840×1080@60–120Hz.
- **USB 2.0 (`D+`/`D-`)** — completely separate copper pair from the DP lanes! Carries glasses audio, electrochromic dimming, brightness controls, and native IMU HID (`VID 0x35CA`).
- **VBUS (`5V`, ~2–4 W)** + **`CC1`/`CC2`** — bus-powers the glasses and negotiates DP Alt Mode entry.

Because **USB 2.0 is electrically independent of the DisplayPort high-speed lanes**, the splitter **never touches or decodes video**. It only needs to:
1. Negotiate USB-C PD + DP Alt Mode cleanly between Phone (UFP) and VITURE Glasses (DFP) — and optionally accept 45–65 W PD Charge-In to charge the phone simultaneously!
2. Pass/mux/redrive the 4 high-speed DP lanes + SBU AUX lines with 85 Ω controlled impedance.
3. Fan out the single `D+/D-` pair through a tiny **USB 2.0 High-Speed Hub IC** to **Port 1 (VITURE Glasses)** and **Port 2 (AndBlink Sensor Pod)**.

### 5.2 Candidate ICs by Sub-Block

#### A. USB-C PD & DP Alt Mode Controller
| IC | Ports | Key Capabilities | Pros & Cons for Open Hardware |
|---|---|---|---|
| **Texas Instruments TPS65988** *(Recommended Open-Hardware Choice)* | Dual-Port PD 3.0 | Integrated 20V/5A bidirectional power switches, OVP/UVP/RCP, full DP Alt Mode, I²C/GPIO control of external muxes | **Pro:** Public datasheet, TI Application Customizer GUI, widely available on DigiKey/Mouser, proven reference designs. **Con:** Larger QFN-56 + external SPI flash; overkill if charge-through is omitted. |
| **VIA Labs VL105 / VL103-Q4** | 1 UFP + 1–2 DFP (PD 3.0/3.2) | Purpose-built for USB-C DP Alt-Mode charge-through dongles; integrated SBU switch & USB Billboard | **Pro:** Very high integration, minimal BOM, built specifically for phone→glasses charging splitters. **Con:** Full datasheets and firmware tools typically require NDA with VIA Labs. |
| **Parade / Fresco Logic FL7102-2Q0** | Dual-Port PD 3.0 | Integrated TCPC + PHY + AUX switch + VCONN + Billboard | **Pro:** Proven inside commercial XR glasses charging splitters (VITURE/XREAL class adapters). **Con:** NDA-gated documentation/firmware for small-volume DIY. |
| **Infineon EZ-PD CCG6DF** | Dual-Port PD 3.0 | Cortex-M0 core, 20V-tolerant CC/SBU switches, integrated VBUS fault protection & USB 2.0 analog mux | **Pro:** Public datasheets & ModusToolbox SDK, strong fault protection. **Con:** Steeper firmware customization curve than TI GUI. |

#### B. High-Speed DP Alt Mode Crossbar Mux / Redriver
| IC | Type | Bandwidth | Pros & Cons |
|---|---|---|---|
| **TI TUSB1046A-DCI** *(Recommended)* | Active Linear Redriver + Crossbar Mux | Up to **DP 1.4 HBR3 (8.1 Gbps/lane)** + USB 3.1 Gen 2 | **Pro:** Compensates connector + PCB insertion loss so 1080p@120Hz / 3840×1080 stays rock-solid even with phone cases and cables; public datasheet; I²C/pin-strap control. **Con:** ~$4–5, ~200–350 mW active. |
| **TI TUSB546-DCI** | Active Linear Redriver + Mux | Up to **DP 1.4 HBR2/HBR3** (5.4–8.1 Gbps) | **Pro:** Slightly lower cost/power alternative to TUSB1046A. |
| **TI HD3SS460** | Passive Crossbar Mux | Up to 5.4–8.1 Gbps (loss-dependent) | **Pro:** Ultra-low power (~1 mW) & low cost (~$1.50). **Con:** Zero signal equalization — risks blackouts or link drops at 120 Hz / HBR3 if cable losses are high. |

#### C. USB 2.0 High-Speed Hub IC (Splits `D+/D-` to VITURE + AndBlink Pod)
| IC | Downstream Ports | Power / Package | Pros & Cons |
|---|---|---|---|
| **Microchip USB2512B** *(Recommended)* | 2 ports (exact match: Glasses + Sensor Pod!) | ~50–100 mW; QFN-36 (6×6 mm) | **Pro:** Industry-standard reliability, zero-firmware pin-strap config, clean ESD/overcurrent support, public datasheet, DigiKey stock. |
| **Terminus FE1.1s** | 4 ports | ~70 mW; SSOP-28 / QFN-28 | **Pro:** Ubiquitous, < $1, tiny BOM (just 12 MHz crystal + passives). **Con:** 2 unused downstream ports; slightly less robust ESD than Microchip. |
| **CoreChips SL2.1A** | 4 ports | ~50 mW; SOP-16 | **Pro:** No external crystal needed, ~$0.40, trivial hand-soldering for prototypes. **Con:** Lower signal margin / older silicon; prototype use only. |

---

## 6. End-to-End Reference BOM Stacks

To make component decisions actionable across development phases, we propose three complete stacks:

| Stack | Target Phase | Eye Sensor + LED | Compute / Radio MCU | 3DoF IMU | USB-C Splitter (Module B) | Est. Pod Power | Est. BOM (1-off / 100-qty) |
|---|---|---|---|---|---|---|---|
| **Stack 1: Rapid Prototype** *(Recommended Start)* | **Phase 1 (Rev A)** | **GC0308 / OV2640** (IR-cut removed) or **HM01B0** + 850/940 nm LED | **ESP32-S3** (e.g., Seeed XIAO ESP32S3 Sense) | **LSM6DSV16X** (breakout) | *Deferred* — connect via **BLE 5.0** (or COTS USB-C hub) | ~350–500 mW | ~$25–35 (COTS boards) |
| **Stack 2: Wired Single-Cable Production** *(Recommended Target)* | **Phase 2 (Rev B)** | **Himax HM0360** + 940 nm SFH 4059 LED + 940 nm bandpass lens | **ESP32-S3-FN8** (or **STM32H7** if wired-only) | **LSM6DSV16X** (or **ICM-45686**) | **TI TPS65988** + **TUSB1046A-DCI** + **Microchip USB2512B** (+ optional 65W PD Charge-In) | ~250–350 mW (Pod, bus-powered) + ~400 mW (Splitter) | ~$38–52 (1-off) / ~$18–26 (100-qty) |
| **Stack 3: Ultra-Low-Power Wireless** *(Future Battery-First)* | **Phase 3 (Rev C)** | **Himax HM0360** + 940 nm SFH 4059 | **Himax HX6538 (WE2)** + **Nordic nRF52840** (BLE 5.3 + USB) | **LSM6DSV16X** (SFLP) | Optional (same Module B via USB port when tethered) | **~15–35 mW** (8–15+ hrs on 150 mAh LiPo) | ~$30–40 (Pod only) |

---

## 7. Open Questions Before PCB Capture
1. **Left vs. Right Eye Temple Mount:** Monocular sensing is confirmed as the baseline — should the Rev A mechanical clip target the **right temple** (opposite or same side as VITURE Pro 2's magnetic cable) or be symmetric/reversible (handled in firmware via `eye_id` and `q_mount`)? *(Recommended: reversible clip + firmware `q_mount` flip.)*
2. **PD Charge-Through on Module B:** Should the inline USB-C splitter include a 3rd USB-C **PD Charge-In port** (45–65 W passthrough to phone, replacing the VITURE charging adapter), or stay a minimal 2-port inline dongle? *(Recommended: Include PD Charge-In since TPS65988 already handles dual-port PD natively.)*
3. **Glasses Attachment Mechanics:** Clip-on to VITURE Pro 2 temple/nose-bridge vs. magnetic mount near the inner lens shroud?
