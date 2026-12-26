# Architecture Decision Records (ADRs)

This directory documents key hardware, sensing, connectivity, and safety decisions for **AndBlink-Hardware**. Decisions start in `Proposed` status until validated on bench hardware and signed off.

| ID | Title | Status | Summary |
|---|---|---|---|
| [ADR-001](ADR-001-eye-sensing-modality.md) | Eye Sensing Modality (Monocular NIR Camera vs. IR Proximity / ToF) | Proposed | Use a **monocular** miniature NIR camera (**GC0308/HM01B0** Rev A → **Himax HM0360** / **OV7251** Rev B) optimized for singular blink occlusion detection |
| [ADR-002](ADR-002-compute-mcu-and-transport.md) | Compute MCU & Dual-Transport Strategy (USB 2.0 + BLE) | Proposed | Adopt dual-transport (USB 2.0 + BLE 5.x) sending ultra-compact blink triggers only (~12–20 pkt/min); start with **ESP32-S3** (Rev A), path to **HX6538 + nRF52840** (Rev C) |
| [ADR-003](ADR-003-usbc-dp-alt-mode-splitter.md) | Inline USB-C DP Alt Mode + USB 2.0 Splitter for VITURE Pro 2 | Proposed | Decouple into **Module A (Blink Pod)** and **Module B (Inline Splitter)** using **TI TPS65988 + TUSB1046A-DCI + Microchip USB2512B**; Port 1 preserves VITURE's onboard IMU (`0x35CA`) |
| [ADR-004](ADR-004-imu-3dof-selection.md) | 3DoF Head Tracking via VITURE Pro 2 Built-In IMU | Proposed | Drop the custom Pod IMU and use **VITURE Pro 2's built-in 6-axis IMU (`VID 0x35CA`)** directly on Android, correlated with Module A's timestamped `BLINK_OCCLUDED` events |
| [ADR-005](ADR-005-nir-eye-safety.md) | Near-Infrared (NIR) Illumination & IEC 62471 Eye Safety | Proposed | Use 940 nm (preferred) or 850 nm LEDs strictly below IEC 62471 Exempt Group limits with mandatory hardware current limiting, exposure-synced strobing, and a hardware duty-cycle watchdog |
