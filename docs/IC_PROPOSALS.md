# IC Proposals, Spec Sheets & Component Trade-Off Analysis

**Status:** Draft v0.2 — Updated with Official Spec Sheets & Datasheet Links  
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

| IC / Sensor | Modality | Resolution / Rate | Interface | Active Power | Package / Optics | Eye-Viewing Capability | Key Pros & Cons |
|---|---|---|---|---|---|---|---|
| [**Himax HM0360**](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm0360/) *(Recommended Target)* | Monochrome BSI CMOS (NIR-capable) | 640×480 (VGA) up to 60 FPS; QVGA/QQVGA higher | 1/4/8-bit Parallel, SPI, MIPI | ~14 mW @ VGA 60 FPS; ~0.4 mW AoS monitor | CSP / miniature lens module (~3.5×3.5 mm) | **Full eye image** (eyelid contour, aperture, future gaze) | **Pro:** Ultra-low power, built-in motion/ROI wake, great 850/940 nm QE. **Con:** Rolling shutter; module sourcing requires partner/breakout (e.g., Seeed/SparkFun). |
| [**OmniVision OV7251**](https://www.ovt.com/products/ov7251/) *(Recommended High-Speed)* | Monochrome **Global Shutter** CMOS | 640×480 up to 100–120 FPS (higher in ROI) | MIPI CSI-2 (1-lane) | ~60–110 mW | CSP + M5/M6 miniature lens | **Full eye image** (zero motion blur on fast blinks/saccades) | **Pro:** Proven in open-source eye trackers (EyeTrackVR / Pupil Labs); 120 FPS catches exact blink velocity. **Con:** MIPI CSI-2 only (limits MCU choice); higher power than HM0360. |
| [**Himax HM01B0**](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm01b0/) ([PDF](https://raw.githubusercontent.com/cjosephson/backcam/master/hardware/datasheets/HM01B0_DS_preliminary_v06.pdf)) | Ultra-Low-Power Monochrome CMOS | 320×320 @ 30–60 FPS | 1/4/8-bit Parallel, SPI | < 2 mW @ QVGA 30 FPS | Tiny CSP / miniature lens | **Full eye image** (compact) | **Pro:** Lowest-power true camera; easy 8-bit DVP/SPI hookup to ESP32-S3 or nRF5340. **Con:** Lower 940 nm QE than BSI HM0360; 30–60 FPS cap. |
| **GalaxyCore GC0308** / [**OmniVision OV2640**](https://www.ovt.com/products/ov2640/) ([PDF](https://www.uctronics.com/download/cam_module/OV2640DS.pdf)) *(Proto Only)* | General-purpose CMOS (RGB/YUV, IR-cut removed) | 640×480 / 1600×1200 (25–60 FPS QQVGA) | 8-bit DVP Parallel | 80–150 mW | Cheap 6–8 mm flex modules | **Full eye image** | **Pro:** Widely available on XIAO ESP32S3 Sense & EyeTrackVR kits for $2–5. **Con:** High power, hot near face, rolling shutter, larger module; **prototyping only**. |
| [**STMicroelectronics VL53L5CX**](https://www.st.com/resource/en/datasheet/vl53l5cx.pdf) | 8×8 Multi-Zone Direct ToF (940 nm VCSEL) | 64 zones @ 15 Hz, or 16 zones (4×4) @ 60 Hz | I²C (1 MHz) | ~200 mW peak / ~15–40 mW avg | 6.4 × 3.0 × 1.5 mm LGA | Coarse depth grid (no eye image) | **Pro:** Immune to ambient visible light; no external LED/lens needed; Class 1 eye-safe. **Con:** 15–60 Hz limits fine blink edge precision; cannot distinguish subtle winks/gaze; larger footprint. |
| [**Vishay VCNL4040**](https://www.vishay.com/docs/84274/vcnl4040.pdf) / [**VCNL36825T**](https://www.vishay.com/docs/80235/vcnl36825t.pdf) | Single-Channel 940 nm IR Proximity + ALS | 1 value up to ~200–400 Hz | I²C | < 1 mW (pulsed) | 4.0×2.0 mm (4040) / 1.6×1.2 mm (36825T) | **None** (1D reflectance waveform) | **Pro:** Tiny, µA-class power, < 3 ms latency, zero CV needed. **Con:** Cannot truly "view" the eye; vulnerable to glasses slip, cheek movement, sunlight saturation, and false triggers. |

### 2.2 NIR Illumination & Optical Filter Pairing (for Camera Options)
- **Preferred 940 nm Emitter:** [**ams OSRAM SFH 4043**](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4043) — 940–950 nm **0402 CHIPLED** (`1.0 × 0.5 × 0.45 mm`) with a **140° wide viewing angle** (flat-top, no concentrating micro-lens → minimizes retinal hot-spot irradiance per [ADR-005](decisions/ADR-005-nir-eye-safety.md)). Completely invisible to the human eye (zero faint red glow). Requires a BSI/NIR-sensitive sensor like **HM0360** or **OV7251**.
- **850 nm Prototyping Alternative:** [**ams OSRAM SFH 4053**](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4053) — 850–860 nm **0402 CHIPLED** (`1.0 × 0.5 × 0.45 mm`, **140° wide viewing angle**). Offers ~1.8–2.2× higher silicon QE on lower-cost Rev A sensors (GC0308/OV2640/HM01B0) at the cost of a faint red dot visible in dark rooms. *(Avoid narrow-lens emitters like SFH 4059 [1206, 20°] near the eye because narrow beams concentrate corneal/retinal irradiance.)*
- **Bandpass Filter:** Narrow 850 nm or 940 nm (±25 nm) IR-pass filter integrated into the miniature lens stack to reject outdoor sunlight and display-glasses stray visible light.
- **Hardware Eye-Safety Circuit:** Fixed hardware current-limiting resistor/driver + exposure-synced strobe + hardware duty-cycle watchdog (see [ADR-005](decisions/ADR-005-nir-eye-safety.md)).

### 2.3 Eye Sensing Recommendation
- **Rev A (Prototype):** **GC0308 / OV2640 (IR-cut removed) or HM01B0** with **SFH 4053** (850 nm) or **SFH 4043** (940 nm) — instant off-the-shelf bench validation with ESP32-S3.
- **Rev B (Target Production):** **Himax HM0360** + **SFH 4043** (best balance of 60 FPS VGA, 940 nm BSI sensitivity, tiny size, and ~14 mW power) — or **OV7251** if 100–120 FPS global-shutter speed is prioritized on a MIPI-capable MCU.

---

## 3. Subsystem 2: Compute & Connectivity MCU Proposals

Because 3DoF head tracking is handled by the **VITURE Pro 2's onboard IMU** ([ADR-004](decisions/ADR-004-imu-3dof-selection.md)), the Blink Pod MCU only needs to capture monocular eye frames, run real-time blink occlusion detection (< 10–15 ms), maintain `CMD_TIME_SYNC`, and emit tiny 28-byte `EVT_BLINK` packets over **USB 2.0** and/or **BLE 5.x**.

### 3.1 Candidate Comparison

| MCU / SoC | CPU / AI Acceleration | Camera Interface | USB | Wireless | Active Vision Power | Ecosystem & Cost | Best Fit |
|---|---|---|---|---|---|---|---|
| [**Espressif ESP32-S3**](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf) *(Recommended Rev A)* | Dual Xtensa LX7 @ 240 MHz + SIMD/Vector (`ESP-NN`, `ESP-DSP`), up to 8 MB PSRAM | **Native 8/16-bit LCD/CAM DVP** | **Native USB 2.0 FS OTG** (HID / CDC / Vendor) | **BLE 5.0 + Wi-Fi 4** | ~250–500 mW (w/ camera) | Mature (ESP-IDF / Arduino); ~$3–5 ([XIAO Sense](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) ~$14) | **Rev A Dual-Transport Prototype** & wired USB-powered Rev B. Wi-Fi makes live eye-camera aiming/debug effortless! |
| [**Himax WiseEye2 HX6538**](https://www.himax.com.tw/products/wiseeye-ai-sensing/wiseeye2-ai-processor/) *(Recommended Production Vision)* | Dual Arm Cortex-M55 @ 400 MHz + **Arm Ethos-U55 microNPU** | **Native MIPI CSI-2 + Parallel** (native HM0360/HM01B0) | None native (SPI/UART to bridge MCU) | None native | **~1.2–15 mW** (continuous CNN inference!) | Good ([Seeed Grove Vision AI V2](https://wiki.seeedstudio.com/grove_vision_ai_v2/), TFLM); ~$5–8 | **Ultra-low-power production vision engine** paired with an nRF52840/nRF54L15 for USB + BLE. |
| [**Nordic nRF5340**](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/keyfeatures_html5.html) | Dual Arm Cortex-M33 (128 MHz App + 64 MHz Net) | SPI/QSPI only (no DVP/MIPI) | **Native USB 2.0 FS** | **BLE 5.3 (2M PHY, Isochronous)** | ~15–40 mW | Excellent (Zephyr / nRF Connect SDK); ~$5–7 | Best single-chip MCU if using **VCNL4040 / VL53L5CX** or **HM01B0 over QSPI**; also ideal companion radio/USB chip to HX6538. |
| [**Nordic nRF52840**](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/keyfeatures_html5.html) / [**nRF54L15**](https://docs.nordicsemi.com/r/bundle/ps_nrf54l15/page/keyfeatures_html5.html) | Cortex-M4F (64 MHz) / Cortex-M33 (128 MHz) | SPI only | **USB 2.0 FS** (nRF52840; nRF54L15 has no USB) | **BLE 5.3 / 5.4** | ~10–25 mW | Excellent (Zephyr); ~$3–5 | **Companion transport bridge** (`nRF52840` gives both USB 2.0 FS and BLE 5.3 alongside `HX6538`). |
| [**STMicroelectronics STM32H743**](https://www.st.com/resource/en/datasheet/stm32h743zi.pdf) / [**STM32N657**](https://www.st.com/resource/en/datasheet/stm32n657x0.pdf) | Cortex-M7 (480 MHz) / Cortex-M55 + NPU (STM32N6) | **DCMI / MIPI CSI-2** (supports OV7251 directly!) | **USB 2.0 HS / FS** | None (external needed) | ~100–350 mW | Strong (STM32Cube / Zephyr); ~$8–15 | High-speed **wired-only** 120 FPS OV7251 vision. |
| [**Raspberry Pi RP2350**](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) | Dual Cortex-M33 @ 150 MHz + PIO state machines | PIO-emulated 8-bit DVP/SPI | **Native USB 2.0 FS** | None | ~40–100 mW | Great (Pico SDK); ~$1 | Lowest-cost wired-only MCU for HM01B0/HM0360 over PIO; lacks BLE and vector/NPU acceleration. |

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

Per **[ADR-004](decisions/ADR-004-imu-3dof-selection.md)**, AndBlink-Hardware **does not integrate a custom IMU IC** on Module A:

- **Primary 3DoF Source:** **VITURE Pro 2 built-in 6-axis IMU + magnetometer**, factory-aligned to the display chassis and exposed over USB 2.0 HID (`VID 0x35CA`, `PID 0x1301`, Protocol V2 `0x0301`/`0x7308` @ 240 Hz pose — verified directly in `AndBlink` Iteration 0!).
- **Architectural Consequence:**
  - Eliminates IMU BOM cost (~$3–5), SPI/I²C PCB traces, SFLP/ZUPT firmware, and rigid temple-mounting angle calibration (`q_mount`).
  - Makes **non-destructive USB 2.0 passthrough on Port 1 of Module B** a hard requirement so VITURE's `0x35CA` HID interface stays live in wired splitter mode.
- **Archived Custom IMU Evaluations (for Future Non-IMU Glasses or Video-Only Dongles):** If a future revision requires an onboard IMU on Module A, the full trade-off matrix comparing [**STMicroelectronics LSM6DSV16X**](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf) (6-axis SFLP, recommended), [**TDK ICM-45686**](https://invensense.tdk.com/products/motion-tracking/6-axis/icm-45686/) (*BalancedGyro™*), CEVA BNO086, ICM-42688-P, and BMI270 is preserved in git commit [`ffcad27`](https://github.com/E-Leask/AndBlink-Hardware/commit/ffcad27).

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
| IC | Ports | Key Capabilities | Pros & Cons for Open Hardware |
|---|---|---|---|
| [**Texas Instruments TPS65988**](https://www.ti.com/product/TPS65988) ([PDF](https://www.ti.com/lit/ds/symlink/tps65988.pdf)) *(Recommended Open-Hardware Choice)* | Dual-Port PD 3.0 | Integrated 20V/5A bidirectional power switches, OVP/UVP/RCP, full DP Alt Mode, I²C/GPIO control of external muxes | **Pro:** Public datasheet, TI Application Customizer GUI, widely available on DigiKey/Mouser, proven reference designs. **Con:** Larger QFN-56 + external SPI flash; overkill if charge-through is omitted. |
| [**VIA Labs VL105**](https://www.via-labs.com/product_show.php?id=97) / [**VL103-Q4**](https://www.via-labs.com/product_show.php?id=91) | 1 UFP + 1–2 DFP (PD 3.0/3.2) | Purpose-built for USB-C DP Alt-Mode charge-through dongles; integrated SBU switch & USB Billboard | **Pro:** Very high integration, minimal BOM, built specifically for phone→glasses charging splitters. **Con:** Full datasheets and firmware tools require NDA with VIA Labs. |
| [**Parade / Fresco Logic FL7102**](https://www.paradetech.com/products/usb-c-ip/fl7102/) | Dual-Port PD 3.0 | Integrated TCPC + PHY + AUX switch + VCONN + Billboard | **Pro:** Proven inside commercial XR glasses charging splitters (VITURE/XREAL class adapters). **Con:** NDA-gated documentation/firmware for small-volume DIY. |
| [**Infineon EZ-PD CCG6DF**](https://www.infineon.com/part/CYPD6227-96BZXI) (`CYPD6227`) | Dual-Port PD 3.0 | Cortex-M0 core, 20V-tolerant CC/SBU switches, integrated VBUS fault protection & USB 2.0 analog mux | **Pro:** Public datasheets & ModusToolbox SDK, strong fault protection. **Con:** Steeper firmware customization curve than TI GUI. |

#### B. High-Speed DP Alt Mode Crossbar Mux / Redriver
| IC | Type | Bandwidth | Pros & Cons |
|---|---|---|---|
| [**TI TUSB1046A-DCI**](https://www.ti.com/product/TUSB1046A-DCI) ([PDF](https://www.ti.com/lit/ds/symlink/tusb1046a-dci.pdf)) *(Recommended)* | Active Linear Redriver + Crossbar Mux | Up to **DP 1.4 HBR3 (8.1 Gbps/lane)** + USB 3.1 Gen 2 | **Pro:** Compensates connector + PCB insertion loss so 1080p@120Hz / 3840×1080 stays rock-solid even with phone cases and cables; public datasheet; I²C/pin-strap control. **Con:** ~$4–5, ~200–350 mW active. |
| [**TI TUSB546-DCI**](https://www.ti.com/product/TUSB546-DCI) ([PDF](https://www.ti.com/lit/ds/symlink/tusb546-dci.pdf)) | Active Linear Redriver + Mux | Up to **DP 1.4 HBR2/HBR3** (5.4–8.1 Gbps) | **Pro:** Slightly lower cost/power alternative to TUSB1046A. |
| [**TI HD3SS460**](https://www.ti.com/product/HD3SS460) ([PDF](https://www.ti.com/lit/ds/symlink/hd3ss460.pdf)) | Passive Crossbar Mux | Up to 5.4–8.1 Gbps (loss-dependent) | **Pro:** Ultra-low power (~1 mW) & low cost (~$1.50). **Con:** Zero signal equalization — risks blackouts or link drops at 120 Hz / HBR3 if cable losses are high. |

#### C. USB 2.0 High-Speed Hub IC (Splits `D+/D-` to VITURE + AndBlink Pod)
| IC | Downstream Ports | Power / Package | Pros & Cons |
|---|---|---|---|
| [**Microchip USB2512B**](https://www.microchip.com/en-us/product/USB2512B) ([PDF](https://ww1.microchip.com/downloads/en/DeviceDoc/00001692C.pdf)) *(Recommended)* | 2 ports (exact match: Glasses + Blink Pod!) | ~50–100 mW; QFN-36 (6×6 mm) | **Pro:** Industry-standard reliability, zero-firmware pin-strap config, clean ESD/overcurrent support, public datasheet, DigiKey stock. |
| **Terminus FE1.1s** ([PDF](https://cdn-shop.adafruit.com/product-files/2991/FE1.1s+Data+Sheet+(Rev.+1.0).pdf)) | 4 ports | ~70 mW; SSOP-28 / QFN-28 | **Pro:** Ubiquitous, < $1, tiny BOM (just 12 MHz crystal + passives). **Con:** 2 unused downstream ports; slightly less robust ESD than Microchip. |
| **CoreChips SL2.1A** | 4 ports | ~50 mW; SOP-16 | **Pro:** No external crystal needed, ~$0.40, trivial hand-soldering for prototypes. **Con:** Lower signal margin / older silicon; prototype use only. |

---

## 6. End-to-End Reference BOM Stacks

To make component decisions actionable across development phases, we propose three complete stacks:

| Stack | Target Phase | Eye Sensor + LED | Compute / Radio MCU | 3DoF IMU | USB-C Splitter (Module B) | Est. Pod Power | Est. BOM (1-off / 100-qty) |
|---|---|---|---|---|---|---|---|
| **Stack 1: Rapid Prototype** *(Recommended Start)* | **Phase 1 (Rev A)** | **GC0308 / OV2640** (IR-cut removed) or **HM01B0** + **SFH 4053** / **SFH 4043** LED | **ESP32-S3** (single [**Seeed XIAO ESP32S3 Sense**](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/)) | **VITURE Pro 2 Onboard (`0x35CA`)** | *Deferred* — Blink Pod on **BLE 5.0**, Glasses direct USB-C | ~270–480 mW | **~$16–22** (1 board + LED/resistor!) |
| **Stack 2: Wired Single-Cable Production** *(Recommended Target)* | **Phase 2 (Rev B)** | **Himax HM0360** + **SFH 4043** (940 nm) + 940 nm bandpass lens | **ESP32-S3-FN8** (or **STM32H743** if wired-only) | **VITURE Pro 2 Onboard (`0x35CA`)** via Hub Port 1 | **TI TPS65988** + **TUSB1046A-DCI** + **Microchip USB2512B** + **TPD4E05U06** (+ optional 65W PD Charge-In) | ~210–350 mW (Pod) + ~400 mW (Splitter) | ~$34–46 (1-off) / ~$15–22 (100-qty) |
| **Stack 3: Ultra-Low-Power Wireless** *(Future Battery-First)* | **Phase 3 (Rev C)** | **Himax HM0360** + **SFH 4043** (940 nm) | **Himax HX6538 (WE2)** + **Nordic nRF52840** (BLE 5.3 + USB) | **VITURE Pro 2 Onboard (`0x35CA`)** | Optional (same Module B via USB port when tethered) | **~12–25 mW** (30–40 hrs on 150 mAh LiPo) | ~$26–34 (Pod only) |

---

## 7. Open Questions Before PCB Capture
1. **Left vs. Right Eye Temple Mount:** Monocular sensing is confirmed as the baseline — should the Rev A mechanical clip target the **right temple** or **left temple** (avoiding VITURE Pro 2's magnetic cable side)? *(No IMU orientation math needed anymore — purely mechanical comfort!)*
2. **PD Charge-Through on Module B:** Should the inline USB-C splitter include a 3rd USB-C **45–65 W PD Charge-In** port (replacing a separate VITURE charging adapter), or stay a minimal 2-port inline dongle? *(Recommended: Include PD Charge-In since TPS65988 already handles dual-port PD natively.)*
3. **Glasses Attachment Mechanics:** Clip-on to VITURE Pro 2 temple/nose-bridge vs. magnetic mount near the inner lens shroud?

---

## 8. Individual IC Spec Sheets & Datasheet Directory

Quick engineering reference consolidating key electrical specs, packages, datasheet availability, and official links for every IC evaluated in this proposal.

### 8.1 Eye Sensors & Near-Infrared (NIR) Emitters
| Part Number | Manufacturer | Supply / Interface | Package | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|
| **HM0360** | Himax | 1.8 V / 2.8 V; 1/4/8-bit Parallel, SPI, MIPI | CSP (3.6 µm BSI pixel) | 640×480 mono BSI, up to 60 FPS VGA (~14 mW), AoS motion wake (~0.4 mW), strong 850/940 nm QE | [Product Page](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm0360/) *(Full DS via Himax / Seeed partner)* |
| **OV7251** | OmniVision | 1.8 V / 2.8 V; 1-lane MIPI CSI-2 + SCCB | CSP-42 (3.0 µm pixel) | 640×480 mono **global shutter**, 100–120 FPS VGA, zero rolling-shutter blur | [Product Page](https://www.ovt.com/products/ov7251/) *(Full DS via OmniVision / distributor)* |
| **HM01B0** | Himax | 1.8 V / 2.8 V; 1/4/8-bit Parallel, SPI | CSP-48 (3.6 µm pixel) | 320×320 mono, < 2 mW @ QVGA 30 FPS, hardware motion interrupt | [Product Page](https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm01b0/) · [Preliminary Datasheet (PDF)](https://raw.githubusercontent.com/cjosephson/backcam/master/hardware/datasheets/HM01B0_DS_preliminary_v06.pdf) |
| **OV2640** | OmniVision | 1.3 V / 2.8 V; 8-bit DVP + SCCB | CSP-38 (2.2 µm pixel) | 2 MP UXGA (30–60 FPS subsampled), widely available on ESP32-S3 dev boards (proto only) | [Product Page](https://www.ovt.com/products/ov2640/) · [Datasheet (PDF)](https://www.uctronics.com/download/cam_module/OV2640DS.pdf) |
| **GC0308** | GalaxyCore | 1.8 V / 2.8 V; 8-bit DVP + I²C | CSP-25 (3.6 µm pixel) | 640×480 VGA, ultra-cheap flex modules (proto only; remove IR-cut filter) | Available via distributor/LCSC search (`GC0308`) |
| **VL53L5CX** | STMicroelectronics | 2.8 V / 3.3 V; I²C (1 MHz) | Optical LGA-16 (6.4×3.0×1.5 mm) | 8×8 ToF @ 15 Hz or 4×4 @ 60 Hz, 940 nm Class 1 VCSEL, 63° diag FoV | [Datasheet DS13754 (PDF)](https://www.st.com/resource/en/datasheet/vl53l5cx.pdf) |
| **VCNL4040** | Vishay | 2.5–3.6 V; I²C (400 kHz) | SMD-8 (4.0×2.0×1.1 mm) | 940 nm IR proximity + ambient light, 16-bit ADC, interrupt output, < 1 mW avg | [Product Page](https://www.vishay.com/en/product/84274/) · [Datasheet (PDF)](https://www.vishay.com/docs/84274/vcnl4040.pdf) |
| **VCNL36825T** | Vishay | 2.6–3.6 V; I²C (400 kHz) | SMD-6 (1.6×1.2×0.5 mm) | Ultra-miniature 940 nm VCSEL proximity sensor, 12-bit, ~6.6 µA standby | [Product Page](https://www.vishay.com/en/product/80235/) · [Datasheet (PDF)](https://www.vishay.com/docs/80235/vcnl36825t.pdf) |
| **SFH 4043** | ams OSRAM | `V_F ≈ 1.45 V`; max 70 mA DC *(limit ≤ 5 mA per ADR-005)* | **0402 CHIPLED** (1.0×0.5×0.45 mm) | **940–950 nm** peak, **140° wide viewing angle**, flat-top diffuse emission (eye-safe preferred) | [Product Page & Datasheet](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4043) |
| **SFH 4053** | ams OSRAM | `V_F ≈ 1.5 V`; max 70 mA DC *(limit ≤ 5 mA per ADR-005)* | **0402 CHIPLED** (1.0×0.5×0.45 mm) | **850–860 nm** peak, **140° wide viewing angle**, higher silicon QE for Rev A proto | [Product Page & Datasheet](https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4053) |

### 8.2 Compute & Connectivity MCUs / Dev Modules
| Part Number | Manufacturer | Supply / Core | Package | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|
| **ESP32-S3** | Espressif | 3.0–3.6 V; Dual Xtensa LX7 @ 240 MHz + SIMD | QFN-56 (7×7 mm) | Native 8/16-bit LCD/CAM DVP, USB 2.0 FS OTG, BLE 5.0 + Wi-Fi 4, 512 KB SRAM + octal PSRAM | [Product Page](https://www.espressif.com/en/products/socs/esp32-s3) · [Datasheet (PDF)](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf) |
| **XIAO ESP32S3 Sense** | Seeed Studio | 5 V USB / 3.7 V LiPo; ESP32-S3R8 | 21×17.8 mm dev module | Plug-and-play Rev A prototype board with 8 MB PSRAM, detachable camera flex, LiPo charger | [Wiki & Hardware Docs](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) |
| **HX6538 (WiseEye2)** | Himax | 1.8 V / 3.3 V; Dual Cortex-M55 @ 400 MHz + **Ethos-U55** | BGA / WLCSP | Always-on endpoint vision NPU (~1.2–15 mW inference), native MIPI CSI-2 & HM0360/HM01B0 | [Product Page](https://www.himax.com.tw/products/wiseeye-ai-sensing/wiseeye2-ai-processor/) · [Grove Vision AI V2 Wiki](https://wiki.seeedstudio.com/grove_vision_ai_v2/) |
| **nRF5340** | Nordic Semi | 1.7–5.5 V; Dual Cortex-M33 (128 + 64 MHz) | aQFN-94 (7×7 mm) / WLCSP | Native USB 2.0 FS, BLE 5.3 (2M PHY, LE Audio), QSPI 96 MHz, Zephyr RTOS | [Product Specification](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/keyfeatures_html5.html) |
| **nRF52840** | Nordic Semi | 1.7–5.5 V; Cortex-M4F @ 64 MHz | aQFN-73 (7×7 mm) / QFN-48 | Native USB 2.0 FS + BLE 5.3, ideal ultra-low-power transport bridge alongside HX6538 | [Product Specification](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/keyfeatures_html5.html) |
| **nRF54L15** | Nordic Semi | 1.7–3.6 V; Cortex-M33 @ 128 MHz + RISC-V coprocessor | QFN-48 / WLCSP | Next-gen ultra-low-power BLE 5.4 (no native USB — wireless-only bridge) | [Product Specification](https://docs.nordicsemi.com/r/bundle/ps_nrf54l15/page/keyfeatures_html5.html) |
| **STM32H743** | STMicroelectronics | 1.62–3.6 V; Cortex-M7 @ 480 MHz | LQFP / UFBGA / TFBGA | 14-bit DCMI parallel camera, USB 2.0 OTG FS/HS (ULPI), 1 MB RAM, 2 MB Flash | [Datasheet DS12110 (PDF)](https://www.st.com/resource/en/datasheet/stm32h743zi.pdf) |
| **STM32N657** | STMicroelectronics | 1.8 V / 3.3 V; Cortex-M55 @ 800 MHz + Neural-ART NPU | VFBGA | Native MIPI CSI-2 + ISP (drives OV7251 120 FPS directly), 600 GOPS NPU, USB 2.0 HS | [Datasheet DS14791 (PDF)](https://www.st.com/resource/en/datasheet/stm32n657x0.pdf) |
| **RP2350** | Raspberry Pi | 1.8–3.3 V; Dual Cortex-M33 / Hazard3 @ 150 MHz | QFN-60 / QFN-80 | 12× PIO state machines (custom DVP/SPI capture), USB 2.0 FS, 520 KB SRAM, ~$1 | [Datasheet (PDF)](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf) |

### 8.3 USB-C DP Alt Mode Splitter, Hub & ESD Protection ICs (Module B)
| Part Number | Manufacturer | Supply / Function | Package | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|
| **TPS65988** | Texas Instruments | 3.3 V + 5–20 V VBUS; Dual-Port USB-C PD 3.0 | QFN-56 (7×7 mm) | Two integrated 20 V / 5 A bidirectional FET switches, DP Alt Mode, DRP/FRS, I²C mux control | [Product Folder](https://www.ti.com/product/TPS65988) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/tps65988.pdf) |
| **VL105** | VIA Labs | 3.3 V / VBUS; DP Alt-Mode & PD 3.0/3.2 | QFN-60 (7×7 mm) | 1 UFP + 2 DRP DFPs, charge-through, integrated SBU switch & USB Billboard *(Full DS under NDA)* | [Product Overview](https://www.via-labs.com/product_show.php?id=97) |
| **VL103-Q4** | VIA Labs | 3.3 V / VBUS; DP Alt-Mode & PD 3.0 | QFN-48 (6×6 mm) | Compact dongle PD + DP Alt-Mode controller with SBU switch *(Full DS under NDA)* | [Product Overview](https://www.via-labs.com/product_show.php?id=91) |
| **FL7102** | Parade / Fresco Logic | 3.3 V / VBUS; Dual-Port PD 3.0 TCPC | QFN-40 / QFN-48 | Integrated TCPC + PHY + AUX switch + VCONN + Billboard; common in XR splitters *(Full DS under NDA)* | [Product Page](https://www.paradetech.com/products/usb-c-ip/fl7102/) |
| **EZ-PD CCG6DF** (`CYPD6227`) | Infineon | 3.3 V / 5–20 V; Dual-Port USB-C PD 3.0 | BGA-96 (6×6 mm) | Cortex-M0, 20 V-tolerant CC/SBU switches, integrated VBUS fault switches & USB 2.0 mux | [Product Page & Datasheet](https://www.infineon.com/part/CYPD6227-96BZXI) |
| **TUSB1046A-DCI** | Texas Instruments | 3.3 V; Active DP 1.4 + USB 3.1 Crossbar Redriver | WQFN-40 (6×4 mm) | Linear redriver up to **8.1 Gbps (HBR3)** & 10 Gbps USB, orientation mux, I²C/GPIO EQ tuning | [Product Folder](https://www.ti.com/product/TUSB1046A-DCI) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/tusb1046a-dci.pdf) |
| **TUSB546-DCI** | Texas Instruments | 3.3 V; Active DP 1.4 + USB 3.1 Gen 1 Redriver | WQFN-40 (6×4 mm) | Lower-cost/power linear redriver up to **8.1 Gbps (HBR3)** & 5 Gbps USB | [Product Folder](https://www.ti.com/product/TUSB546-DCI) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/tusb546-dci.pdf) |
| **HD3SS460** | Texas Instruments | 3.3 V; Passive USB-C DP Alt Mode Mux | WQFN-40 (6×4 mm) | Passive bidirectional 4-lane crossbar switch (~1 mW, no equalization) | [Product Folder](https://www.ti.com/product/HD3SS460) · [Datasheet (PDF)](https://www.ti.com/lit/ds/symlink/hd3ss460.pdf) |
| **USB2512B** | Microchip | 3.3 V; 2-Port USB 2.0 Hi-Speed Hub | SQFN-36 (6×6 mm) | Exact 2-port fan-out (Port 1: VITURE `0x35CA`, Port 2: Blink Pod), pin-strap config, Multi-TT | [Product Page](https://www.microchip.com/en-us/product/USB2512B) · [Datasheet (PDF)](https://ww1.microchip.com/downloads/en/DeviceDoc/00001692C.pdf) |
| **FE1.1s** | Terminus Tech | 3.3 V / 5 V (int. LDO); 4-Port USB 2.0 HS Hub | SSOP-28 / QFN-28 | Low-cost STT 4-port hub, requires 12 MHz crystal, minimal passives | [Datasheet Rev 1.0 (PDF)](https://cdn-shop.adafruit.com/product-files/2991/FE1.1s+Data+Sheet+(Rev.+1.0).pdf) |
| **SL2.1A** | CoreChips | 5 V (int. 3.3 V LDO); 4-Port USB 2.0 HS Hub | SOP-16 | Ultra-cheap crystal-less 4-port USB 2.0 hub (hand-solderable prototype only) | Available via LCSC (`SL2.1A` / `C192893`) |
| **TPD4E05U06** / **ESD122** | Texas Instruments | High-Speed USB-C / DP ESD TVS Arrays | USON-10 / X2SON-5 | Ultra-low capacitance (**0.20–0.42 pF**), IEC 61000-4-2 ±12–15 kV protection for DP HBR3 lanes | [TPD4E05U06 (PDF)](https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf) · [ESD122 (PDF)](https://www.ti.com/lit/ds/symlink/esd122.pdf) |

### 8.4 Archived Reference: Optional Onboard 3DoF IMUs *(Not Used in Current VITURE Pro 2 Baseline — See Commit `ffcad27`)*
| Part Number | Manufacturer | Supply / Interface | Package | Key Spec Highlights | Documentation & Datasheet Links |
|---|---|---|---|---|---|
| **LSM6DSV16X** | STMicroelectronics | 1.71–3.6 V; SPI / I²C / I3C | LGA-14 (2.5×3.0×0.83 mm) | 6-axis IMU + **on-chip SFLP** (6-axis Game Rotation Vector quaternion), ~0.65 mA active | [Datasheet DS13510 (PDF)](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf) |
| **ICM-45686** | TDK InvenSense | 1.71–3.6 V; SPI / I²C / I3C | LGA-14 (2.5×3.0×0.81 mm) | High-precision 6-axis *BalancedGyro™*, lowest yaw drift, up to 32 kHz ODR | [Product Page & Datasheet](https://invensense.tdk.com/products/motion-tracking/6-axis/icm-45686/) |
