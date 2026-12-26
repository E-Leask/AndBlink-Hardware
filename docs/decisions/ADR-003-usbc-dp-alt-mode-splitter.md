# ADR-003: Inline USB-C DP Alt Mode + USB 2.0 Splitter for VITURE Pro 2

- **Status:** Proposed
- **Date:** 2026-12-25
- **Related Docs:** [`IC_PROPOSALS.md`](../IC_PROPOSALS.md), [`ARCHITECTURE.md`](../ARCHITECTURE.md)

## Context

The primary display-glasses target is the **VITURE Pro 2**, which connects to an Android smartphone via a single USB-C port carrying:
- **DisplayPort Alt Mode** (2 or 4 high-speed lanes + SBU AUX) for 1080p@120Hz / 3840×1080 video.
- **USB 2.0 (`D+`/`D-`)** for glasses audio, dimming/brightness controls, and VITURE's built-in IMU (`VID 0x35CA`).
- **5 V VBUS (~2–4 W)** to bus-power the glasses.

We want the AndBlink Sensor Pod to share this single phone USB-C connection ("think of a splitter") without losing video quality, breaking VITURE's native USB peripherals, or weighing down the glasses.

## Decision

1. **Physically separate the USB-C Splitter (Module B) from the Glasses Sensor Pod (Module A):**
   - Module B is a compact inline puck sitting near the phone (or clipped to a shirt/pocket) with three connectors:
     - **Upstream USB-C (UFP):** Plugs into the Android phone.
     - **Downstream Glasses USB-C (DFP):** Connects to the VITURE Pro 2 magnetic cable.
     - **Downstream Sensor Pod Port (USB 2.0 + 5 V):** Connects via a thin, flexible 4-wire cable to Module A on the glasses.
     - **Optional 4th Port — USB-C PD Charge-In (45–65 W):** Strongly recommended so the user can charge the phone simultaneously (replacing the need to chain a separate VITURE charging adapter).
2. **Exploit USB-C lane independence (do NOT touch video):**
   - Pass/redrive the 4 high-speed DP lanes (`TX1/RX1/TX2/RX2`) + `SBU1/SBU2` directly from Phone UFP to Glasses DFP.
   - Split only the independent **USB 2.0 (`D+/D-`)** pair through a 2-port USB 2.0 High-Speed Hub IC.
3. **Reference IC Selection (Open-Hardware Accessible):**
   - **PD & DP Alt Mode Controller:** **Texas Instruments TPS65988** (dual-port PD 3.0, integrated 20V/5A power switches, public datasheet & TI GUI). *(Commercial high-volume alternative if NDA access is obtained: **VIA Labs VL105** or **Parade/Fresco Logic FL7102-2Q0**.)*
   - **High-Speed DP Crossbar Redriver:** **Texas Instruments TUSB1046A-DCI** (DP 1.4 HBR3 linear redriver + orientation mux — preserves signal integrity for 1080p@120Hz across adapter connectors).
   - **USB 2.0 Hub IC:** **Microchip USB2512B** (2-port USB 2.0 HS hub: Port 1 → VITURE Glasses, Port 2 → AndBlink Pod; prototype alternative: **Terminus FE1.1s**).

## Alternatives Considered

1. **Passive USB-C Y-Splitter (Tapping `D+/D-` in parallel without a Hub IC):**
   - *Why rejected:* Violates USB 2.0 electrical spec — two USB devices cannot share one `D+/D-` pair in parallel (bus contention, impedance mismatch, enumeration failure). A real USB 2.0 hub IC is mandatory.
2. **Passive DP Mux (`TI HD3SS460`) without Redriver:**
   - *Why rejected as primary:* At DP 1.4 HBR2/HBR3 (1080p@120Hz or 3840×1080), adding an inline adapter adds two extra USB-C receptacle/plug transitions plus PCB trace loss. An active linear redriver (`TUSB1046A-DCI`) provides much higher margin against screen flickering/dropouts across diverse Android phones.
3. **Integrating the USB-C Splitter directly onto the Glasses Frame:**
   - *Why rejected:* Adds 15–25 g, thermal dissipation from PD switches/redriver right next to the user's temple, and requires routing stiff 24-pin USB-C cables onto the glasses arm.
4. **Relying exclusively on a COTS USB-C Dock:**
   - *Note:* Most cheap USB-C hubs output **HDMI**, not **USB-C DP Alt Mode**! Only specialized XR/Thunderbolt/USB4 hubs pass USB-C DP Alt Mode to a downstream USB-C port. While a COTS USB-C DP Alt Mode hub (e.g., an XR hub with an extra USB data port) can be used during Phase 1 bench testing, a dedicated Module B puck is required for a compact, pocketable VITURE Pro 2 single-cable setup.

## Consequences

- **Positive:**
  - True single-cable experience on the phone with zero battery required on the glasses.
  - Preserves 100% of VITURE Pro 2 functionality — critically including **VITURE's onboard 3DoF IMU (`VID 0x35CA`)** over USB 2.0 Hub Port 1 alongside 120 Hz micro-OLED, audio, and electrochromic tinting.
  - Optional PD Charge-In makes the AndBlink splitter an *upgrade* over a bare cable rather than an inconvenience.
- **Negative / Mitigations:**
  - High-speed 4/6-layer controlled-impedance PCB (85 Ω DP / 90 Ω USB 2.0) + TPS65988 configuration increases Phase 2 engineering effort.
  - *Mitigation:* Decoupling Module A and Module B means all blink-detection, IMU, and Android work progresses immediately in Phase 1 via BLE / bench USB without being blocked on Module B bring-up.

## Field Observations & Watch Items

- **2026-12-26 (Bench Test — Iteration 0):** Verified with a real VITURE Pro 2 that direct phone-to-glasses USB-C enumerates `VID 0x35CA` (`PID 0x1301`) for 3DoF IMU data, whereas a third-party USB-C dongle passed DP Alt Mode display output cleanly while dropping USB 2.0 (`D+/D-`) / IMU enumeration to the glasses.
- **Module B Acceptance Gate (Mandatory):** Any Module B prototype or COTS splitter candidate MUST be verified to simultaneously pass (1) DP Alt Mode video, (2) USB 2.0 `D+/D-` enumeration of `VID 0x35CA` on Hub Port 1 (both with and without a PD charger attached, preserving phone **USB Data Host / DFP** role during PD Power Role Swap), and (3) Module A Blink Pod enumeration on Hub Port 2.
