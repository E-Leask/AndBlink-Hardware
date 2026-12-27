# KiCad 8/9 Interactive PCB Designs — AndBlink-Hardware

This directory contains **4 complete, self-contained KiCad 8/9 projects** covering every hardware option defined in [`docs/IC_PROPOSALS.md`](../docs/IC_PROPOSALS.md), plus a shared project-local symbol and footprint library (`hardware/lib/`) so every schematic and PCB opens immediately with **zero external library dependencies**.

---

## Included KiCad Projects

| Option | Project Folder | Stackup & Size | Core Components | Purpose |
|---|---|---|---|---|
| **Option 1 (Stack 1 — Rev A)** | [`stack1-revA-xiao-pod/`](stack1-revA-xiao-pod/stack1-revA-xiao-pod.kicad_pro) | **2-Layer**, `36 × 28 mm` | **Seeed XIAO ESP32S3 Sense** (`U1`), **SFH 4043** 940 nm LED + IEC 62471 RC watchdog strobe (`Q1`, `R1`, `C1`, `R2`), remote NIR stalk (`J1`), LiPo (`J2`), power switch (`SW1`) | Fastest ~$16–22 BLE prototype carrier; works Day-1 while VITURE Pro 2 connects directly to phone USB-C for onboard 3DoF IMU |
| **Option 2 (Stack 2 — Rev B)** | [`stack2-revB-esp32s3-pod/`](stack2-revB-esp32s3-pod/stack2-revB-esp32s3-pod.kicad_pro) | **4-Layer**, `36 × 22 mm` | **ESP32-S3-FN8** (`U1`), **Himax HM0360** 16P FPC (`J1`), 40 MHz XTAL (`Y1`), 2.4 GHz chip antenna (`ANT1`), 3.3 V / 2.8 V / 1.8 V LDOs, USB 2.0 tether (`J2`) + `USBLC6-2SC6` ESD, IEC 62471 `SFH 4043` strobe | Custom miniaturized monocular Blink Pod (bus-powered from Module B Port 2 or BLE 5.0) |
| **Option 3 (Stack 3 — Rev C)** | [`stack3-revC-wiseeye2-pod/`](stack3-revC-wiseeye2-pod/stack3-revC-wiseeye2-pod.kicad_pro) | **4-Layer**, `40 × 22 mm` | **Himax WiseEye2 HX6538** BGA (`U1`) + **Nordic nRF52840** (`U2`), **HM0360** FPC (`J1`), 32 MHz XTAL (`Y1`), 2.4 GHz antenna (`ANT1`), `MCP73831` LiPo charger + `TPS7A02` ultra-low-Iq LDOs, `SFH 4043` strobe | Ultra-low-power (~12–25 mW, 30–40 hrs on 150 mAh LiPo) wireless monocular Blink Pod |
| **Option 4 (Module B — Splitter)** | [`moduleB-usbc-splitter/`](moduleB-usbc-splitter/moduleB-usbc-splitter.kicad_pro) | **4-Layer** (JLC04161H-3313), `54 × 34 mm` | **TI TPS65988** PD 3.0 (`U1`) + `W25Q80` flash (`U5`), **TI TUSB1046A-DCI** DP 1.4 HBR3 redriver (`U2`) + 8× 100 nF AC caps, **Microchip USB2512B** 2-port hub (`U3`), `TPS54302` 5 V buck (`U4`), `AP2171` 500 mA pod switch (`U6`), 4× **TI TPD4E05U06** ESD arrays | Inline single-cable USB-C splitter (`Phone ⇄ Splitter ⇄ VITURE Pro 2 + Blink Pod + Optional 65W PD Charge-In`), explicitly preserving VITURE's USB 2.0 IMU (`VID 0x35CA`) on Hub Port 1 |

---

## How to Open & Interact in KiCad 8 / KiCad 9

1. Open any `.kicad_pro` file directly in **KiCad 8** or **KiCad 9** (e.g., `hardware/stack1-revA-xiao-pod/stack1-revA-xiao-pod.kicad_pro`).
2. **Schematic Editor (`eeschema`):** Every symbol uses the project-local `sym-lib-table` pointing to [`lib/andblink.kicad_sym`](lib/andblink.kicad_sym) with datasheet URLs pre-populated on every IC (select a component and press **`D`** to open its datasheet!).
3. **PCB Editor (`pcbnew`):**
   - Press **`B`** to fill all GND copper pour zones (`In1.Cu` and `B.Cu`).
   - Press **`F8`** (*Update PCB from Schematic*) anytime you edit connections — every footprint is 1:1 UUID-linked to its schematic symbol.
   - Pre-configured **Netclasses** in `.kicad_pro` include `DP_85Ohm_Diff` (`0.145 mm` width / `0.127 mm` gap for 85 Ω DP 1.4 HBR3 on JLC04161H-3313), `USB2_90Ohm_Diff` (`0.13 mm` / `0.15 mm`), and `Power` (`0.45 mm`).
   - Press **`Alt+3`** to inspect the 3D board outline and component layout.

> **Important Pre-Fabrication Note:** These layouts are complete interactive **starter PCB designs** (full schematics, verified 0-overlap courtyard placement, real package footprints, stackup netclasses, GND pours, and starter trunk routes with live ratsnest) intended for you to interactively route, tune impedance/length-matching, and finalize mechanical clip geometry before generating Gerbers. Before ordering Rev A/B hardware, verify exact pinouts against the final chosen MPNs (especially `TPS65988`, `TUSB1046A-DCI`, `HX6538`, and your chosen HM0360 FPC module pin order) and run KiCad ERC + DRC.

---

## Regenerating & Validating

Both the generator and automated S-expression / UUID / pad-pin / courtyard-clearance validator live under `hardware/scripts/`:

```bash
python3 hardware/scripts/generate_kicad.py
python3 hardware/scripts/validate_kicad.py
```
