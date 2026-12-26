# IC Proposals, Spec Sheets & Component Trade-Off Analysis

**Status:** Draft v0.3 — Updated with Spec Sheets, Datasheet Links, Estimated Cost & Power Draw  
**Target Companion App:** [AndBlink](https://github.com/E-Leask/AndBlink) (Android 15–17)  
**Primary Glasses Use Case:** VITURE Pro 2 XR Display Glasses (USB-C DP Alt Mode + USB 2.0)

---

## 1. Design Requirements Summary

| Requirement | Priority | Target / Constraint |
|---|---|---|
| **Monocular eye viewing & singular blink onset** | Core | Direct NIR observation of **1 eye**; ultra-low-latency `BLINK_OCCLUDED` trigger (< 20 ms USB / < 35 ms BLE) so the screen snaps **while the eyelid is closed**; high precision to avoid false open-eye snaps |
| **3DoF head tracking → closest integer-pixel snap** | Core | **Reuses VITURE Pro 2's built-in 6-axis IMU (`VID 0x35CA`)** directly on Android — no custom IMU IC needed on Module A! Android correlates `BLINK_OCCLUDED` timestamp (`CMD_TIME_SYNC`) with VITURE IMU buffer and snaps `(offsetX, offsetY)` to the closest integer pixel during the blink |
| **Single USB-C splitter with VITURE Pro 2** | Nice-to-have (High Value) | Pass through 2/4-lane DP Alt Mode (1080p@120Hz / 3840×1080) + split USB 2.0 (`D+/D-`) so VITURE's built-in IMU/audio (`VID 0x35CA`) and AndBlink Blink Pod share one phone USB-C port; optional PD charge-through |
| **Bluetooth (BLE) connectivity** | Nice-to-have (Viability Check) | Exceptionally viable — Blink Pod sends only tiny 28 B blink triggers over BLE while VITURE Pro 2 stays plugged straight into the phone for DP video + onboard IMU |
| **Weight & Thermal at Glasses** | Physical | Monocular Blink Pod mounted on one temple ≤ 6 g; surface temp rise < 5 °C; IEC 62471 Exempt Group NIR eye safety |

---

## 2. Subsystem 1: Eye Viewing & Blink Sensing ICs

To fulfill *"view eye, observe blinks"*, we evaluate three optical sensing modalities: **Miniature NIR CMOS Cameras** (true imaging), **Multi-Zone Time-of-Flight (ToF)** (coarse depth map), and **IR Reflective Proximity ICs** (single-channel non-imaging).

### 2.1 Candidate Comparison

| IC / Sensor | Modality | Resolution / Rate | Interface | Est. Power Draw | Est. Cost (1-off / 100-qty) | Package / Optics | Eye-Viewing Capability | Key Pros & Cons |
|---|---|---|---|---|---|---|---|---|
| [**Himax HM0360**](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm0360/) *(Recommended Target)* | Monochrome BSI CMOS (NIR-capable) | 640×480 (VGA) up to 60 FPS; QVGA/QQVGA higher | 1/4/8-bit Parallel, SPI, MIPI | **~14 mW** @ VGA 60 FPS (~0.4 mW AoS) | **~$8–12 / $3.50–5** *(w/ lens module)* | CSP / miniature lens module (~3.5×3.5 mm) | **Full eye image** (eyelid contour, aperture, future gaze) | **Pro:** Ultra-low power, built-in motion/ROI wake, great 850/940 nm QE. **Con:** Rolling shutter; module sourcing via partner/breakout (Seeed/SparkFun). |
| [**OmniVision OV7251**](https://www.ovt.com/products/ov7251/) *(Recommended High-Speed)* | Monochrome **Global Shutter** CMOS | 640×480 up to 100–120 FPS (higher in ROI) | MIPI CSI-2 (1-lane) | **~60–110 mW** | **~$12–18 / $5–8** *(w/ M5/M6 lens)* | CSP + M5/M6 miniature lens | **Full eye image** (zero motion blur on fast blinks/saccades) | **Pro:** Proven in open-source eye trackers (EyeTrackVR / Pupil Labs); 120 FPS catches exact blink velocity. **Con:** MIPI CSI-2 only (limits MCU choice); higher power than HM0360. |
| [**Himax HM01B0**](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm01b0/) ([PDF](https://raw.githubusercontent.com/cjosephson/backcam/master/hardware/datasheets/HM01B0_DS_preliminary_v06.pdf)) | Ultra-Low-Power Monochrome CMOS | 320×320 @ 30–60 FPS | 1/4/8-bit Parallel, SPI | **< 2 mW** @ QVGA 30 FPS | **~$6–10 / $2.50–4** *(w/ lens module)* | Tiny CSP / miniature lens | **Full eye image** (compact) | **Pro:** Lowest-power true camera; easy 8-bit DVP/SPI hookup to ESP32-S3 or nRF5340. **Con:** Lower 940 nm QE than BSI HM0360; 30–60 FPS cap. |
| **GalaxyCore GC0308** / [**OmniVision OV2640**](https://www.ovt.com/products/ov2640/) ([PDF](https://www.uctronics.com/download/cam_module/OV2640DS.pdf)) *(Proto Only)* | General-purpose CMOS (RGB/YUV, IR-cut removed) | 640×480 / 1600×1200 (25–60 FPS QQVGA) | 8-bit DVP Parallel | **~80–150 mW** | **~$2–5 / $1–2** *(flex module)* | Cheap 6–8 mm flex modules | **Full eye image** | **Pro:** Widely available on XIAO ESP32S3 Sense & EyeTrackVR kits. **Con:** High power, warm near face, rolling shutter, larger module; **prototyping only**. |
| [**STMicroelectronics VL53L5CX**](https://www.st.com/resource/en/datasheet/vl53l5cx.pdf) | 8×8 Multi-Zone Direct ToF (940 nm VCSEL) | 64 zones @ 15 Hz, or 16 zones (4×4) @ 60 Hz | I²C (1 MHz) | **~15–40 mW avg** (~200 mW peak) | **~$5.50 / $3.20** | 6.4 × 3.0 × 1.5 mm LGA | Coarse depth grid (no eye image) | **Pro:** Immune to ambient visible light; no external LED/lens needed; Class 1 eye-safe. **Con:** 15–60 Hz limits fine blink edge precision; larger footprint. |
| [**Vishay VCNL4040**](https://www.vishay.com/docs/84274/vcnl4040.pdf) / [**VCNL36825T**](https://www.vishay.com/docs/80235/vcnl36825t.pdf) | Single-Channel 940 nm IR Proximity + ALS | 1 value up to ~200–400 Hz | I²C | **< 1 mW** (pulsed) | **~$1.80–2.50 / $0.90–1.40** | 4.0×2.0 mm (4040) / 1.6×1.2 mm (36825T) | **None** (1D reflectance waveform) | **Pro:** Tiny, µA-class power, < 3 ms latency, zero CV needed. **Con:** Cannot truly "view" the eye; vulnerable to glasses slip, cheek movement, sunlight saturation, and false triggers. |

### 2.2 NIR Illumination & Optical Filter Pairing (for Camera Options)
- **Preferred 940 nm Emitter:** [**ams OSRAM SFH 4043**](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4043) — 940–950 nm **0402 CHIPLED** (`1.0 × 0.5 × 0.45 mm`), **140° wide viewing angle**, **~1–5 mW avg** (strobed @ ≤ 5 mA per [ADR-005](decisions/ADR-005-nir-eye-safety.md)), **~$0.45 / $0.18**. Completely invisible to the human eye (zero faint red glow). Requires a BSI/NIR-sensitive sensor like **HM0360** or **OV7251**.
- **850 nm Prototyping Alternative:** [**ams OSRAM SFH 4053**](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4053) — 850–860 nm **0402 CHIPLED** (`1.0 × 0.5 × 0.45 mm`, **140° wide viewing angle**), **~1–5 mW avg**, **~$0.45 / $0.18**. Offers ~1.8–2.2× higher silicon QE on lower-cost Rev A sensors (GC0308/OV2640/HM01B0) at the cost of a faint red dot visible in dark rooms. *(Avoid narrow-lens emitters like SFH 4059 [1206, 20°] near the eye because narrow beams concentrate corneal/retinal irradiance.)*
- **Bandpass Filter:** Narrow 850 nm or 940 nm (±25 nm) IR-pass filter integrated into the miniature lens stack to reject outdoor sunlight and display-glasses stray visible light.
- **Hardware Eye-Safety Circuit:** Fixed hardware current-limiting resistor/driver + exposure-synced strobe + hardware duty-cycle watchdog (see [ADR-005](decisions/ADR-005-nir-eye-safety.md)).

### 2.3 Eye Sensing Recommendation
- **Rev A (Prototype):** **GC0308 / OV2640 (IR-cut removed) or HM01B0** with **SFH 4053** (850 nm) or **SFH 4043** (940 nm) — instant off-the-shelf bench validation with ESP32-S3.
- **Rev B (Target Production):** **Himax HM0360** + **SFH 4043** (best balance of 60 FPS VGA, 940 nm BSI sensitivity, tiny size, and ~14 mW power) — or **OV7251** if 100–120 FPS global-shutter speed is prioritized on a MIPI-capable MCU.

---

## 3. Subsystem 2: Compute & Connectivity MCU Proposals

Because 3DoF head tracking is handled by the **VITURE Pro 2's onboard IMU** ([ADR-004](decisions/ADR-004-imu-3dof-selection.md)), the Blink Pod MCU only needs to capture monocular eye frames, run real-time blink occlusion detection (< 10–15 ms), maintain `CMD_TIME_SYNC`, and emit tiny 28-byte `EVT_BLINK` packets over **USB 2.0** and/or **BLE 5.x**.

### 3.1 Candidate Comparison

| MCU / SoC | CPU / AI Acceleration | Camera Interface | USB | Wireless | Est. Power Draw | Est. Cost (1-off / 100-qty) | Ecosystem & Best Fit |
|---|---|---|---|---|---|---|---|
| [**Espressif ESP32-S3**](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf) *(Recommended Rev A)* | Dual Xtensa LX7 @ 240 MHz + SIMD (`ESP-NN`, `ESP-DSP`), up to 8 MB PSRAM | **Native 8/16-bit LCD/CAM DVP** | **Native USB 2.0 FS OTG** | **BLE 5.0 + Wi-Fi 4** | **~180–350 mW** *(~250–500 mW w/ cam)* | **~$3.50 / $2.20** *([XIAO Sense](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) ~$14)* | Mature (ESP-IDF / Arduino). **Rev A Dual-Transport Prototype** & wired USB-powered Rev B; Wi-Fi makes eye-camera aiming effortless. |
| [**Himax WiseEye2 HX6538**](https://www.himax.com.tw/products/wiseeye-ai-sensing/wiseeye2-ai-processor/) *(Recommended Production Vision)* | Dual Arm Cortex-M55 @ 400 MHz + **Arm Ethos-U55 microNPU** | **Native MIPI CSI-2 + Parallel** (HM0360/HM01B0) | None native (SPI/UART bridge) | None native | **~1.2–15 mW** *(~1 µA sleep)* | **~$6–8 / $3.50–5** *([Grove AI V2](https://wiki.seeedstudio.com/grove_vision_ai_v2/) ~$16)* | Good (TFLM / Seeed SDK). **Ultra-low-power production vision engine** paired with `nRF52840`/`nRF54L15` for USB + BLE. |
| [**Nordic nRF5340**](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/keyfeatures_html5.html) | Dual Arm Cortex-M33 (128 MHz App + 64 MHz Net) | SPI/QSPI only (no DVP/MIPI) | **Native USB 2.0 FS** | **BLE 5.3 (2M PHY)** | **~15–40 mW** *(~1 µA sleep)* | **~$6.50 / $4.20** | Excellent (Zephyr / nRF Connect SDK). Best single-chip MCU for **VCNL4040 / VL53L5CX** or **HM01B0 over QSPI**; strong companion to HX6538. |
| [**Nordic nRF52840**](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/keyfeatures_html5.html) / [**nRF54L15**](https://docs.nordicsemi.com/r/bundle/ps_nrf54l15/page/keyfeatures_html5.html) | Cortex-M4F (64 MHz) / Cortex-M33 (128 MHz) | SPI only | **USB 2.0 FS** (`nRF52840`; `nRF54L15` has no USB) | **BLE 5.3 / 5.4** | **~10–25 mW** *(~1 µA sleep)* | **~$4.80 / $2.80** (`52840`) · **~$3.50 / $2.00** (`54L15`) | Excellent (Zephyr). **Companion transport bridge** (`nRF52840` gives both USB 2.0 FS and BLE 5.3 alongside `HX6538`). |
| [**STMicroelectronics STM32H743**](https://www.st.com/resource/en/datasheet/stm32h743zi.pdf) / [**STM32N657**](https://www.st.com/resource/en/datasheet/stm32n657x0.pdf) | Cortex-M7 (480 MHz) / Cortex-M55 + NPU (STM32N6) | **DCMI / MIPI CSI-2** (OV7251 direct) | **USB 2.0 HS / FS** | None | **~120–350 mW** | **~$11–16 / $7–11** | Strong (STM32Cube / Zephyr). High-speed **wired-only** 120 FPS OV7251 vision. |
| [**Raspberry Pi RP2350**](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | Dual Cortex-M33 @ 150 MHz + PIO state machines | PIO-emulated 8-bit DVP/SPI | **Native USB 2.0 FS** | None | **~40–100 mW** | **~$1.10 / $0.80** | Great (Pico SDK). Lowest-cost wired-only MCU for HM01B0/HM0360 over PIO; lacks BLE and vector/NPU acceleration. |

### 3.2 Transport Viability: USB-C vs. Bluetooth Low Energy (BLE)

| Metric | Wired USB 2.0 (via Inline Splitter) | Bluetooth Low Energy (BLE 5.0/5.3, 2M PHY) |
|---|---|---|
| **Blink-Occluded Trigger Latency** | **1–2 ms transport** (~19–41 ms total occlusion-to-OLED @ 120 Hz) | **7.5–15 ms transport** (~30–54 ms total occlusion-to-OLED @ 120 Hz — still fits inside ~60–150 ms closed-eye window!) |
| **Wire / Radio Traffic** | Tiny 28 B `EVT_BLINK` (~12–20 pkt/min) + 1 Hz health | Tiny 28 B `EVT_BLINK` (~12–20 pkt/min) + 1 Hz health (negligible BLE radio duty!) |
| **3DoF IMU Source** | VITURE Pro 2 onboard IMU (`0x35CA`) via Splitter Hub Port 1 | VITURE Pro 2 onboard IMU (`0x35CA`) directly over phone's USB-C port |
| **Power / Battery on Glasses** | **Zero battery!** Bus-powered from phone VBUS (~0.1–0.4 W) | Requires onboard LiPo (~100–200 mAh, +4–6 g); ~2–2.5 hrs on ESP32-S3, **30–40 hrs** on HX6538+nRF |
| **VITURE Pro 2 Compatibility** | Requires custom DP Alt Mode + USB 2.0 splitter PCB (Phase 2) | **100% immediate Day-1 compatibility** with VITURE Pro 2 & any VITURE charging adapter |
| **Android Permissions** | `android.hardware.usb.host` (USB permission prompt once per VID/PID) | `BLUETOOTH_CONNECT` / `BLUETOOTH_SCAN` (standard Android BLE GATT) |

**Verdict:** Dropping the custom IMU makes **BLE even stronger** — Module A only sends tiny blink triggers (~0.3 pkt/s), while VITURE Pro 2's USB-C cable handles DP video and onboard 3DoF IMU directly. **USB 2.0 via the inline splitter** remains the ideal daily-use wired target for the tightest closed-eye timing margin (~1–2 ms transport) and zero battery on the glasses. Using a **dual-transport MCU** (`ESP32-S3` in Rev A; `HX6538 + nRF52840` in Rev C) supports both seamlessly.

---

## 4. Subsystem 3: 3DoF Head-Tracking IMU (VITURE Pro 2 Onboard — Zero Custom IC!)

Per **[ADR-004](decisions/ADR-004-imu-3dof-selection.md)**, AndBlink-Hardware **does not integrate a custom IMU IC** on Module A (**$0 added BOM, 0 mW added pod power**):

- **Primary 3DoF Source:** **VITURE Pro 2 built-in 6-axis IMU + magnetometer**, factory-aligned to the display chassis and exposed over USB 2.0 HID (`VID 0x35CA`, `PID 0x1301`, Protocol V2 `0x0301`/`0x7308` @ 240 Hz pose — verified directly in `AndBlink` Iteration 0!).
- **Architectural Consequence:**
  - Eliminates IMU BOM cost (~$4–5), SPI/I²C PCB traces, SFLP/ZUPT firmware, and rigid temple-mounting angle calibration (`q_mount`).
  - Makes **non-destructive USB 2.0 passthrough on Port 1 of Module B** a hard requirement so VITURE's `0x35CA` HID interface stays live in wired splitter mode.
- **Archived Custom IMU Evaluations (for Future Non-IMU Glasses or Video-Only Dongles):** If a future revision requires an onboard IMU on Module A, the full trade-off matrix comparing [**STMicroelectronics LSM6DSV16X**](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf) (~2.1 mW, ~$4.20 / $2.50), [**TDK ICM-45686**](https://invensense.tdk.com/products/motion-tracking/6-axis/icm-45686/) (~2.5–4.0 mW, ~$4.80 / $2.90), CEVA BNO086, ICM-42688-P, and BMI270 is preserved in git commit [`ffcad27`](https://github.com/E-Leask/AndBlink-Hardware/commit/ffcad27).

---

## 5. Subsystem 4: Inline USB-C DP Alt Mode + USB 2.0 Splitter ICs (VITURE Pro 2)

### 5.1 Electrical Reality of VITURE Pro 2 over USB-C
VITURE Pro 2 connects to an Android phone over USB-C using:
- **DisplayPort Alt Mode** on the 4 high-speed differential pairs (`TX1/RX1/TX2/RX2`) + `SBU1/SBU2` (AUX channel) — 2-lane or 4-lane HBR2/HBR3 supporting 1080p@120Hz or 3840×1080@60–120Hz.
- **USB 2.0 (`D+`/`D-`)** — completely separate copper pair from the DP lanes! Carries glasses audio, electrochromic dimming, brightness controls, and native IMU HID (`VID 0x35CA`).
- **VBUS (`5V`, ~2–4 W)** + **`CC1`/`CC2`** — bus-powers the glasses and negotiates DP Alt Mode entry.

Because **USB 2.0 is electrically independent of the DisplayPort high-speed lanes**, the splitter **never touches or decodes video**. It only needs to:
1. Negotiate USB-C PD + DP Alt Mode cleanly between Phone (UFP) and VITURE Glasses (DFP) — preserving **Phone = USB Data Host (DFP)** even when charging!
2. Pass/mux/redrive the 4 high-speed DP lanes + SBU AUX lines with 85 Ω controlled impedance.
3. Fan out the single `D+/D-` pair through a tiny **USB 2.0 High-Speed Hub IC** to **Port 1 (VITURE Glasses)** and **Port 2 (AndBlink Blink Pod)**.

### 5.2 Candidate ICs by Sub-Block

#### A. USB-C PD & DP Alt Mode Controller
| IC | Ports | Est. Power Draw | Est. Cost (1-off / 100-qty) | Key Capabilities | Pros & Cons for Open Hardware |
|---|---|---|---|---|---|
| [**Texas Instruments TPS65988**](https://www.ti.com/product/TPS65988) ([PDF](https://www.ti.com/lit/ds/symlink/tps65988.pdf)) *(Recommended Open-Hardware Choice)* | Dual-Port PD 3.0 | **~30–80 mW** *(logic; + FET loss during PD charge)* | **~$6.50 / $4.00** | Integrated 20V/5A bidirectional power switches, OVP/UVP/RCP, full DP Alt Mode, I²C/GPIO mux control | **Pro:** Public datasheet, TI Application Customizer GUI, DigiKey/Mouser stock, proven reference designs. **Con:** Larger QFN-56 + external SPI flash; overkill if charge-through is omitted. |
| [**VIA Labs VL105**](https://www.via-labs.com/product_show.php?id=97) / [**VL103-Q4**](https://www.via-labs.com/product_show.php?id=91) | 1 UFP + 1–2 DFP (PD 3.0/3.2) | **~30–60 mW** | **~$2.50–3.50 / $1.50–2.20** | Purpose-built for USB-C DP Alt-Mode charge-through dongles; integrated SBU switch & USB Billboard | **Pro:** Very high integration, minimal BOM, built specifically for phone→glasses charging splitters. **Con:** Full datasheets and firmware tools require NDA with VIA Labs. |
| [**Parade / Fresco Logic FL7102**](https://www.paradetech.com/products/usb-c-ip/fl7102/) | Dual-Port PD 3.0 | **~30–60 mW** | **~$2.50–3.50 / $1.50–2.20** | Integrated TCPC + PHY + AUX switch + VCONN + Billboard | **Pro:** Proven inside commercial XR glasses charging splitters (VITURE/XREAL class adapters). **Con:** NDA-gated documentation/firmware for small-volume DIY. |
| [**Infineon EZ-PD CCG6DF**](https://www.infineon.com/part/CYPD6227-96BZXI) (`CYPD6227`) | Dual-Port PD 3.0 | **~40–90 mW** | **~$5.50 / $3.30** | Cortex-M0 core, 20V-tolerant CC/SBU switches, integrated VBUS fault protection & USB 2.0 analog mux | **Pro:** Public datasheets & ModusToolbox SDK, strong fault protection. **Con:** Steeper firmware customization curve than TI GUI. |

#### B. High-Speed DP Alt Mode Crossbar Mux / Redriver
| IC | Type | Bandwidth | Est. Power Draw | Est. Cost (1-off / 100-qty) | Pros & Cons |
|---|---|---|---|---|---|
| [**TI TUSB1046A-DCI**](https://www.ti.com/product/TUSB1046A-DCI) ([PDF](https://www.ti.com/lit/ds/symlink/tusb1046a-dci.pdf)) *(Recommended)* | Active Linear Redriver + Crossbar Mux | Up to **DP 1.4 HBR3 (8.1 Gbps/lane)** + USB 3.1 Gen 2 | **~220–350 mW** *(4-lane DP active)* | **~$5.20 / $3.10** | **Pro:** Compensates connector + PCB insertion loss so 1080p@120Hz / 3840×1080 stays rock-solid even with phone cases/cables; public datasheet; I²C/pin-strap EQ. **Con:** Highest redriver power & cost. |
| [**TI TUSB546-DCI**](https://www.ti.com/product/TUSB546-DCI) ([PDF](https://www.ti.com/lit/ds/symlink/tusb546-dci.pdf)) | Active Linear Redriver + Mux | Up to **DP 1.4 HBR2/HBR3** (5.4–8.1 Gbps) | **~180–280 mW** *(4-lane DP active)* | **~$4.20 / $2.50** | **Pro:** Slightly lower cost/power alternative to TUSB1046A with identical HBR3 DP support. |
| [**TI HD3SS460**](https://www.ti.com/product/HD3SS460) ([PDF](https://www.ti.com/lit/ds/symlink/hd3ss460.pdf)) | Passive Crossbar Mux | Up to 5.4–8.1 Gbps (loss-dependent) | **~1–5 mW** | **~$1.80 / $1.00** | **Pro:** Ultra-low power & low cost. **Con:** Zero signal equalization — risks blackouts or link drops at 120 Hz / HBR3 if cable losses are high. |

#### C. USB 2.0 High-Speed Hub IC (Splits `D+/D-` to VITURE + AndBlink Pod)
| IC | Downstream Ports | Package | Est. Power Draw | Est. Cost (1-off / 100-qty) | Pros & Cons |
|---|---|---|---|---|---|
| [**Microchip USB2512B**](https://www.microchip.com/en-us/product/USB2512B) ([PDF](https://ww1.microchip.com/downloads/en/DeviceDoc/00001692C.pdf)) *(Recommended)* | 2 ports (exact match: Glasses + Blink Pod!) | QFN-36 (6×6 mm) | **~50–100 mW** | **~$2.90 / $1.70** | **Pro:** Industry-standard reliability, zero-firmware pin-strap config, clean ESD/overcurrent support, public datasheet, DigiKey stock. |
| **Terminus FE1.1s** ([PDF](https://cdn-shop.adafruit.com/product-files/2991/FE1.1s+Data+Sheet+(Rev.+1.0).pdf)) | 4 ports | SSOP-28 / QFN-28 | **~70–110 mW** | **~$0.90 / $0.45** | **Pro:** Ubiquitous, tiny BOM (12 MHz crystal + passives). **Con:** 2 unused downstream ports; slightly less robust ESD than Microchip. |
| **CoreChips SL2.1A** | 4 ports | SOP-16 | **~50–90 mW** | **~$0.45 / $0.20** | **Pro:** No external crystal needed, trivial hand-soldering for prototypes. **Con:** Lower signal margin / older silicon; prototype use only. |

---

## 6. End-to-End Reference BOM Stacks

To make component decisions actionable across development phases, we propose three complete stacks:

| Stack | Target Phase | Eye Sensor + LED | Compute / Radio MCU | 3DoF IMU | USB-C Splitter (Module B) | Est. Power Draw | Est. BOM (1-off / 100-qty) |
|---|---|---|---|---|---|---|---|
| **Stack 1: Rapid Prototype** *(Recommended Start)* | **Phase 1 (Rev A)** | **GC0308 / OV2640** (IR-cut removed) or **HM01B0** + **SFH 4053** / **SFH 4043** LED | **ESP32-S3** (single [**Seeed XIAO ESP32S3 Sense**](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/)) | **VITURE Pro 2 Onboard (`0x35CA`)** | *Deferred* — Blink Pod on **BLE 5.0**, Glasses direct USB-C | **~270–480 mW** (Pod) | **~$16–22** (1 board + LED/resistor!) |
| **Stack 2: Wired Single-Cable Production** *(Recommended Target)* | **Phase 2 (Rev B)** | **Himax HM0360** + **SFH 4043** (940 nm) + 940 nm bandpass lens | **ESP32-S3-FN8** (or **STM32H743** if wired-only) | **VITURE Pro 2 Onboard (`0x35CA`)** via Hub Port 1 | **TI TPS65988** + **TUSB1046A-DCI** + **Microchip USB2512B** + **TPD4E05U06** (+ optional 65W PD Charge-In) | **~210–350 mW** (Pod) + **~350–530 mW** (Splitter) | **~$34–46 / $15–22** |
| **Stack 3: Ultra-Low-Power Wireless** *(Future Battery-First)* | **Phase 3 (Rev C)** | **Himax HM0360** + **SFH 4043** (940 nm) | **Himax HX6538 (WE2)** + **Nordic nRF52840** (BLE 5.3 + USB) | **VITURE Pro 2 Onboard (`0x35CA`)** | Optional (same Module B via USB port when tethered) | **~12–25 mW** (Pod; ~30–40 hrs on 150 mAh LiPo) | **~$26–34 / $12–17** (Pod only) |

---

## 7. Open Questions Before PCB Capture
1. **Left vs. Right Eye Temple Mount:** Monocular sensing is confirmed as the baseline — should the Rev A mechanical clip target the **right temple** or **left temple** (avoiding VITURE Pro 2's magnetic cable side)? *(No IMU orientation math needed anymore — purely mechanical comfort!)*
2. **PD Charge-Through on Module B:** Should the inline USB-C splitter include a 3rd USB-C **45–65 W PD Charge-In** port (replacing a separate VITURE charging adapter), or stay a minimal 2-port inline dongle? *(Recommended: Include PD Charge-In since TPS65988 already handles dual-port PD natively.)*
3. **Glasses Attachment Mechanics:** Clip-on to VITURE Pro 2 temple/nose-bridge vs. magnetic mount near the inner lens shroud?

---

## 8. Individual IC Spec Sheets & Datasheet Directory

Quick engineering reference consolidating key electrical specs, packages, estimated power draw, unit cost (1-off / 100-qty), and official links for every IC evaluated in this proposal.

### 8.1 Eye Sensors & Near-Infrared (NIR) Emitters
| Part Number | Manufacturer | Supply / Interface | Package | Est. Power Draw | Est. Cost (1-off / 100-qty) | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|---|---|
| **HM0360** | Himax | 1.8 V / 2.8 V; 1/4/8-bit Parallel, SPI, MIPI | CSP (3.6 µm BSI pixel) | ~14 mW @ VGA 60 FPS (~0.4 mW AoS) | ~$8–12 / $3.50–5 *(module)* | 640×480 mono BSI, AoS motion wake, strong 850/940 nm QE | [Product Page](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm0360/) *(Full DS via Himax / Seeed)* |
| **OV7251** | OmniVision | 1.8 V / 2.8 V; 1-lane MIPI CSI-2 + SCCB | CSP-42 (3.0 µm pixel) | ~60–110 mW @ 100–120 FPS | ~$12–18 / $5–8 *(module)* | 640×480 mono **global shutter**, 100–120 FPS VGA, zero rolling-shutter blur | [Product Page](https://www.ovt.com/products/ov7251/) *(Full DS via OmniVision)* |
| **HM01B0** | Himax | 1.8 V / 2.8 V; 1/4/8-bit Parallel, SPI | CSP-48 (3.6 µm pixel) | < 2 mW @ QVGA 30 FPS | ~$6–10 / $2.50–4 *(module)* | 320×320 mono, hardware motion interrupt | [Product Page](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm01b0/) · [Preliminary DS (PDF)](https://raw.githubusercontent.com/cjosephson/backcam/master/hardware/datasheets/HM01B0_DS_preliminary_v06.pdf) |
| **OV2640** | OmniVision | 1.3 V / 2.8 V; 8-bit DVP + SCCB | CSP-38 (2.2 µm pixel) | ~80–150 mW | ~$2–5 / $1–2 *(module)* | 2 MP UXGA (30–60 FPS subsampled), proto only | [Product Page](https://www.ovt.com/products/ov2640/) · [Datasheet (PDF)](https://www.uctronics.com/download/cam_module/OV2640DS.pdf) |
| **GC0308** | GalaxyCore | 1.8 V / 2.8 V; 8-bit DVP + I²C | CSP-25 (3.6 µm pixel) | ~80–120 mW | ~$2–4 / $1–1.50 *(module)* | 640×480 VGA, ultra-cheap flex modules (proto only; remove IR-cut) | Distributor / LCSC (`GC0308`) |
| **VL53L5CX** | STMicroelectronics | 2.8 V / 3.3 V; I²C (1 MHz) | Optical LGA-16 (6.4×3.0×1.5 mm) | ~15–40 mW avg (~200 mW peak) | ~$5.50 / $3.20 | 8×8 ToF @ 15 Hz or 4×4 @ 60 Hz, 940 nm Class 1 VCSEL, 63° FoV | [Datasheet DS13754 (PDF)](https://www.st.com/resource/en/datasheet/vl53l5cx.pdf) |
| **VCNL4040** | Vishay | 2.5–3.6 V; I²C (400 kHz) | SMD-8 (4.0×2.0×1.1 mm) | < 1 mW avg | ~$1.80 / $0.90 | 940 nm IR proximity + ALS, 16-bit ADC, interrupt output | [Product Page](https://www.vishay.com/en/product/84274/) · [Datasheet (PDF)](https://www.vishay.com/docs/84274/vcnl4040.pdf) |
| **VCNL36825T** | Vishay | 2.6–3.6 V; I²C (400 kHz) | SMD-6 (1.6×1.2×0.5 mm) | < 0.5 mW avg (~6.6 µA standby) | ~$2.50 / $1.40 | Ultra-miniature 940 nm VCSEL proximity sensor, 12-bit | [Product Page](https://www.vishay.com/en/product/80235/) · [Datasheet (PDF)](https://www.vishay.com/docs/80235/vcnl36825t.pdf) |
| **SFH 4043** | ams OSRAM | `V_F ≈ 1.45 V`; limit ≤ 5 mA per ADR-005 | **0402 CHIPLED** (1.0×0.5×0.45 mm) | ~1–5 mW avg (strobed) | ~$0.45 / $0.18 | **940–950 nm**, **140° wide viewing angle**, flat-top (eye-safe preferred) | [Product Page & Datasheet](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4043) |
| **SFH 4053** | ams OSRAM | `V_F ≈ 1.5 V`; limit ≤ 5 mA per ADR-005 | **0402 CHIPLED** (1.0×0.5×0.45 mm) | ~1–5 mW avg (strobed) | ~$0.45 / $0.18 | **850–860 nm**, **140° wide viewing angle**, higher silicon QE for Rev A | [Product Page & Datasheet](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4053) |

### 8.2 Compute & Connectivity MCUs / Dev Modules
| Part Number | Manufacturer | Supply / Core | Package | Est. Power Draw | Est. Cost (1-off / 100-qty) | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|---|---|
| **ESP32-S3** | Espressif | 3.0–3.6 V; Dual Xtensa LX7 @ 240 MHz + SIMD | QFN-56 (7×7 mm) | ~180–350 mW active | ~$3.50 / $2.20 | Native 8/16-bit DVP, USB 2.0 FS OTG, BLE 5.0 + Wi-Fi 4, octal PSRAM | [Product Page](https://www.espressif.com/en/products/socs/esp32-s3) · [Datasheet (PDF)](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf) |
| **XIAO ESP32S3 Sense** | Seeed Studio | 5 V USB / 3.7 V LiPo; ESP32-S3R8 | 21×17.8 mm dev module | ~270–480 mW (w/ cam + BLE) | ~$14 / ~$12 | Plug-and-play Rev A board: 8 MB PSRAM, camera flex, LiPo charger | [Wiki & Hardware Docs](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) |
| **HX6538 (WiseEye2)** | Himax | 1.8 V / 3.3 V; Dual Cortex-M55 @ 400 MHz + **Ethos-U55** | BGA / WLCSP | ~1.2–15 mW inference (~1 µA sleep) | ~$6–8 / $3.50–5 | Always-on endpoint vision NPU, native MIPI CSI-2 & HM0360/HM01B0 | [Product Page](https://www.himax.com.tw/products/wiseeye-ai-sensing/wiseeye2-ai-processor/) · [Grove AI V2 Wiki](https://wiki.seeedstudio.com/grove_vision_ai_v2/) |
| **nRF5340** | Nordic Semi | 1.7–5.5 V; Dual Cortex-M33 (128 + 64 MHz) | aQFN-94 (7×7 mm) / WLCSP | ~15–40 mW active (~1 µA sleep) | ~$6.50 / $4.20 | Native USB 2.0 FS, BLE 5.3 (2M PHY), QSPI 96 MHz, Zephyr RTOS | [Product Specification](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/keyfeatures_html5.html) |
| **nRF52840** | Nordic Semi | 1.7–5.5 V; Cortex-M4F @ 64 MHz | aQFN-73 / QFN-48 | ~10–25 mW active (~1 µA sleep) | ~$4.80 / $2.80 | Native USB 2.0 FS + BLE 5.3; ideal transport bridge alongside HX6538 | [Product Specification](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/keyfeatures_html5.html) |
| **nRF54L15** | Nordic Semi | 1.7–3.6 V; Cortex-M33 @ 128 MHz + RISC-V | QFN-48 / WLCSP | ~8–18 mW active (< 1 µA sleep) | ~$3.50 / $2.00 | Next-gen ultra-low-power BLE 5.4 (no native USB — wireless-only) | [Product Specification](https://docs.nordicsemi.com/r/bundle/ps_nrf54l15/page/keyfeatures_html5.html) |
| **STM32H743** | STMicroelectronics | 1.62–3.6 V; Cortex-M7 @ 480 MHz | LQFP / UFBGA / TFBGA | ~120–280 mW active | ~$11 / $7.50 | 14-bit DCMI parallel camera, USB 2.0 OTG FS/HS, 1 MB RAM | [Datasheet DS12110 (PDF)](https://www.st.com/resource/en/datasheet/stm32h743zi.pdf) |
| **STM32N657** | STMicroelectronics | 1.8 V / 3.3 V; Cortex-M55 @ 800 MHz + Neural-ART NPU | VFBGA | ~150–350 mW active | ~$15–16 / $10–11 | Native MIPI CSI-2 + ISP (OV7251 120 FPS direct), 600 GOPS NPU | [Datasheet DS14791 (PDF)](https://www.st.com/resource/en/datasheet/stm32n657x0.pdf) |
| **RP2350** | Raspberry Pi | 1.8–3.3 V; Dual Cortex-M33 / Hazard3 @ 150 MHz | QFN-60 / QFN-80 | ~40–100 mW active | ~$1.10 / $0.80 | 12× PIO state machines (custom DVP/SPI capture), USB 2.0 FS, 520 KB SRAM | [Datasheet (PDF)](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) |

### 8.3 USB-C DP Alt Mode Splitter, Hub & ESD Protection ICs (Module B)
| Part Number | Manufacturer | Supply / Function | Package | Est. Power Draw | Est. Cost (1-off / 100-qty) | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|---|---|
| **TPS65988** | Texas Instruments | 3.3 V + 5–20 V VBUS; Dual-Port USB-C PD 3.0 | QFN-56 (7×7 mm) | ~30–80 mW *(logic)* | ~$6.50 / $4.00 | Two integrated 20 V / 5 A bidirectional FET switches, DP Alt Mode, DRP/FRS | [Product Folder](https://www.ti.com/product/TPS65988) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/tps65988.pdf) |
| **VL105** | VIA Labs | 3.3 V / VBUS; DP Alt-Mode & PD 3.0/3.2 | QFN-60 (7×7 mm) | ~30–60 mW | ~$3.00–3.50 / $1.80–2.20 | 1 UFP + 2 DRP DFPs, charge-through, integrated SBU switch & Billboard *(NDA)* | [Product Overview](https://www.via-labs.com/product_show.php?id=97) |
| **VL103-Q4** | VIA Labs | 3.3 V / VBUS; DP Alt-Mode & PD 3.0 | QFN-48 (6×6 mm) | ~30–50 mW | ~$2.50 / $1.50 | Compact dongle PD + DP Alt-Mode controller with SBU switch *(NDA)* | [Product Overview](https://www.via-labs.com/product_show.php?id=91) |
| **FL7102** | Parade / Fresco Logic | 3.3 V / VBUS; Dual-Port PD 3.0 TCPC | QFN-40 / QFN-48 | ~30–60 mW | ~$2.50–3.50 / $1.50–2.20 | Integrated TCPC + PHY + AUX switch + VCONN + Billboard *(NDA)* | [Product Page](https://www.paradetech.com/products/usb-c-ip/fl7102/) |
| **EZ-PD CCG6DF** (`CYPD6227`) | Infineon | 3.3 V / 5–20 V; Dual-Port USB-C PD 3.0 | BGA-96 (6×6 mm) | ~40–90 mW | ~$5.50 / $3.30 | Cortex-M0, 20 V-tolerant CC/SBU switches, integrated VBUS fault switches | [Product Page & Datasheet](https://www.infineon.com/part/CYPD6227-96BZXI) |
| **TUSB1046A-DCI** | Texas Instruments | 3.3 V; Active DP 1.4 + USB 3.1 Crossbar Redriver | WQFN-40 (6×4 mm) | ~220–350 mW *(4-lane DP)* | ~$5.20 / $3.10 | Linear redriver up to **8.1 Gbps (HBR3)** & 10 Gbps USB, I²C/GPIO EQ | [Product Folder](https://www.ti.com/product/TUSB1046A-DCI) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/tusb1046a-dci.pdf) |
| **TUSB546-DCI** | Texas Instruments | 3.3 V; Active DP 1.4 + USB 3.1 Gen 1 Redriver | WQFN-40 (6×4 mm) | ~180–280 mW *(4-lane DP)* | ~$4.20 / $2.50 | Lower-cost/power linear redriver up to **8.1 Gbps (HBR3)** & 5 Gbps USB | [Product Folder](https://www.ti.com/product/TUSB546-DCI) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/tusb546-dci.pdf) |
| **HD3SS460** | Texas Instruments | 3.3 V; Passive USB-C DP Alt Mode Mux | WQFN-40 (6×4 mm) | ~1–5 mW | ~$1.80 / $1.00 | Passive bidirectional 4-lane crossbar switch (no signal equalization) | [Product Folder](https://www.ti.com/product/HD3SS460) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/hd3ss460.pdf) |
| **USB2512B** | Microchip | 3.3 V; 2-Port USB 2.0 Hi-Speed Hub | SQFN-36 (6×6 mm) | ~50–100 mW | ~$2.90 / $1.70 | Exact 2-port fan-out (Port 1: VITURE `0x35CA`, Port 2: Blink Pod), Multi-TT | [Product Page](https://www.microchip.com/en-us/product/USB2512B) · [Datasheet (PDF)](https://ww1.microchip.com/downloads/en/DeviceDoc/00001692C.pdf) |
| **FE1.1s** | Terminus Tech | 3.3 V / 5 V (int. LDO); 4-Port USB 2.0 HS Hub | SSOP-28 / QFN-28 | ~70–110 mW | ~$0.90 / $0.45 | Low-cost STT 4-port hub, requires 12 MHz crystal, minimal passives | [Datasheet Rev 1.0 (PDF)](https://cdn-shop.adafruit.com/product-files/2991/FE1.1s+Data+Sheet+(Rev.+1.0).pdf) |
| **SL2.1A** | CoreChips | 5 V (int. 3.3 V LDO); 4-Port USB 2.0 HS Hub | SOP-16 | ~50–90 mW | ~$0.45 / $0.20 | Ultra-cheap crystal-less 4-port USB 2.0 hub (prototype only) | LCSC (`SL2.1A` / `C192893`) |
| **TPD4E05U06** / **ESD122** | Texas Instruments | High-Speed USB-C / DP ESD TVS Arrays | USON-10 / X2SON-5 | ~0 mW (< 1 µA) | ~$0.55 / $0.25 | Ultra-low capacitance (**0.20–0.42 pF**), IEC 61000-4-2 ±12–15 kV for HBR3 | [TPD4E05U06 (PDF)](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf) · [ESD122 (PDF)](https://www.ti.com/lit/ds/symlink/esd122.pdf) |

### 8.4 Archived Reference: Optional Onboard 3DoF IMUs *(Not Used in Current VITURE Pro 2 Baseline — See Commit `ffcad27`)*
| Part Number | Manufacturer | Supply / Interface | Package | Est. Power Draw | Est. Cost (1-off / 100-qty) | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|---|---|
| **LSM6DSV16X** | STMicroelectronics | 1.71–3.6 V; SPI / I²C / I3C | LGA-14 (2.5×3.0×0.83 mm) | ~2.1 mW (~0.65 mA w/ SFLP) | ~$4.20 / $2.50 | 6-axis IMU + **on-chip SFLP** (6-axis Game Rotation Vector quaternion) | [Datasheet DS13510 (PDF)](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf) |
| **ICM-45686** | TDK InvenSense | 1.71–3.6 V; SPI / I²C / I3C | LGA-14 (2.5×3.0×0.81 mm) | ~2.5–4.0 mW (~0.7–1.2 mA) | ~$4.80 / $2.90 | High-precision 6-axis *BalancedGyro™*, lowest yaw drift, up to 32 kHz ODR | [Product Page & Datasheet](https://invensense.tdk.com/products/motion-tracking/6-axis/icm-45686/) |
