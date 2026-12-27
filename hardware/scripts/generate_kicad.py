#!/usr/bin/env python3
"""
AndBlink-Hardware KiCad 8 Project Generator
===========================================
Generates 4 complete, self-contained, immediately interactive KiCad 8 projects
(with shared project-local symbol & footprint libraries so zero external library
installs are required):

  1. hardware/stack1-revA-xiao-pod      — Rev A Rapid Prototype (XIAO ESP32S3 Sense + Eye-Safe NIR LED)
  2. hardware/stack2-revB-esp32s3-pod   — Rev B Custom Wired/BLE Pod (ESP32-S3-FN8 + HM0360 + USB/BLE)
  3. hardware/stack3-revC-wiseeye2-pod  — Rev C Ultra-Low-Power Wireless Pod (HX6538 + nRF52840 + HM0360)
  4. hardware/moduleB-usbc-splitter     — Module B Inline USB-C DP Alt Mode + USB 2.0 Splitter (VITURE Pro 2)

Every generated project includes:
  - *.kicad_pro  (KiCad 8 JSON project + 2-layer / 4-layer controlled-impedance netclass rules)
  - *.kicad_sch  (KiCad 8 schematic with embedded lib_symbols, wires, net labels, datasheet links)
  - *.kicad_pcb  (KiCad 8 layout with real footprints, exact schematic-linked UUIDs, Edge.Cuts,
                  copper pour GND zones, starter traces/vias, and full ratsnest for interactive routing)
  - sym-lib-table & fp-lib-table pointing to ../lib/andblink.kicad_sym and ../lib/andblink.pretty
"""

from __future__ import annotations

import json
import math
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
HW_DIR = ROOT / "hardware"
LIB_DIR = HW_DIR / "lib"
FP_DIR = LIB_DIR / "andblink.pretty"

UUID_NAMESPACE = uuid.UUID("7f3c8e2a-4d19-4c9b-a812-416e64426c6b")


def det_uuid(key: str) -> str:
    """Deterministic UUIDv5 so regenerating produces clean minimal git diffs."""
    return str(uuid.uuid5(UUID_NAMESPACE, key))


def q(s: str) -> str:
    """Escape a string for KiCad S-expression."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def fmt(v: float) -> str:
    if abs(v) < 1e-6:
        return "0"
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


# =============================================================================
# 1. FOOTPRINT DEFINITIONS (KiCad 8 version 20240108)
# =============================================================================

@dataclass
class PadDef:
    num: str
    pad_type: str  # "smd", "thru_hole", "np_thru_hole"
    shape: str     # "roundrect", "rect", "circle", "oval"
    x: float
    y: float
    w: float
    h: float
    drill: Optional[float] = None
    layers: Tuple[str, ...] = ("F.Cu", "F.Paste", "F.Mask")


@dataclass
class FootprintDef:
    name: str
    descr: str
    body_w: float
    body_h: float
    pads: List[PadDef]
    courtyard_margin: float = 0.25
    smd: bool = True
    ref_y: Optional[float] = None
    val_y: Optional[float] = None
    extra_fab_lines: List[Tuple[float, float, float, float]] = field(default_factory=list)


def make_qfn(
    name: str,
    descr: str,
    body_w: float,
    body_h: float,
    n_left: int,
    n_bottom: int,
    n_right: int,
    n_top: int,
    pitch: float,
    pad_len: float,
    pad_w: float,
    ep_w: float,
    ep_h: float,
) -> FootprintDef:
    """Generate a dimensionally accurate 4-sided QFN/WQFN/SQFN footprint with center thermal pad."""
    pads: List[PadDef] = []
    pin = 1
    edge_x = body_w / 2.0 + 0.05
    edge_y = body_h / 2.0 + 0.05

    # Left side (top to bottom)
    y0 = -((n_left - 1) * pitch) / 2.0
    for i in range(n_left):
        pads.append(PadDef(str(pin), "smd", "roundrect", -edge_x, y0 + i * pitch, pad_len, pad_w))
        pin += 1
    # Bottom side (left to right)
    x0 = -((n_bottom - 1) * pitch) / 2.0
    for i in range(n_bottom):
        pads.append(PadDef(str(pin), "smd", "roundrect", x0 + i * pitch, edge_y, pad_w, pad_len))
        pin += 1
    # Right side (bottom to top)
    y0 = ((n_right - 1) * pitch) / 2.0
    for i in range(n_right):
        pads.append(PadDef(str(pin), "smd", "roundrect", edge_x, y0 - i * pitch, pad_len, pad_w))
        pin += 1
    # Top side (right to left)
    x0 = ((n_top - 1) * pitch) / 2.0
    for i in range(n_top):
        pads.append(PadDef(str(pin), "smd", "roundrect", x0 - i * pitch, -edge_y, pad_w, pad_len))
        pin += 1

    # Exposed thermal pad (pin = total + 1)
    pads.append(PadDef(str(pin), "smd", "rect", 0.0, 0.0, ep_w, ep_h))
    return FootprintDef(name=name, descr=descr, body_w=body_w, body_h=body_h, pads=pads, courtyard_margin=0.45)


def make_bga64(name: str, descr: str, body: float = 5.0, pitch: float = 0.5) -> FootprintDef:
    rows = "ABCDEFGH"
    pads: List[PadDef] = []
    start = -3.5 * pitch
    for r_idx, r in enumerate(rows):
        for c_idx in range(8):
            pads.append(
                PadDef(
                    f"{r}{c_idx + 1}",
                    "smd",
                    "circle",
                    start + c_idx * pitch,
                    start + r_idx * pitch,
                    0.26,
                    0.26,
                )
            )
    return FootprintDef(name=name, descr=descr, body_w=body, body_h=body, pads=pads, courtyard_margin=0.35)


def make_2pin_smd(name: str, descr: str, span: float, pw: float, ph: float, bw: float, bh: float) -> FootprintDef:
    return FootprintDef(
        name=name,
        descr=descr,
        body_w=bw,
        body_h=bh,
        pads=[
            PadDef("1", "smd", "roundrect", -span / 2.0, 0.0, pw, ph),
            PadDef("2", "smd", "roundrect", span / 2.0, 0.0, pw, ph),
        ],
        courtyard_margin=0.2,
    )


def make_sot23(name: str, descr: str, n_pins: int) -> FootprintDef:
    pads: List[PadDef] = []
    if n_pins == 3:
        pads = [
            PadDef("1", "smd", "roundrect", -0.95, 1.1, 0.6, 0.7),
            PadDef("2", "smd", "roundrect", 0.95, 1.1, 0.6, 0.7),
            PadDef("3", "smd", "roundrect", 0.0, -1.1, 0.6, 0.7),
        ]
    elif n_pins == 5:
        pads = [
            PadDef("1", "smd", "roundrect", -0.95, 1.25, 0.55, 0.85),
            PadDef("2", "smd", "roundrect", 0.0, 1.25, 0.55, 0.85),
            PadDef("3", "smd", "roundrect", 0.95, 1.25, 0.55, 0.85),
            PadDef("4", "smd", "roundrect", 0.95, -1.25, 0.55, 0.85),
            PadDef("5", "smd", "roundrect", -0.95, -1.25, 0.55, 0.85),
        ]
    else:  # 6
        pads = [
            PadDef("1", "smd", "roundrect", -0.95, 1.25, 0.55, 0.85),
            PadDef("2", "smd", "roundrect", 0.0, 1.25, 0.55, 0.85),
            PadDef("3", "smd", "roundrect", 0.95, 1.25, 0.55, 0.85),
            PadDef("4", "smd", "roundrect", 0.95, -1.25, 0.55, 0.85),
            PadDef("5", "smd", "roundrect", 0.0, -1.25, 0.55, 0.85),
            PadDef("6", "smd", "roundrect", -0.95, -1.25, 0.55, 0.85),
        ]
    return FootprintDef(name=name, descr=descr, body_w=2.9, body_h=1.6, pads=pads, courtyard_margin=0.35)


def make_soic8() -> FootprintDef:
    pads: List[PadDef] = []
    for i in range(4):
        y = -1.905 + i * 1.27
        pads.append(PadDef(str(i + 1), "smd", "roundrect", -2.6, y, 1.5, 0.6))
    for i in range(4):
        y = 1.905 - i * 1.27
        pads.append(PadDef(str(i + 5), "smd", "roundrect", 2.6, y, 1.5, 0.6))
    return FootprintDef("SOIC-8_3.9x4.9mm_P1.27mm", "SOIC-8 SPI Flash", 3.9, 4.9, pads, courtyard_margin=0.35)


def make_uson10() -> FootprintDef:
    # TI TPD4E05U06 (USON-10, 2.5 x 1.0 mm, 0.5 mm pitch flow-through)
    pads: List[PadDef] = []
    xs = [-1.0, -0.5, 0.0, 0.5, 1.0]
    for i, x in enumerate(xs):
        pads.append(PadDef(str(i + 1), "smd", "roundrect", x, 0.45, 0.25, 0.5))
    for i, x in enumerate(reversed(xs)):
        pads.append(PadDef(str(i + 6), "smd", "roundrect", x, -0.45, 0.25, 0.5))
    return FootprintDef("USON-10_2.5x1.0mm_P0.5mm", "TI TPD4E05U06 High-Speed ESD TVS", 2.5, 1.0, pads, courtyard_margin=0.25)


def make_usbc_24p() -> FootprintDef:
    # Standard 24-pin USB-C mid/top-mount receptacle (A1..A12, B1..B12 + 4 shield pegs)
    pads: List[PadDef] = []
    names_a = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11", "A12"]
    names_b = ["B12", "B11", "B10", "B9", "B8", "B7", "B6", "B5", "B4", "B3", "B2", "B1"]
    pitch = 0.5
    x0 = -((12 - 1) * pitch) / 2.0
    for i, n in enumerate(names_a):
        pads.append(PadDef(n, "smd", "roundrect", x0 + i * pitch, -3.15, 0.30, 1.15))
    for i, n in enumerate(names_b):
        pads.append(PadDef(n, "smd", "roundrect", x0 + i * pitch, -1.65, 0.30, 1.15))
    # 4 through-hole shield tabs
    for sx, sy in [(-4.32, -2.9), (4.32, -2.9), (-4.32, 1.2), (4.32, 1.2)]:
        pads.append(PadDef("S1", "thru_hole", "oval", sx, sy, 1.1, 1.8, drill=0.65, layers=("*.Cu", "*.Mask")))
    return FootprintDef("USB_C_Receptacle_24P", "24-Pin Full-Featured USB-C Receptacle (DP Alt Mode + USB 2.0)", 8.94, 7.3, pads, courtyard_margin=0.4, smd=False)


def make_usbc_16p() -> FootprintDef:
    # 16-pin USB-C PD Charge-In / USB 2.0 receptacle
    pads: List[PadDef] = []
    pins = [
        ("A1", -3.2), ("A4", -2.4), ("B8", -1.75), ("A5", -1.25), ("B7", -0.75), ("A6", -0.25),
        ("A7", 0.25), ("B6", 0.75), ("A8", 1.25), ("B5", 1.75), ("B4", 2.4), ("B1", 3.2),
    ]
    for name, x in pins:
        pads.append(PadDef(name, "smd", "roundrect", x, -2.85, 0.32, 1.15))
    for sx, sy in [(-4.32, -2.6), (4.32, -2.6), (-4.32, 1.1), (4.32, 1.1)]:
        pads.append(PadDef("S1", "thru_hole", "oval", sx, sy, 1.1, 1.8, drill=0.65, layers=("*.Cu", "*.Mask")))
    return FootprintDef("USB_C_Receptacle_16P", "16-Pin USB-C PD Charge-In / USB 2.0 Receptacle", 8.94, 6.8, pads, courtyard_margin=0.4, smd=False)


def make_fpc_16p() -> FootprintDef:
    pads: List[PadDef] = []
    pitch = 0.5
    x0 = -((16 - 1) * pitch) / 2.0
    for i in range(16):
        pads.append(PadDef(str(i + 1), "smd", "roundrect", x0 + i * pitch, -1.65, 0.30, 1.25))
    pads.append(PadDef("MP", "smd", "rect", -4.7, 0.6, 1.0, 1.8))
    pads.append(PadDef("MP", "smd", "rect", 4.7, 0.6, 1.0, 1.8))
    return FootprintDef("FPC_16P_0.5mm", "16-Pin 0.5mm Pitch Camera FPC Connector (HM0360)", 10.2, 4.2, pads, courtyard_margin=0.35)


def make_jst_sh(n_pins: int) -> FootprintDef:
    pads: List[PadDef] = []
    pitch = 1.0
    x0 = -((n_pins - 1) * pitch) / 2.0
    for i in range(n_pins):
        pads.append(PadDef(str(i + 1), "smd", "roundrect", x0 + i * pitch, -1.6, 0.6, 1.55))
    mp_x = (n_pins * pitch) / 2.0 + 1.1
    pads.append(PadDef("MP", "smd", "rect", -mp_x, 0.85, 1.2, 1.8))
    pads.append(PadDef("MP", "smd", "rect", mp_x, 0.85, 1.2, 1.8))
    bw = n_pins * pitch + 2.6
    return FootprintDef(f"JST_SH_{n_pins}P_1.0mm", f"JST-SH {n_pins}-Pin 1.0mm SMD Connector", bw, 4.3, pads, courtyard_margin=0.3)


def make_xiao() -> FootprintDef:
    # Seeed XIAO ESP32S3 Sense (21 x 17.8 mm, two 7-pin 2.54 mm rows spaced 15.24 mm apart)
    pads: List[PadDef] = []
    y0 = -3 * 2.54
    for i in range(7):
        pads.append(PadDef(str(i + 1), "thru_hole", "oval", -7.62, y0 + i * 2.54, 1.8, 1.6, drill=1.0, layers=("*.Cu", "*.Mask")))
    for i in range(7):
        pads.append(PadDef(str(14 - i), "thru_hole", "oval", 7.62, y0 + i * 2.54, 1.8, 1.6, drill=1.0, layers=("*.Cu", "*.Mask")))
    return FootprintDef("XIAO_ESP32S3_Sense", "Seeed XIAO ESP32S3 Sense 14-Pin Socket/Castellated Module", 17.8, 21.0, pads, courtyard_margin=0.4, smd=False)


def make_crystal_3225() -> FootprintDef:
    pads = [
        PadDef("1", "smd", "roundrect", -1.1, 0.85, 1.2, 0.95),
        PadDef("2", "smd", "roundrect", 1.1, 0.85, 1.2, 0.95),
        PadDef("3", "smd", "roundrect", 1.1, -0.85, 1.2, 0.95),
        PadDef("4", "smd", "roundrect", -1.1, -0.85, 1.2, 0.95),
    ]
    return FootprintDef("Crystal_3225_4P", "3.2x2.5mm 4-Pad SMD Crystal", 3.2, 2.5, pads, courtyard_margin=0.25)


def make_chip_antenna() -> FootprintDef:
    pads = [
        PadDef("1", "smd", "rect", -1.4, 0.0, 0.8, 1.4),
        PadDef("2", "smd", "rect", 1.4, 0.0, 0.8, 1.4),
    ]
    return FootprintDef("Chip_Antenna_2450MHz", "2.4 GHz Ceramic BLE Chip Antenna (3.2x1.6mm)", 3.2, 1.6, pads, courtyard_margin=0.5)


def make_tact_switch() -> FootprintDef:
    pads = [
        PadDef("1", "smd", "roundrect", -1.8, -0.7, 0.9, 0.7),
        PadDef("2", "smd", "roundrect", 1.8, -0.7, 0.9, 0.7),
        PadDef("3", "smd", "roundrect", -1.8, 0.7, 0.9, 0.7),
        PadDef("4", "smd", "roundrect", 1.8, 0.7, 0.9, 0.7),
    ]
    return FootprintDef("SW_Tactile_3x4mm", "Miniature 3x4mm SMD Tactile Button", 4.0, 3.0, pads, courtyard_margin=0.3)


def make_mounting_hole() -> FootprintDef:
    return FootprintDef(
        "MountingHole_2.2mm_M2",
        "M2 Mounting Hole (2.2mm NPTH)",
        3.6,
        3.6,
        [PadDef("1", "np_thru_hole", "circle", 0.0, 0.0, 2.2, 2.2, drill=2.2, layers=("*.Cu", "*.Mask"))],
        courtyard_margin=0.2,
        smd=False,
    )


def build_footprint_catalog() -> Dict[str, FootprintDef]:
    fps = [
        make_qfn("QFN-56_7x7mm_P0.4mm", "QFN-56 7x7mm 0.4mm pitch (ESP32-S3 / TI TPS65988)", 7.0, 7.0, 14, 14, 14, 14, 0.4, 0.8, 0.22, 5.2, 5.2),
        make_qfn("WQFN-40_6x4mm_P0.4mm", "WQFN-40 6x4mm 0.4mm pitch (TI TUSB1046A-DCI)", 4.0, 6.0, 12, 8, 12, 8, 0.4, 0.75, 0.22, 2.5, 4.5),
        make_qfn("SQFN-36_6x6mm_P0.5mm", "SQFN-36 6x6mm 0.5mm pitch (Microchip USB2512B)", 6.0, 6.0, 9, 9, 9, 9, 0.5, 0.85, 0.28, 3.7, 3.7),
        make_qfn("QFN-48_6x6mm_P0.4mm", "QFN-48 6x6mm 0.4mm pitch (Nordic nRF52840)", 6.0, 6.0, 12, 12, 12, 12, 0.4, 0.8, 0.22, 4.4, 4.4),
        make_bga64("BGA-64_5x5mm_P0.5mm", "BGA-64 5x5mm 0.5mm pitch (Himax WiseEye2 HX6538)", 5.0, 0.5),
        make_xiao(),
        make_usbc_24p(),
        make_usbc_16p(),
        make_fpc_16p(),
        make_jst_sh(4),
        make_jst_sh(2),
        make_2pin_smd("LED_0402_1005Metric", "0402 CHIPLED (ams OSRAM SFH 4043 / SFH 4053)", 1.0, 0.55, 0.6, 1.0, 0.5),
        make_2pin_smd("R_0402_1005Metric", "0402 SMD Resistor", 1.0, 0.55, 0.6, 1.0, 0.5),
        make_2pin_smd("C_0402_1005Metric", "0402 SMD Capacitor", 1.0, 0.55, 0.6, 1.0, 0.5),
        make_2pin_smd("C_0603_1608Metric", "0603 SMD Capacitor", 1.6, 0.8, 0.9, 1.6, 0.8),
        make_2pin_smd("L_1008_2520Metric", "1008 Power Inductor (4.7uH Buck)", 2.2, 1.0, 2.0, 2.5, 2.0),
        make_sot23("SOT-23-3", "SOT-23-3 N-MOSFET / Regulator", 3),
        make_sot23("SOT-23-5", "SOT-23-5 LDO / Load Switch / LiPo Charger", 5),
        make_sot23("SOT-23-6", "SOT-23-6 Buck Regulator / USB ESD", 6),
        make_soic8(),
        make_uson10(),
        make_crystal_3225(),
        make_chip_antenna(),
        make_tact_switch(),
        make_mounting_hole(),
    ]
    return {fp.name: fp for fp in fps}


def render_footprint_mod(
    fp: FootprintDef,
    *,
    standalone: bool = True,
    ref: str = "REF**",
    val: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
    rot: float = 0.0,
    fp_uuid: str = "",
    sch_path: str = "",
    pad_nets: Optional[Dict[str, Tuple[int, str]]] = None,
) -> str:
    val_str = val if val is not None else fp.name
    bw2 = fp.body_w / 2.0
    bh2 = fp.body_h / 2.0
    # Compute bounding box across pads and body for accurate courtyard
    max_x = max([bw2] + [abs(p.x) + p.w / 2.0 for p in fp.pads]) + fp.courtyard_margin
    max_y = max([bh2] + [abs(p.y) + p.h / 2.0 for p in fp.pads]) + fp.courtyard_margin
    ref_y = fp.ref_y if fp.ref_y is not None else -(max_y + 0.8)
    val_y = fp.val_y if fp.val_y is not None else (max_y + 0.8)

    lines: List[str] = []
    if standalone:
        lines.append(f'(footprint {q(fp.name)}')
        lines.append('  (version 20240108)')
        lines.append('  (generator "andblink_kicad_gen")')
        lines.append('  (generator_version "8.0")')
        lines.append('  (layer "F.Cu")')
    else:
        lines.append(f'  (footprint {q("andblink:" + fp.name)}')
        lines.append('    (layer "F.Cu")')
        lines.append(f'    (uuid {q(fp_uuid)})')
        lines.append(f'    (at {fmt(x)} {fmt(y)}{" " + fmt(rot) if rot else ""})')

    ind = "  " if standalone else "    "
    lines.append(f'{ind}(descr {q(fp.descr)})')
    if sch_path:
        lines.append(f'{ind}(path {q(sch_path)})')

    attr = "smd" if fp.smd else "through_hole"
    lines.append(f'{ind}(attr {attr})')

    # Properties (KiCad 8 syntax)
    def prop_block(pname: str, pval: str, py: float, layer: str, hide: bool = False) -> None:
        p_uuid = det_uuid(f"{fp_uuid or fp.name}:prop:{pname}")
        lines.append(f'{ind}(property {q(pname)} {q(pval)}')
        lines.append(f'{ind}  (at 0 {fmt(py)} 0)')
        lines.append(f'{ind}  (layer {q(layer)})')
        if hide:
            lines.append(f'{ind}  (hide yes)')
        lines.append(f'{ind}  (uuid {q(p_uuid)})')
        lines.append(f'{ind}  (effects (font (size 0.8 0.8) (thickness 0.12)))')
        lines.append(f'{ind})')

    prop_block("Reference", ref, ref_y, "F.SilkS", hide=False)
    prop_block("Value", val_str, val_y, "F.Fab", hide=True)
    prop_block("Footprint", f"andblink:{fp.name}", 0.0, "F.Fab", hide=True)

    # Silkscreen body outline + Pin-1 marker dot
    lines.append(
        f'{ind}(fp_rect (start {fmt(-bw2)} {fmt(-bh2)}) (end {fmt(bw2)} {fmt(bh2)}) '
        f'(stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS") '
        f'(uuid {q(det_uuid(f"{fp_uuid or fp.name}:silk"))}))'
    )
    lines.append(
        f'{ind}(fp_circle (center {fmt(-bw2 - 0.35)} {fmt(-bh2 - 0.35)}) (end {fmt(-bw2 - 0.2)} {fmt(-bh2 - 0.35)}) '
        f'(stroke (width 0.15) (type solid)) (fill solid) (layer "F.SilkS") '
        f'(uuid {q(det_uuid(f"{fp_uuid or fp.name}:pin1"))}))'
    )
    # Courtyard
    lines.append(
        f'{ind}(fp_rect (start {fmt(-max_x)} {fmt(-max_y)}) (end {fmt(max_x)} {fmt(max_y)}) '
        f'(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") '
        f'(uuid {q(det_uuid(f"{fp_uuid or fp.name}:crtyd"))}))'
    )

    # Pads
    for idx, p in enumerate(fp.pads):
        layer_str = " ".join(q(l) for l in p.layers)
        pad_id = det_uuid(f"{fp_uuid or fp.name}:pad:{idx}:{p.num}")
        parts = [
            f'(pad {q(p.num)} {p.pad_type} {p.shape}',
            f'(at {fmt(p.x)} {fmt(p.y)})',
            f'(size {fmt(p.w)} {fmt(p.h)})',
        ]
        if p.drill is not None:
            parts.append(f'(drill {fmt(p.drill)})')
        parts.append(f'(layers {layer_str})')
        if p.shape == "roundrect":
            parts.append('(roundrect_rratio 0.2)')
        if pad_nets and p.num in pad_nets:
            nid, nname = pad_nets[p.num]
            if nid > 0:
                parts.append(f'(net {nid} {q(nname)})')
        parts.append(f'(uuid {q(pad_id)})')
        lines.append(f'{ind}' + " ".join(parts) + ")")

    lines.append(")" if standalone else "  )")
    return "\n".join(lines)


# =============================================================================
# 2. SCHEMATIC SYMBOL DEFINITIONS (KiCad 8 version 20231120)
# =============================================================================

@dataclass
class PinDef:
    num: str
    name: str
    side: str  # "L", "R", "T", "B"
    etype: str = "bidirectional"  # input, output, bidirectional, power_in, power_out, passive


@dataclass
class SymbolDef:
    name: str
    ref_prefix: str
    default_val: str
    footprint: str
    datasheet: str
    pins: List[PinDef]
    body_half_w: float = 10.16


def symbol_pin_coords(sym: SymbolDef) -> Dict[str, Tuple[float, float, int]]:
    """Return local schematic pin endpoint `(x, y, angle)` on a 2.54 mm grid."""
    left_pins = [p for p in sym.pins if p.side == "L"]
    right_pins = [p for p in sym.pins if p.side == "R"]
    top_pins = [p for p in sym.pins if p.side == "T"]
    bot_pins = [p for p in sym.pins if p.side == "B"]

    rows = max(len(left_pins), len(right_pins), 2)
    half_h = max(2.54 * ((rows + 1) // 2), 3.81)
    # Snap half_h to 2.54 grid
    half_h = math.ceil(half_h / 2.54) * 2.54
    half_w = sym.body_half_w
    pin_len = 2.54

    out: Dict[str, Tuple[float, float, int]] = {}
    for i, p in enumerate(left_pins):
        y = half_h - 2.54 - i * 2.54
        out[p.num] = (-(half_w + pin_len), y, 0)
    for i, p in enumerate(right_pins):
        y = half_h - 2.54 - i * 2.54
        out[p.num] = (half_w + pin_len, y, 180)
    for i, p in enumerate(top_pins):
        x = -((len(top_pins) - 1) * 2.54) / 2.0 + i * 2.54
        out[p.num] = (round(x / 2.54) * 2.54, half_h + pin_len, 270)
    for i, p in enumerate(bot_pins):
        x = -((len(bot_pins) - 1) * 2.54) / 2.0 + i * 2.54
        out[p.num] = (round(x / 2.54) * 2.54, -(half_h + pin_len), 90)
    return out


def render_symbol_def(sym: SymbolDef, lib_prefix: str = "") -> str:
    left_pins = [p for p in sym.pins if p.side == "L"]
    right_pins = [p for p in sym.pins if p.side == "R"]
    rows = max(len(left_pins), len(right_pins), 2)
    half_h = math.ceil(max(2.54 * ((rows + 1) // 2), 3.81) / 2.54) * 2.54
    half_w = sym.body_half_w
    coords = symbol_pin_coords(sym)

    full_name = f"{lib_prefix}{sym.name}"
    lines = [
        f'    (symbol {q(full_name)} (in_bom yes) (on_board yes)',
        f'      (property "Reference" {q(sym.ref_prefix)} (at {fmt(-half_w)} {fmt(half_h + 1.27)} 0) (effects (font (size 1.27 1.27)) (justify left)))',
        f'      (property "Value" {q(sym.default_val)} (at {fmt(-half_w)} {fmt(-(half_h + 1.27))} 0) (effects (font (size 1.27 1.27)) (justify left)))',
        f'      (property "Footprint" {q("andblink:" + sym.footprint)} (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
        f'      (property "Datasheet" {q(sym.datasheet)} (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
        f'      (symbol {q(sym.name + "_0_1")}',
        f'        (rectangle (start {fmt(-half_w)} {fmt(half_h)}) (end {fmt(half_w)} {fmt(-half_h)}) (stroke (width 0.254) (type default)) (fill (type background)))',
        '      )',
        f'      (symbol {q(sym.name + "_1_1")}',
    ]
    for p in sym.pins:
        px, py, ang = coords[p.num]
        lines.append(
            f'        (pin {p.etype} line (at {fmt(px)} {fmt(py)} {ang}) (length 2.54) '
            f'(name {q(p.name)} (effects (font (size 1.0 1.0)))) '
            f'(number {q(p.num)} (effects (font (size 1.0 1.0)))))'
        )
    lines.append('      )')
    lines.append('    )')
    return "\n".join(lines)


def build_symbol_catalog() -> Dict[str, SymbolDef]:
    syms = [
        SymbolDef(
            "XIAO_ESP32S3_Sense", "U", "XIAO_ESP32S3_Sense", "XIAO_ESP32S3_Sense",
            "https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/",
            [
                PinDef("1", "D0/GPIO1", "L"), PinDef("2", "D1/GPIO2", "L"), PinDef("3", "D2/GPIO3", "L"),
                PinDef("4", "D3/GPIO4", "L"), PinDef("5", "D4/SDA", "L"), PinDef("6", "D5/SCL", "L"),
                PinDef("7", "D6/TX", "L"),
                PinDef("14", "5V", "R", "power_in"), PinDef("13", "GND", "R", "power_in"),
                PinDef("12", "3V3", "R", "power_out"), PinDef("11", "D10/MOSI", "R"),
                PinDef("10", "D9/MISO", "R"), PinDef("9", "D8/SCK", "R"), PinDef("8", "D7/RX", "R"),
            ],
            body_half_w=12.7,
        ),
        SymbolDef(
            "ESP32_S3_FN8", "U", "ESP32-S3-FN8", "QFN-56_7x7mm_P0.4mm",
            "https://documentation.espressif.com/esp32-s3_datasheet_en.pdf",
            [
                PinDef("2", "VDD3P3", "L", "power_in"), PinDef("3", "EN/RST", "L", "input"),
                PinDef("4", "GPIO4/CAM_D0", "L"), PinDef("5", "GPIO5/CAM_D1", "L"),
                PinDef("6", "GPIO6/CAM_D2", "L"), PinDef("7", "GPIO7/CAM_D3", "L"),
                PinDef("8", "GPIO15/CAM_XCLK", "L"), PinDef("9", "GPIO16/CAM_PCLK", "L"),
                PinDef("10", "GPIO17/CAM_VSYNC", "L"), PinDef("11", "GPIO18/CAM_HREF", "L"),
                PinDef("12", "GPIO8/I2C_SDA", "L"), PinDef("13", "GPIO9/I2C_SCL", "L"),
                PinDef("19", "GPIO19/USB_DN", "R"), PinDef("20", "GPIO20/USB_DP", "R"),
                PinDef("27", "GPIO0/BOOT", "R"), PinDef("28", "GPIO10/NIR_STROBE", "R"),
                PinDef("37", "XTAL_N", "R"), PinDef("38", "XTAL_P", "R"),
                PinDef("1", "LNA_IN/ANT", "R"), PinDef("57", "GND_EP", "R", "power_in"),
            ],
            body_half_w=15.24,
        ),
        SymbolDef(
            "HX6538_WiseEye2", "U", "HX6538", "BGA-64_5x5mm_P0.5mm",
            "https://www.himax.com.tw/products/wiseeye-ai-sensing/wiseeye2-ai-processor/",
            [
                PinDef("A1", "VDD1V8", "L", "power_in"), PinDef("A2", "VDD3V3", "L", "power_in"),
                PinDef("B1", "CAM_D0", "L"), PinDef("B2", "CAM_D1", "L"),
                PinDef("C1", "CAM_D2", "L"), PinDef("C2", "CAM_D3", "L"),
                PinDef("D1", "CAM_PCLK", "L"), PinDef("D2", "CAM_MCLK", "L"),
                PinDef("E1", "CAM_FVLD", "L"), PinDef("E2", "CAM_LVLD", "L"),
                PinDef("F1", "I2C_SDA", "L"), PinDef("F2", "I2C_SCL", "L"),
                PinDef("A8", "SPI_SCK", "R"), PinDef("B8", "SPI_MOSI", "R"),
                PinDef("C8", "SPI_MISO", "R"), PinDef("D8", "SPI_CSN", "R"),
                PinDef("E8", "BLINK_IRQ", "R"), PinDef("F8", "NIR_STROBE", "R"),
                PinDef("H1", "GND", "R", "power_in"), PinDef("H8", "GND", "R", "power_in"),
            ],
            body_half_w=15.24,
        ),
        SymbolDef(
            "nRF52840_QFN48", "U", "nRF52840", "QFN-48_6x6mm_P0.4mm",
            "https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/keyfeatures_html5.html",
            [
                PinDef("1", "VDD", "L", "power_in"), PinDef("2", "VBUS", "L", "power_in"),
                PinDef("3", "USB_DN", "L"), PinDef("4", "USB_DP", "L"),
                PinDef("10", "SPI_SCK", "L"), PinDef("11", "SPI_MOSI", "L"),
                PinDef("12", "SPI_MISO", "L"), PinDef("13", "SPI_CSN", "L"),
                PinDef("14", "BLINK_IRQ", "L"),
                PinDef("24", "ANT", "R"), PinDef("30", "XC1", "R"), PinDef("31", "XC2", "R"),
                PinDef("40", "RESET", "R"), PinDef("49", "GND_EP", "R", "power_in"),
            ],
            body_half_w=12.7,
        ),
        SymbolDef(
            "TPS65988", "U", "TPS65988", "QFN-56_7x7mm_P0.4mm",
            "https://www.ti.com/lit/ds/symlink/tps65988.pdf",
            [
                PinDef("1", "VBUS_PHONE", "L", "power_in"), PinDef("2", "CC1_PHONE", "L"),
                PinDef("3", "CC2_PHONE", "L"), PinDef("4", "SBU1_PHONE", "L"),
                PinDef("5", "SBU2_PHONE", "L"), PinDef("10", "VBUS_CHG", "L", "power_in"),
                PinDef("11", "CC1_CHG", "L"), PinDef("12", "CC2_CHG", "L"),
                PinDef("20", "VIN_3V3", "L", "power_in"), PinDef("57", "GND_EP", "L", "power_in"),
                PinDef("30", "VBUS_GLASS", "R", "power_out"), PinDef("31", "CC1_GLASS", "R"),
                PinDef("32", "CC2_GLASS", "R"), PinDef("33", "AUX_P", "R"),
                PinDef("34", "AUX_N", "R"), PinDef("40", "I2C_SCL", "R"),
                PinDef("41", "I2C_SDA", "R"), PinDef("45", "SPI_CLK", "R"),
                PinDef("46", "SPI_MOSI", "R"), PinDef("47", "SPI_MISO", "R"),
                PinDef("48", "SPI_CSZ", "R"),
            ],
            body_half_w=15.24,
        ),
        SymbolDef(
            "TUSB1046A_DCI", "U", "TUSB1046A-DCI", "WQFN-40_6x4mm_P0.4mm",
            "https://www.ti.com/lit/ds/symlink/tusb1046a-dci.pdf",
            [
                PinDef("1", "VCC_3V3", "L", "power_in"), PinDef("2", "DP_IN_L0P", "L"),
                PinDef("3", "DP_IN_L0N", "L"), PinDef("4", "DP_IN_L1P", "L"),
                PinDef("5", "DP_IN_L1N", "L"), PinDef("6", "DP_IN_L2P", "L"),
                PinDef("7", "DP_IN_L2N", "L"), PinDef("8", "DP_IN_L3P", "L"),
                PinDef("9", "DP_IN_L3N", "L"), PinDef("10", "I2C_SCL", "L"),
                PinDef("11", "I2C_SDA", "L"), PinDef("41", "GND_EP", "L", "power_in"),
                PinDef("21", "DP_OUT_L0P", "R"), PinDef("22", "DP_OUT_L0N", "R"),
                PinDef("23", "DP_OUT_L1P", "R"), PinDef("24", "DP_OUT_L1N", "R"),
                PinDef("25", "DP_OUT_L2P", "R"), PinDef("26", "DP_OUT_L2N", "R"),
                PinDef("27", "DP_OUT_L3P", "R"), PinDef("28", "DP_OUT_L3N", "R"),
                PinDef("29", "AUX_P", "R"), PinDef("30", "AUX_N", "R"),
            ],
            body_half_w=15.24,
        ),
        SymbolDef(
            "USB2512B", "U", "USB2512B", "SQFN-36_6x6mm_P0.5mm",
            "https://ww1.microchip.com/downloads/en/DeviceDoc/00001692C.pdf",
            [
                PinDef("1", "VDD33", "L", "power_in"), PinDef("2", "USBDM_UP", "L"),
                PinDef("3", "USBDP_UP", "L"), PinDef("10", "XTALIN", "L"),
                PinDef("11", "XTALOUT", "L"), PinDef("12", "RESET_N", "L"),
                PinDef("37", "GND_EP", "L", "power_in"),
                PinDef("20", "USBDM_DN1_VITURE", "R"), PinDef("21", "USBDP_DN1_VITURE", "R"),
                PinDef("24", "USBDM_DN2_POD", "R"), PinDef("25", "USBDP_DN2_POD", "R"),
            ],
            body_half_w=15.24,
        ),
        SymbolDef(
            "USB_C_24P", "J", "USB_C_24P", "USB_C_Receptacle_24P",
            "https://www.usb.org/document-library/usb-type-cr-cable-and-connector-specification",
            [
                PinDef("A1", "GND", "L", "power_in"), PinDef("A4", "VBUS", "L", "power_in"),
                PinDef("A5", "CC1", "L"), PinDef("B5", "CC2", "L"),
                PinDef("A6", "DP", "L"), PinDef("A7", "DN", "L"),
                PinDef("A8", "SBU1", "L"), PinDef("B8", "SBU2", "L"),
                PinDef("A2", "TX1P", "R"), PinDef("A3", "TX1N", "R"),
                PinDef("B11", "RX1P", "R"), PinDef("B10", "RX1N", "R"),
                PinDef("B2", "TX2P", "R"), PinDef("B3", "TX2N", "R"),
                PinDef("A11", "RX2P", "R"), PinDef("A10", "RX2N", "R"),
                PinDef("S1", "SHIELD", "R", "passive"),
            ],
            body_half_w=10.16,
        ),
        SymbolDef(
            "USB_C_16P", "J", "USB_C_16P", "USB_C_Receptacle_16P",
            "https://www.usb.org/document-library/usb-type-cr-cable-and-connector-specification",
            [
                PinDef("A1", "GND", "L", "power_in"), PinDef("A4", "VBUS", "L", "power_in"),
                PinDef("A5", "CC1", "L"), PinDef("B5", "CC2", "L"),
                PinDef("A6", "DP", "R"), PinDef("A7", "DN", "R"),
                PinDef("S1", "SHIELD", "R", "passive"),
            ],
            body_half_w=10.16,
        ),
        SymbolDef(
            "FPC_16P_HM0360", "J", "HM0360_FPC", "FPC_16P_0.5mm",
            "https://www.himax.com.tw/products/cmos-image-sensor/always-on-vision-sensors/hm0360/",
            [
                PinDef("1", "GND", "L", "power_in"), PinDef("2", "AVDD_2V8", "L", "power_in"),
                PinDef("3", "DVDD_1V8", "L", "power_in"), PinDef("4", "I2C_SDA", "L"),
                PinDef("5", "I2C_SCL", "L"), PinDef("6", "XCLK/MCLK", "L"),
                PinDef("7", "PCLK", "L"), PinDef("8", "VSYNC/FVLD", "L"),
                PinDef("9", "HREF/LVLD", "R"), PinDef("10", "D0", "R"),
                PinDef("11", "D1", "R"), PinDef("12", "D2", "R"),
                PinDef("13", "D3", "R"), PinDef("14", "STROBE_OUT", "R"),
                PinDef("15", "LED_K", "R"), PinDef("16", "GND", "R", "power_in"),
            ],
            body_half_w=12.7,
        ),
        SymbolDef(
            "JST_SH_4P", "J", "USB_POD_4P", "JST_SH_4P_1.0mm",
            "https://www.jst-mfg.com/product/pdf/eng/eSH.pdf",
            [
                PinDef("1", "5V", "R", "passive"), PinDef("2", "DN", "R", "passive"),
                PinDef("3", "DP", "R", "passive"), PinDef("4", "GND", "R", "passive"),
            ],
            body_half_w=7.62,
        ),
        SymbolDef(
            "JST_SH_2P", "J", "CONN_2P", "JST_SH_2P_1.0mm",
            "https://www.jst-mfg.com/product/pdf/eng/eSH.pdf",
            [PinDef("1", "P1", "R", "passive"), PinDef("2", "P2", "R", "passive")],
            body_half_w=7.62,
        ),
        SymbolDef(
            "LED_NIR_SFH4043", "D", "SFH4043_940nm", "LED_0402_1005Metric",
            "https://ams-osram.com/products/leds/ir-leds/osram-chip-led-sfh-4043",
            [PinDef("1", "A", "L", "passive"), PinDef("2", "K", "R", "passive")],
            body_half_w=5.08,
        ),
        SymbolDef(
            "R_0402", "R", "10k", "R_0402_1005Metric", "~",
            [PinDef("1", "1", "L", "passive"), PinDef("2", "2", "R", "passive")],
            body_half_w=5.08,
        ),
        SymbolDef(
            "C_0402", "C", "100nF", "C_0402_1005Metric", "~",
            [PinDef("1", "1", "L", "passive"), PinDef("2", "2", "R", "passive")],
            body_half_w=5.08,
        ),
        SymbolDef(
            "C_0603", "C", "10uF", "C_0603_1608Metric", "~",
            [PinDef("1", "1", "L", "passive"), PinDef("2", "2", "R", "passive")],
            body_half_w=5.08,
        ),
        SymbolDef(
            "L_Power", "L", "4.7uH", "L_1008_2520Metric", "~",
            [PinDef("1", "1", "L", "passive"), PinDef("2", "2", "R", "passive")],
            body_half_w=5.08,
        ),
        SymbolDef(
            "NMOS_SOT23", "Q", "BSS138", "SOT-23-3", "https://www.onsemi.com/pdf/datasheet/bss138-d.pdf",
            [PinDef("1", "G", "L", "input"), PinDef("2", "S", "R", "passive"), PinDef("3", "D", "R", "passive")],
            body_half_w=5.08,
        ),
        SymbolDef(
            "LDO_SOT23_5", "U", "AP2112K", "SOT-23-5", "https://www.diodes.com/assets/Datasheets/AP2112.pdf",
            [
                PinDef("1", "VIN", "L", "power_in"), PinDef("2", "GND", "L", "power_in"),
                PinDef("3", "EN", "L", "input"), PinDef("4", "NC", "R", "passive"),
                PinDef("5", "VOUT", "R", "power_out"),
            ],
            body_half_w=7.62,
        ),
        SymbolDef(
            "Buck_SOT23_6", "U", "TPS54302", "SOT-23-6", "https://www.ti.com/lit/ds/symlink/tps54302.pdf",
            [
                PinDef("1", "GND", "L", "power_in"), PinDef("2", "SW", "R", "power_out"),
                PinDef("3", "VIN", "L", "power_in"), PinDef("4", "FB", "R", "input"),
                PinDef("5", "EN", "L", "input"), PinDef("6", "BOOT", "R", "passive"),
            ],
            body_half_w=7.62,
        ),
        SymbolDef(
            "ESD_USB2_SOT23_6", "D", "USBLC6-2SC6", "SOT-23-6", "https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
            [
                PinDef("1", "IO1", "L"), PinDef("2", "GND", "L", "power_in"),
                PinDef("3", "IO2", "L"), PinDef("4", "IO2_OUT", "R"),
                PinDef("5", "VBUS", "R", "power_in"), PinDef("6", "IO1_OUT", "R"),
            ],
            body_half_w=7.62,
        ),
        SymbolDef(
            "TPD4E05U06", "D", "TPD4E05U06", "USON-10_2.5x1.0mm_P0.5mm",
            "https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf",
            [
                PinDef("1", "D1_IN", "L"), PinDef("2", "D2_IN", "L"), PinDef("3", "GND", "L", "power_in"),
                PinDef("4", "D3_IN", "L"), PinDef("5", "D4_IN", "L"),
                PinDef("10", "D1_OUT", "R"), PinDef("9", "D2_OUT", "R"), PinDef("8", "GND", "R", "power_in"),
                PinDef("7", "D3_OUT", "R"), PinDef("6", "D4_OUT", "R"),
            ],
            body_half_w=10.16,
        ),
        SymbolDef(
            "SPI_Flash_SOIC8", "U", "W25Q80", "SOIC-8_3.9x4.9mm_P1.27mm",
            "https://www.winbond.com/resource-files/w25q80dv%20dl_revh_10022015.pdf",
            [
                PinDef("1", "CSZ", "L"), PinDef("2", "DO/MISO", "L"), PinDef("3", "WP", "L"), PinDef("4", "GND", "L", "power_in"),
                PinDef("8", "VCC", "R", "power_in"), PinDef("7", "HOLD", "R"), PinDef("6", "CLK", "R"), PinDef("5", "DI/MOSI", "R"),
            ],
            body_half_w=10.16,
        ),
        SymbolDef(
            "Crystal_4P", "Y", "40MHz", "Crystal_3225_4P", "~",
            [
                PinDef("1", "X1", "L", "passive"), PinDef("2", "GND", "L", "passive"),
                PinDef("3", "X2", "R", "passive"), PinDef("4", "GND", "R", "passive"),
            ],
            body_half_w=6.35,
        ),
        SymbolDef(
            "Chip_Antenna", "ANT", "2.4GHz_ANT", "Chip_Antenna_2450MHz", "~",
            [PinDef("1", "FEED", "L", "passive"), PinDef("2", "GND", "R", "passive")],
            body_half_w=6.35,
        ),
        SymbolDef(
            "SW_Tactile", "SW", "SW_TACT", "SW_Tactile_3x4mm", "~",
            [
                PinDef("1", "A1", "L", "passive"), PinDef("2", "B1", "R", "passive"),
                PinDef("3", "A2", "L", "passive"), PinDef("4", "B2", "R", "passive"),
            ],
            body_half_w=5.08,
        ),
        SymbolDef(
            "MountingHole_M2", "H", "M2_Hole", "MountingHole_2.2mm_M2", "~",
            [PinDef("1", "NPTH", "L", "passive")],
            body_half_w=5.08,
        ),
    ]
    return {s.name: s for s in syms}


# =============================================================================
# 3. BOARD / PROJECT MODEL & GENERATORS
# =============================================================================

@dataclass
class ComponentSpec:
    ref: str
    sym: str
    val: str
    # Schematic position (mm, 2.54 grid)
    sx: float
    sy: float
    # PCB position (mm relative to board top-left origin)
    px: float
    py: float
    prot: float = 0.0
    # Pin -> NetName mapping
    nets: Dict[str, str] = field(default_factory=dict)


@dataclass
class TrackSpec:
    net: str
    x1: float
    y1: float
    x2: float
    y2: float
    width: float = 0.2
    layer: str = "F.Cu"


@dataclass
class ViaSpec:
    net: str
    x: float
    y: float
    size: float = 0.55
    drill: float = 0.3


@dataclass
class BoardSpec:
    slug: str
    title: str
    subtitle: str
    rev: str
    layers: int  # 2 or 4
    board_w: float
    board_h: float
    corner_r: float
    components: List[ComponentSpec]
    tracks: List[TrackSpec] = field(default_factory=list)
    vias: List[ViaSpec] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    diff_pair_nets: List[str] = field(default_factory=list)


def write_project_files(
    board: BoardSpec,
    symbols: Dict[str, SymbolDef],
    footprints: Dict[str, FootprintDef],
) -> None:
    proj_dir = HW_DIR / board.slug
    proj_dir.mkdir(parents=True, exist_ok=True)

    # 1. sym-lib-table & fp-lib-table (project-local, zero external deps!)
    (proj_dir / "sym-lib-table").write_text(
        '(sym_lib_table\n'
        '  (version 7)\n'
        '  (lib (name "andblink")(type "KiCad")(uri "${KIPRJMOD}/../lib/andblink.kicad_sym")(options "")(descr "AndBlink-Hardware shared symbols"))\n'
        ')\n'
    )
    (proj_dir / "fp-lib-table").write_text(
        '(fp_lib_table\n'
        '  (version 7)\n'
        '  (lib (name "andblink")(type "KiCad")(uri "${KIPRJMOD}/../lib/andblink.pretty")(options "")(descr "AndBlink-Hardware shared footprints"))\n'
        ')\n'
    )

    # 2. .kicad_pro (KiCad 8 JSON project + controlled-impedance netclasses)
    pro_json = {
        "board": {
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.2,
                    "silk_line_width": 0.12,
                },
                "rules": {
                    "min_clearance": 0.127,
                    "min_copper_edge_clearance": 0.3,
                    "min_hole_clearance": 0.25,
                    "min_track_width": 0.127,
                    "min_via_annular_width": 0.1,
                    "min_via_diameter": 0.45,
                },
            },
            "layer_presets": [],
        },
        "meta": {"filename": f"{board.slug}.kicad_pro", "version": 1},
        "net_settings": {
            "classes": [
                {
                    "clearance": 0.15,
                    "diff_pair_gap": 0.15,
                    "diff_pair_width": 0.15,
                    "name": "Default",
                    "track_width": 0.2,
                    "via_diameter": 0.55,
                    "via_drill": 0.3,
                },
                {
                    "clearance": 0.2,
                    "diff_pair_gap": 0.15,
                    "diff_pair_width": 0.25,
                    "name": "Power",
                    "track_width": 0.45,
                    "via_diameter": 0.65,
                    "via_drill": 0.35,
                },
                {
                    "clearance": 0.15,
                    "diff_pair_gap": 0.127,
                    "diff_pair_width": 0.145,
                    "name": "DP_85Ohm_Diff",
                    "track_width": 0.145,
                    "via_diameter": 0.45,
                    "via_drill": 0.25,
                },
                {
                    "clearance": 0.15,
                    "diff_pair_gap": 0.15,
                    "diff_pair_width": 0.13,
                    "name": "USB2_90Ohm_Diff",
                    "track_width": 0.13,
                    "via_diameter": 0.45,
                    "via_drill": 0.25,
                },
            ],
            "meta": {"version": 3},
        },
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [[det_uuid(f"{board.slug}:root_sheet"), "Root"]],
    }
    (proj_dir / f"{board.slug}.kicad_pro").write_text(json.dumps(pro_json, indent=2) + "\n")

    # Build deterministic net index map (0="", 1="GND", then sorted rest)
    all_nets = sorted({n for c in board.components for n in c.nets.values() if n})
    ordered_nets = [""]
    if "GND" in all_nets:
        ordered_nets.append("GND")
        all_nets.remove("GND")
    ordered_nets.extend(all_nets)
    net_ids: Dict[str, int] = {name: i for i, name in enumerate(ordered_nets)}

    # 3. .kicad_sch (KiCad 8 version 20231120)
    root_sheet_uuid = det_uuid(f"{board.slug}:root_sheet")
    used_sym_names = sorted({c.sym for c in board.components})

    sch: List[str] = [
        '(kicad_sch',
        '  (version 20231120)',
        '  (generator "andblink_kicad_gen")',
        '  (generator_version "8.0")',
        f'  (uuid {q(root_sheet_uuid)})',
        '  (paper "A3")',
        '  (title_block',
        f'    (title {q(board.title)})',
        '    (date "2026-12-27")',
        f'    (rev {q(board.rev)})',
        '    (company "AndBlink-Hardware")',
        f'    (comment 1 {q(board.subtitle)})',
        '  )',
        '  (lib_symbols',
    ]
    for sname in used_sym_names:
        sch.append(render_symbol_def(symbols[sname], lib_prefix="andblink:"))
    sch.append('  )')

    # Schematic notes banner
    note_y = 20.32
    for idx, note in enumerate(board.notes):
        sch.append(
            f'  (text {q(note)} (exclude_from_sim no) (at 20.32 {fmt(note_y + idx * 4.5)} 0) '
            f'(effects (font (size 1.4 1.4)) (justify left)) '
            f'(uuid {q(det_uuid(f"{board.slug}:note:{idx}"))}))'
        )

    # Place symbols + short wire stubs + local net labels on every connected pin
    for comp in board.components:
        sym = symbols[comp.sym]
        cuuid = det_uuid(f"{board.slug}:comp:{comp.ref}")
        coords = symbol_pin_coords(sym)
        left_pins = [p for p in sym.pins if p.side == "L"]
        right_pins = [p for p in sym.pins if p.side == "R"]
        rows = max(len(left_pins), len(right_pins), 2)
        half_h = math.ceil(max(2.54 * ((rows + 1) // 2), 3.81) / 2.54) * 2.54
        hw = sym.body_half_w

        sch.append('  (symbol')
        sch.append(f'    (lib_id {q("andblink:" + sym.name)})')
        sch.append(f'    (at {fmt(comp.sx)} {fmt(comp.sy)} 0)')
        sch.append('    (unit 1)')
        sch.append('    (exclude_from_sim no)')
        sch.append('    (in_bom yes)')
        sch.append('    (on_board yes)')
        sch.append('    (dnp no)')
        sch.append(f'    (uuid {q(cuuid)})')
        sch.append(f'    (property "Reference" {q(comp.ref)} (at {fmt(comp.sx - hw)} {fmt(comp.sy - half_h - 1.5)} 0) (effects (font (size 1.27 1.27)) (justify left)))')
        sch.append(f'    (property "Value" {q(comp.val)} (at {fmt(comp.sx - hw)} {fmt(comp.sy + half_h + 1.8)} 0) (effects (font (size 1.27 1.27)) (justify left)))')
        sch.append(f'    (property "Footprint" {q("andblink:" + sym.footprint)} (at {fmt(comp.sx)} {fmt(comp.sy)} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        sch.append(f'    (property "Datasheet" {q(sym.datasheet)} (at {fmt(comp.sx)} {fmt(comp.sy)} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        for p in sym.pins:
            sch.append(f'    (pin {q(p.num)} (uuid {q(det_uuid(f"{board.slug}:comp:{comp.ref}:pin:{p.num}"))}))')
        sch.append('    (instances')
        sch.append(f'      (project {q(board.slug)}')
        sch.append(f'        (path {q("/" + root_sheet_uuid)}')
        sch.append(f'          (reference {q(comp.ref)})')
        sch.append('          (unit 1)')
        sch.append('        )')
        sch.append('      )')
        sch.append('    )')
        sch.append('  )')

        # Wire stub + label for each connected pin (note: KiCad schematic Y grows downward; symbol local Y is inverted!)
        for p in sym.pins:
            net_name = comp.nets.get(p.num)
            if not net_name:
                continue
            lx, ly, _ = coords[p.num]
            wx = comp.sx + lx
            wy = comp.sy - ly
            stub = 5.08
            if p.side == "L":
                wx2, wy2, just = wx - stub, wy, "right"
            else:
                wx2, wy2, just = wx + stub, wy, "left"
            sch.append(
                f'  (wire (pts (xy {fmt(wx)} {fmt(wy)}) (xy {fmt(wx2)} {fmt(wy2)})) '
                f'(stroke (width 0) (type default)) '
                f'(uuid {q(det_uuid(f"{board.slug}:wire:{comp.ref}:{p.num}"))}))'
            )
            sch.append(
                f'  (label {q(net_name)} (at {fmt(wx2)} {fmt(wy2)} 0) (fields_autoplaced yes) '
                f'(effects (font (size 1.05 1.05)) (justify {just} bottom)) '
                f'(uuid {q(det_uuid(f"{board.slug}:lbl:{comp.ref}:{p.num}"))}))'
            )

    sch.append('  (sheet_instances')
    sch.append('    (path "/" (page "1"))')
    sch.append('  )')
    sch.append(')')
    (proj_dir / f"{board.slug}.kicad_sch").write_text("\n".join(sch) + "\n")

    # 4. .kicad_pcb (KiCad 8 version 20240108)
    ox, oy = 100.0, 80.0  # Comfortable KiCad canvas origin (mm)
    bw, bh = board.board_w, board.board_h

    pcb: List[str] = [
        '(kicad_pcb',
        '  (version 20240108)',
        '  (generator "andblink_kicad_gen")',
        '  (generator_version "8.0")',
        '  (general',
        '    (thickness 1.6)',
        '    (legacy_teardrops no)',
        '  )',
        '  (paper "A4")',
        '  (title_block',
        f'    (title {q(board.title)})',
        '    (date "2026-12-27")',
        f'    (rev {q(board.rev)})',
        '    (company "AndBlink-Hardware")',
        f'    (comment 1 {q(board.subtitle)})',
        '  )',
        '  (layers',
        '    (0 "F.Cu" signal)',
    ]
    if board.layers == 4:
        pcb.append('    (1 "In1.Cu" power "GND")')
        pcb.append('    (2 "In2.Cu" power "PWR")')
    pcb.extend([
        '    (31 "B.Cu" signal)',
        '    (32 "B.Adhes" user "B.Adhesive")',
        '    (33 "F.Adhes" user "F.Adhesive")',
        '    (34 "B.Paste" user)',
        '    (35 "F.Paste" user)',
        '    (36 "B.SilkS" user "B.Silkscreen")',
        '    (37 "F.SilkS" user "F.Silkscreen")',
        '    (38 "B.Mask" user)',
        '    (39 "F.Mask" user)',
        '    (40 "Dwgs.User" user "User.Drawings")',
        '    (41 "Cmts.User" user "User.Comments")',
        '    (44 "Edge.Cuts" user)',
        '    (45 "Margin" user)',
        '    (46 "B.CrtYd" user "B.Courtyard")',
        '    (47 "F.CrtYd" user "F.Courtyard")',
        '    (48 "B.Fab" user)',
        '    (49 "F.Fab" user)',
        '  )',
        '  (setup',
        '    (pad_to_mask_clearance 0.05)',
        '    (allow_soldermask_bridges_in_footprints no)',
        '    (pcbplotparams (layerselection 0x00010fc_ffffffff) (plot_on_all_layers_selection 0x0000000_00000000))',
        '  )',
    ])

    # Net declarations
    for nid, nname in enumerate(ordered_nets):
        pcb.append(f'  (net {nid} {q(nname)})')

    # Rounded Edge.Cuts board outline
    r = board.corner_r
    x0, y0, x1, y1 = ox, oy, ox + bw, oy + bh
    edge_segs = [
        (x0 + r, y0, x1 - r, y0),
        (x1, y0 + r, x1, y1 - r),
        (x1 - r, y1, x0 + r, y1),
        (x0, y1 - r, x0, y0 + r),
    ]
    for i, (ax, ay, bx, by) in enumerate(edge_segs):
        pcb.append(
            f'  (gr_line (start {fmt(ax)} {fmt(ay)}) (end {fmt(bx)} {fmt(by)}) '
            f'(stroke (width 0.1) (type solid)) (layer "Edge.Cuts") '
            f'(uuid {q(det_uuid(f"{board.slug}:edge:line:{i}"))}))'
        )
    # 4 corner arcs
    k = r * (1.0 - math.sqrt(0.5))
    edge_arcs = [
        ((x1 - r, y0), (x1 - k, y0 + k), (x1, y0 + r)),
        ((x1, y1 - r), (x1 - k, y1 - k), (x1 - r, y1)),
        ((x0 + r, y1), (x0 + k, y1 - k), (x0, y1 - r)),
        ((x0, y0 + r), (x0 + k, y0 + k), (x0 + r, y0)),
    ]
    for i, ((sx, sy), (mx, my), (ex, ey)) in enumerate(edge_arcs):
        pcb.append(
            f'  (gr_arc (start {fmt(sx)} {fmt(sy)}) (mid {fmt(mx)} {fmt(my)}) (end {fmt(ex)} {fmt(ey)}) '
            f'(stroke (width 0.1) (type solid)) (layer "Edge.Cuts") '
            f'(uuid {q(det_uuid(f"{board.slug}:edge:arc:{i}"))}))'
        )

    # Board silkscreen & fabrication title text
    pcb.append(
        f'  (gr_text {q(f"AndBlink {board.rev} — {board.slug}")} '
        f'(at {fmt(ox + bw / 2.0)} {fmt(oy + bh - 1.1)} 0) (layer "B.SilkS") '
        f'(uuid {q(det_uuid(f"{board.slug}:bsilk_title"))}) '
        '(effects (font (size 1.0 1.0) (thickness 0.15)) (justify mirror)))'
    )
    pcb.append(
        f'  (gr_text {q(board.subtitle)} '
        f'(at {fmt(ox + bw / 2.0)} {fmt(oy - 2.2)} 0) (layer "Cmts.User") '
        f'(uuid {q(det_uuid(f"{board.slug}:cmts_sub"))}) '
        '(effects (font (size 1.1 1.1) (thickness 0.15))))'
    )

    # Place every footprint linked to its schematic UUID and net IDs
    for comp in board.components:
        sym = symbols[comp.sym]
        fp = footprints[sym.footprint]
        cuuid = det_uuid(f"{board.slug}:comp:{comp.ref}")
        fp_uuid = det_uuid(f"{board.slug}:fp:{comp.ref}")
        pad_nets: Dict[str, Tuple[int, str]] = {}
        for pnum, nname in comp.nets.items():
            if nname in net_ids:
                pad_nets[pnum] = (net_ids[nname], nname)
        pcb.append(
            render_footprint_mod(
                fp,
                standalone=False,
                ref=comp.ref,
                val=comp.val,
                x=ox + comp.px,
                y=oy + comp.py,
                rot=comp.prot,
                fp_uuid=fp_uuid,
                sch_path="/" + cuuid,
                pad_nets=pad_nets,
            )
        )

    # Starter copper traces
    for i, tr in enumerate(board.tracks):
        nid = net_ids.get(tr.net, 0)
        pcb.append(
            f'  (segment (start {fmt(ox + tr.x1)} {fmt(oy + tr.y1)}) '
            f'(end {fmt(ox + tr.x2)} {fmt(oy + tr.y2)}) '
            f'(width {fmt(tr.width)}) (layer {q(tr.layer)}) (net {nid}) '
            f'(uuid {q(det_uuid(f"{board.slug}:seg:{i}"))}))'
        )

    # Starter vias
    for i, v in enumerate(board.vias):
        nid = net_ids.get(v.net, 0)
        pcb.append(
            f'  (via (at {fmt(ox + v.x)} {fmt(oy + v.y)}) (size {fmt(v.size)}) (drill {fmt(v.drill)}) '
            f'(layers "F.Cu" "B.Cu") (net {nid}) '
            f'(uuid {q(det_uuid(f"{board.slug}:via:{i}"))}))'
        )

    # GND Copper Pour Zones (press 'B' in KiCad to fill!)
    if "GND" in net_ids:
        gnd_id = net_ids["GND"]
        gnd_layers = ["In1.Cu", "B.Cu"] if board.layers == 4 else ["B.Cu"]
        inset = 0.4
        for z_idx, zlayer in enumerate(gnd_layers):
            pcb.append(
                f'  (zone (net {gnd_id}) (net_name "GND") (layer {q(zlayer)}) '
                f'(uuid {q(det_uuid(f"{board.slug}:zone:{zlayer}:{z_idx}"))}) '
                '(hatch edge 0.5) (connect_pads (clearance 0.2)) (min_thickness 0.2) '
                '(filled_areas_thickness no) '
                '(fill (thermal_gap 0.25) (thermal_bridge_width 0.25)) '
                '(polygon (pts '
                f'(xy {fmt(x0 + inset)} {fmt(y0 + inset)}) '
                f'(xy {fmt(x1 - inset)} {fmt(y0 + inset)}) '
                f'(xy {fmt(x1 - inset)} {fmt(y1 - inset)}) '
                f'(xy {fmt(x0 + inset)} {fmt(y1 - inset)})'
                ')))'
            )

    pcb.append(')')
    (proj_dir / f"{board.slug}.kicad_pcb").write_text("\n".join(pcb) + "\n")


# =============================================================================
# 4. THE 4 HARDWARE OPTIONS FROM docs/IC_PROPOSALS.md
# =============================================================================

def build_boards() -> List[BoardSpec]:
    boards: List[BoardSpec] = []

    # -------------------------------------------------------------------------
    # OPTION 1: Stack 1 — Rev A Rapid Prototype Monocular Blink Pod (XIAO ESP32S3 Sense)
    # -------------------------------------------------------------------------
    boards.append(
        BoardSpec(
            slug="stack1-revA-xiao-pod",
            title="AndBlink Stack 1 (Rev A) — XIAO ESP32S3 Sense Monocular Blink Pod",
            subtitle="2-Layer 36x28mm Carrier | XIAO ESP32S3 Sense + IEC 62471 Eye-Safe SFH 4043/4053 NIR Strobe + LiPo BLE",
            rev="RevA-v0.1",
            layers=2,
            board_w=36.0,
            board_h=28.0,
            corner_r=2.0,
            notes=[
                "OPTION 1 (STACK 1 — REV A RAPID PROTOTYPE): Plug-in carrier for Seeed XIAO ESP32S3 Sense (~$16-22 total BOM).",
                "3DoF IMU: Reuses VITURE Pro 2 built-in IMU (VID 0x35CA) on Android — zero IMU IC needed on this pod (ADR-004).",
                "IEC 62471 EYE SAFETY (ADR-005): R1=390 Ohm clamps DC fault current <= 4.7 mA; C1+R2 AC-coupled RC gate cuts off stuck-HIGH GPIO in <10 ms.",
            ],
            components=[
                ComponentSpec(
                    "U1", "XIAO_ESP32S3_Sense", "XIAO_ESP32S3_Sense",
                    91.44, 81.28, 11.5, 14.0, 0.0,
                    {"1": "NIR_STROBE_GPIO", "2": "STATUS_LED_GPIO", "12": "+3V3", "13": "GND", "14": "+5V"},
                ),
                # IEC 62471 Hardware-Safe NIR LED Strobe Driver (right bay, x=23..33)
                ComponentSpec("C1", "C_0402", "100nF_WDG", 152.4, 60.96, 23.0, 3.0, 0.0, {"1": "NIR_STROBE_GPIO", "2": "NIR_GATE"}),
                ComponentSpec("R2", "R_0402", "100k_WDG", 152.4, 73.66, 23.0, 5.2, 0.0, {"1": "NIR_GATE", "2": "GND"}),
                ComponentSpec("Q1", "NMOS_SOT23", "BSS138", 182.88, 66.04, 27.5, 4.5, 0.0, {"1": "NIR_GATE", "2": "GND", "3": "NIR_LED_K"}),
                ComponentSpec("R1", "R_0402", "390R_ILIM", 213.36, 55.88, 32.5, 3.0, 0.0, {"1": "+3V3", "2": "NIR_LED_A"}),
                ComponentSpec("D1", "LED_NIR_SFH4043", "SFH4043_940nm", 243.84, 55.88, 32.5, 5.2, 0.0, {"1": "NIR_LED_A", "2": "NIR_LED_K"}),
                ComponentSpec("J1", "JST_SH_2P", "NIR_STALK_EXT", 243.84, 73.66, 32.5, 11.0, 90.0, {"1": "NIR_LED_A", "2": "NIR_LED_K"}),
                # Status LED + LiPo Battery + Power Switch
                ComponentSpec("R3", "R_0402", "1k", 152.4, 96.52, 23.0, 8.0, 0.0, {"1": "STATUS_LED_GPIO", "2": "STAT_A"}),
                ComponentSpec("D2", "LED_NIR_SFH4043", "LED_GREEN_0402", 182.88, 96.52, 23.0, 10.2, 0.0, {"1": "STAT_A", "2": "GND"}),
                ComponentSpec("J2", "JST_SH_2P", "LIPO_1S_150mAh", 213.36, 96.52, 32.5, 19.5, 90.0, {"1": "VBAT_RAW", "2": "GND"}),
                ComponentSpec("SW1", "SW_Tactile", "PWR_BTN", 243.84, 96.52, 25.0, 16.0, 0.0, {"1": "VBAT_RAW", "2": "+5V", "3": "VBAT_RAW", "4": "+5V"}),
                ComponentSpec("C2", "C_0603", "10uF", 152.4, 114.3, 24.5, 21.0, 0.0, {"1": "+3V3", "2": "GND"}),
                ComponentSpec("C3", "C_0402", "100nF", 182.88, 114.3, 24.5, 23.5, 0.0, {"1": "+3V3", "2": "GND"}),
                # M2 Temple Clip Mounting Holes
                ComponentSpec("H1", "MountingHole_M2", "M2_Clip_L", 213.36, 114.3, 25.0, 26.2, 0.0, {}),
                ComponentSpec("H2", "MountingHole_M2", "M2_Clip_R", 243.84, 114.3, 33.5, 25.8, 0.0, {}),
            ],
            tracks=[
                TrackSpec("NIR_STROBE_GPIO", 19.12, 6.38, 22.5, 3.0, 0.2, "F.Cu"),
                TrackSpec("NIR_LED_A", 32.5, 3.0, 32.5, 10.5, 0.25, "F.Cu"),
                TrackSpec("NIR_LED_K", 27.5, 3.4, 32.5, 5.2, 0.25, "F.Cu"),
                TrackSpec("+3V3", 19.12, 11.46, 24.5, 21.0, 0.35, "F.Cu"),
            ],
            vias=[ViaSpec("GND", 23.0, 6.8), ViaSpec("GND", 28.0, 12.5)],
        )
    )

    # -------------------------------------------------------------------------
    # OPTION 2: Stack 2 — Rev B Custom Wired/BLE Monocular Blink Pod (ESP32-S3 + HM0360)
    # -------------------------------------------------------------------------
    boards.append(
        BoardSpec(
            slug="stack2-revB-esp32s3-pod",
            title="AndBlink Stack 2 (Rev B) — ESP32-S3 + HM0360 Monocular Blink Pod",
            subtitle="4-Layer 36x22mm Custom Pod | ESP32-S3-FN8 + Himax HM0360 FPC + USB 2.0 Tether / BLE 5.0 + SFH 4043",
            rev="RevB-v0.1",
            layers=4,
            board_w=36.0,
            board_h=22.0,
            corner_r=1.5,
            notes=[
                "OPTION 2 (STACK 2 — REV B PRODUCTION WIRED/BLE POD): Bus-powered from Module B Hub Port 2 (or BLE 5.0), ~210-350 mW.",
                "STACKUP: 4-Layer JLC04161H-3313 (F.Cu / In1.Cu GND / In2.Cu PWR / B.Cu); USB 2.0 D+/D- routed 90 Ohm diff pair.",
                "OPTICS & SAFETY: Himax HM0360 16-pin 0.5mm FPC (2.8V AVDD + 1.8V DVDD LDOs) + IEC 62471 hardware-limited SFH 4043 940nm strobe.",
            ],
            components=[
                ComponentSpec(
                    "U1", "ESP32_S3_FN8", "ESP32-S3-FN8",
                    114.3, 96.52, 16.5, 11.0, 0.0,
                    {
                        "1": "RF_ANT", "2": "+3V3", "3": "CHIP_EN",
                        "4": "CAM_D0", "5": "CAM_D1", "6": "CAM_D2", "7": "CAM_D3",
                        "8": "CAM_XCLK", "9": "CAM_PCLK", "10": "CAM_VSYNC", "11": "CAM_HREF",
                        "12": "I2C_SDA", "13": "I2C_SCL",
                        "19": "USB_DN", "20": "USB_DP", "27": "BOOT_BTN", "28": "NIR_STROBE",
                        "37": "XTAL_N", "38": "XTAL_P", "57": "GND",
                    },
                ),
                # Camera FPC (Himax HM0360) on left edge
                ComponentSpec(
                    "J1", "FPC_16P_HM0360", "HM0360_FPC_16P",
                    45.72, 96.52, 3.0, 11.0, -90.0,
                    {
                        "1": "GND", "2": "+2V8_CAM", "3": "+1V8_CAM",
                        "4": "I2C_SDA", "5": "I2C_SCL", "6": "CAM_XCLK", "7": "CAM_PCLK",
                        "8": "CAM_VSYNC", "9": "CAM_HREF", "10": "CAM_D0", "11": "CAM_D1",
                        "12": "CAM_D2", "13": "CAM_D3", "14": "NIR_STROBE", "15": "NIR_LED_K", "16": "GND",
                    },
                ),
                # 4-Pin USB 2.0 Pod Tether (right edge) + ESD
                ComponentSpec("J2", "JST_SH_4P", "USB2_TETHER", 190.5, 66.04, 33.2, 11.0, 90.0, {"1": "+5V_USB", "2": "USB_DN_EXT", "3": "USB_DP_EXT", "4": "GND"}),
                ComponentSpec("D3", "ESD_USB2_SOT23_6", "USBLC6-2SC6", 167.64, 66.04, 26.5, 11.0, 0.0, {"1": "USB_DN_EXT", "2": "GND", "3": "USB_DP_EXT", "4": "USB_DP", "5": "+5V_USB", "6": "USB_DN"}),
                # 40 MHz Crystal + 2.4 GHz Chip Antenna
                ComponentSpec("Y1", "Crystal_4P", "40MHz_10ppm", 167.64, 96.52, 26.2, 17.5, 0.0, {"1": "XTAL_P", "2": "GND", "3": "XTAL_N", "4": "GND"}),
                ComponentSpec("ANT1", "Chip_Antenna", "2.4GHz_BLE", 190.5, 96.52, 32.5, 3.0, 0.0, {"1": "RF_ANT", "2": "GND"}),
                # Power Tree: 3.3V Main + 2.8V AVDD + 1.8V DVDD
                ComponentSpec("U2", "LDO_SOT23_5", "AP2112K-3.3", 50.8, 165.1, 26.5, 4.2, 0.0, {"1": "+5V_USB", "2": "GND", "3": "+5V_USB", "5": "+3V3"}),
                ComponentSpec("U3", "LDO_SOT23_5", "AP2112K-2.8", 91.44, 165.1, 9.0, 3.5, 0.0, {"1": "+3V3", "2": "GND", "3": "+3V3", "5": "+2V8_CAM"}),
                ComponentSpec("U4", "LDO_SOT23_5", "AP2112K-1.8", 132.08, 165.1, 9.0, 18.5, 0.0, {"1": "+3V3", "2": "GND", "3": "+3V3", "5": "+1V8_CAM"}),
                # IEC 62471 Hardware-Safe NIR LED Strobe (SFH 4043 940nm)
                ComponentSpec("C5", "C_0402", "100nF_WDG", 177.8, 152.4, 14.0, 2.5, 0.0, {"1": "NIR_STROBE", "2": "NIR_GATE"}),
                ComponentSpec("R2", "R_0402", "100k_WDG", 177.8, 165.1, 16.5, 2.5, 0.0, {"1": "NIR_GATE", "2": "GND"}),
                ComponentSpec("Q1", "NMOS_SOT23", "BSS138", 208.28, 157.48, 20.5, 3.5, 0.0, {"1": "NIR_GATE", "2": "GND", "3": "NIR_LED_K"}),
                ComponentSpec("R1", "R_0402", "390R_ILIM", 238.76, 152.4, 14.0, 19.5, 0.0, {"1": "+3V3", "2": "NIR_LED_A"}),
                ComponentSpec("D1", "LED_NIR_SFH4043", "SFH4043_940nm", 264.16, 152.4, 16.5, 19.5, 0.0, {"1": "NIR_LED_A", "2": "NIR_LED_K"}),
                # Reset / Boot & Decoupling
                ComponentSpec("R3", "R_0402", "10k_EN", 208.28, 180.34, 19.0, 19.5, 0.0, {"1": "+3V3", "2": "CHIP_EN"}),
                ComponentSpec("C1", "C_0603", "10uF", 50.8, 190.5, 21.8, 19.5, 0.0, {"1": "+3V3", "2": "GND"}),
                ComponentSpec("C2", "C_0402", "100nF", 81.28, 190.5, 9.0, 8.2, 0.0, {"1": "+2V8_CAM", "2": "GND"}),
                ComponentSpec("C3", "C_0402", "100nF", 111.76, 190.5, 9.0, 13.8, 0.0, {"1": "+1V8_CAM", "2": "GND"}),
                ComponentSpec("SW1", "SW_Tactile", "BOOT", 238.76, 180.34, 32.0, 18.8, 0.0, {"1": "BOOT_BTN", "2": "GND", "3": "BOOT_BTN", "4": "GND"}),
            ],
            tracks=[
                TrackSpec("USB_DP", 31.6, 11.5, 26.5, 11.0, 0.13, "F.Cu"),
                TrackSpec("USB_DN", 31.6, 10.5, 26.5, 11.0, 0.13, "F.Cu"),
                TrackSpec("+3V3", 26.5, 4.2, 16.5, 11.0, 0.35, "In2.Cu"),
                TrackSpec("RF_ANT", 20.5, 7.5, 31.0, 3.0, 0.30, "F.Cu"),
            ],
            vias=[ViaSpec("GND", 16.5, 11.0), ViaSpec("GND", 15.5, 10.0), ViaSpec("GND", 17.5, 12.0), ViaSpec("+3V3", 23.5, 6.0)],
        )
    )

    # -------------------------------------------------------------------------
    # OPTION 3: Stack 3 — Rev C Ultra-Low-Power Wireless Pod (HX6538 + nRF52840 + HM0360)
    # -------------------------------------------------------------------------
    boards.append(
        BoardSpec(
            slug="stack3-revC-wiseeye2-pod",
            title="AndBlink Stack 3 (Rev C) — WiseEye2 HX6538 + nRF52840 Ultra-Low-Power Pod",
            subtitle="4-Layer 40x22mm Wireless Pod | HX6538 Ethos-U55 NPU (~12-25 mW) + nRF52840 BLE 5.3 + HM0360 + LiPo",
            rev="RevC-v0.1",
            layers=4,
            board_w=40.0,
            board_h=22.0,
            corner_r=1.5,
            notes=[
                "OPTION 3 (STACK 3 — REV C ULTRA-LOW-POWER WIRELESS): ~12-25 mW total pod draw (30-40 hrs on 150 mAh LiPo!).",
                "DUAL-CHIP ARCHITECTURE: Himax HX6538 runs on-chip Ethos-U55 blink CNN -> wakes nRF52840 over SPI/IRQ -> 28B BLE 5.3 Notify.",
                "SAFETY: Hardware current-limited SFH 4043 940nm strobe synced to HM0360 exposure (ADR-005).",
            ],
            components=[
                ComponentSpec(
                    "U1", "HX6538_WiseEye2", "HX6538_WE2",
                    101.6, 91.44, 13.0, 11.0, 0.0,
                    {
                        "A1": "+1V8", "A2": "+3V3",
                        "B1": "CAM_D0", "B2": "CAM_D1", "C1": "CAM_D2", "C2": "CAM_D3",
                        "D1": "CAM_PCLK", "D2": "CAM_MCLK", "E1": "CAM_FVLD", "E2": "CAM_LVLD",
                        "F1": "I2C_SDA", "F2": "I2C_SCL",
                        "A8": "SPI_SCK", "B8": "SPI_MOSI", "C8": "SPI_MISO", "D8": "SPI_CSN",
                        "E8": "BLINK_IRQ", "F8": "NIR_STROBE", "H1": "GND", "H8": "GND",
                    },
                ),
                ComponentSpec(
                    "U2", "nRF52840_QFN48", "nRF52840",
                    182.88, 91.44, 24.5, 11.0, 0.0,
                    {
                        "1": "+3V3", "2": "+5V_USB", "3": "USB_DN", "4": "USB_DP",
                        "10": "SPI_SCK", "11": "SPI_MOSI", "12": "SPI_MISO", "13": "SPI_CSN",
                        "14": "BLINK_IRQ", "24": "RF_ANT", "30": "XC1", "31": "XC2",
                        "40": "NRF_RST", "49": "GND",
                    },
                ),
                ComponentSpec(
                    "J1", "FPC_16P_HM0360", "HM0360_FPC_16P",
                    38.1, 91.44, 3.0, 11.0, -90.0,
                    {
                        "1": "GND", "2": "+2V8_CAM", "3": "+1V8",
                        "4": "I2C_SDA", "5": "I2C_SCL", "6": "CAM_MCLK", "7": "CAM_PCLK",
                        "8": "CAM_FVLD", "9": "CAM_LVLD", "10": "CAM_D0", "11": "CAM_D1",
                        "12": "CAM_D2", "13": "CAM_D3", "14": "NIR_STROBE", "15": "NIR_LED_K", "16": "GND",
                    },
                ),
                # BLE Crystal & Antenna (right side)
                ComponentSpec("Y1", "Crystal_4P", "32MHz_10ppm", 233.68, 76.2, 32.0, 18.0, 0.0, {"1": "XC1", "2": "GND", "3": "XC2", "4": "GND"}),
                ComponentSpec("ANT1", "Chip_Antenna", "2.4GHz_BLE", 233.68, 96.52, 36.5, 3.0, 0.0, {"1": "RF_ANT", "2": "GND"}),
                # LiPo Battery + Charger + USB Charge/Tether Port
                ComponentSpec("J2", "JST_SH_2P", "LIPO_150mAh", 45.72, 160.02, 37.2, 11.5, 90.0, {"1": "VBAT", "2": "GND"}),
                ComponentSpec("J3", "JST_SH_4P", "USB2_CHG_DATA", 45.72, 182.88, 24.5, 19.3, 180.0, {"1": "+5V_USB", "2": "USB_DN", "3": "USB_DP", "4": "GND"}),
                ComponentSpec("U3", "LDO_SOT23_5", "MCP73831_CHG", 91.44, 165.1, 31.5, 4.0, 0.0, {"1": "+5V_USB", "2": "GND", "3": "CHG_PROG", "5": "VBAT"}),
                ComponentSpec("U4", "LDO_SOT23_5", "TPS7A02-3.3", 132.08, 165.1, 25.0, 3.2, 0.0, {"1": "VBAT", "2": "GND", "3": "VBAT", "5": "+3V3"}),
                ComponentSpec("U5", "LDO_SOT23_5", "TPS7A02-1.8", 172.72, 165.1, 18.5, 3.2, 0.0, {"1": "+3V3", "2": "GND", "3": "+3V3", "5": "+1V8"}),
                ComponentSpec("U6", "LDO_SOT23_5", "TPS7A02-2.8", 213.36, 165.1, 9.0, 3.2, 0.0, {"1": "+3V3", "2": "GND", "3": "+3V3", "5": "+2V8_CAM"}),
                # IEC 62471 NIR Strobe (bottom-left bay)
                ComponentSpec("C5", "C_0402", "100nF_WDG", 254.0, 152.4, 8.5, 18.0, 0.0, {"1": "NIR_STROBE", "2": "NIR_GATE"}),
                ComponentSpec("R2", "R_0402", "100k_WDG", 254.0, 165.1, 11.2, 18.0, 0.0, {"1": "NIR_GATE", "2": "GND"}),
                ComponentSpec("Q1", "NMOS_SOT23", "BSS138", 284.48, 157.48, 15.5, 18.5, 0.0, {"1": "NIR_GATE", "2": "GND", "3": "NIR_LED_K"}),
                ComponentSpec("R1", "R_0402", "390R_ILIM", 314.96, 152.4, 13.0, 2.5, 0.0, {"1": "+3V3", "2": "NIR_LED_A"}),
                ComponentSpec("D1", "LED_NIR_SFH4043", "SFH4043_940nm", 340.36, 152.4, 15.2, 2.5, 0.0, {"1": "NIR_LED_A", "2": "NIR_LED_K"}),
                ComponentSpec("C1", "C_0603", "10uF", 91.44, 190.5, 32.0, 12.0, 0.0, {"1": "+3V3", "2": "GND"}),
            ],
            tracks=[
                TrackSpec("SPI_SCK", 15.8, 10.0, 21.0, 10.0, 0.15, "F.Cu"),
                TrackSpec("SPI_MOSI", 15.8, 10.6, 21.0, 10.6, 0.15, "F.Cu"),
                TrackSpec("SPI_MISO", 15.8, 11.2, 21.0, 11.2, 0.15, "F.Cu"),
                TrackSpec("BLINK_IRQ", 15.8, 11.8, 21.0, 11.8, 0.15, "F.Cu"),
                TrackSpec("RF_ANT", 28.0, 8.0, 35.0, 3.0, 0.30, "F.Cu"),
            ],
            vias=[ViaSpec("GND", 24.5, 11.0), ViaSpec("GND", 13.0, 11.0), ViaSpec("+3V3", 19.0, 7.0)],
        )
    )

    # -------------------------------------------------------------------------
    # OPTION 4: Module B — Inline USB-C DP Alt Mode + USB 2.0 Splitter Puck (VITURE Pro 2)
    # -------------------------------------------------------------------------
    boards.append(
        BoardSpec(
            slug="moduleB-usbc-splitter",
            title="AndBlink Module B — Inline USB-C DP Alt Mode + USB 2.0 Splitter (VITURE Pro 2)",
            subtitle="4-Layer 54x34mm Controlled Impedance (85 Ohm DP 1.4 / 90 Ohm USB 2.0) | TPS65988 + TUSB1046A-DCI + USB2512B",
            rev="RevB-v0.1",
            layers=4,
            board_w=54.0,
            board_h=34.0,
            corner_r=2.5,
            notes=[
                "OPTION 4 (MODULE B — INLINE USB-C SPLITTER FOR VITURE PRO 2): Single-cable Phone <-> Splitter <-> VITURE Pro 2 + Blink Pod.",
                "CRITICAL WATCH ITEM (ADR-003, 2026-12-26): USB2512B Port 1 MUST preserve VITURE USB 2.0 (VID 0x35CA) for onboard 3DoF IMU + audio!",
                "STACKUP: 4-Layer JLC04161H-3313. Route DP_IN/DP_OUT pairs at 85 Ohm diff (+/-5 mil length match) with unbroken In1.Cu GND reference.",
                "C1-C8: 100nF 0402 AC coupling caps on all 4 high-speed DP pairs; D1-D4 TPD4E05U06 (<0.42 pF) flow-through ESD protection.",
            ],
            components=[
                # 3x USB-C Receptacles + 1x Blink Pod Tether
                ComponentSpec(
                    "J1", "USB_C_24P", "USB_C_PHONE_UFP",
                    38.1, 86.36, 4.5, 16.0, -90.0,
                    {
                        "A1": "GND", "A4": "VBUS_PHONE", "A5": "CC1_PHONE", "B5": "CC2_PHONE",
                        "A6": "USB_UP_DP", "A7": "USB_UP_DN", "A8": "SBU1_PHONE", "B8": "SBU2_PHONE",
                        "A2": "DP_IN_L0P_RAW", "A3": "DP_IN_L0N_RAW", "B11": "DP_IN_L1P_RAW", "B10": "DP_IN_L1N_RAW",
                        "B2": "DP_IN_L2P_RAW", "B3": "DP_IN_L2N_RAW", "A11": "DP_IN_L3P_RAW", "A10": "DP_IN_L3N_RAW",
                        "S1": "GND",
                    },
                ),
                ComponentSpec(
                    "J2", "USB_C_24P", "USB_C_VITURE_DFP",
                    330.2, 86.36, 49.5, 16.0, 90.0,
                    {
                        "A1": "GND", "A4": "VBUS_GLASS", "A5": "CC1_GLASS", "B5": "CC2_GLASS",
                        "A6": "USB_DN1_VITURE_DP", "A7": "USB_DN1_VITURE_DN", "A8": "AUX_P", "B8": "AUX_N",
                        "A2": "DP_OUT_L0P", "A3": "DP_OUT_L0N", "B11": "DP_OUT_L1P", "B10": "DP_OUT_L1N",
                        "B2": "DP_OUT_L2P", "B3": "DP_OUT_L2N", "A11": "DP_OUT_L3P", "A10": "DP_OUT_L3N",
                        "S1": "GND",
                    },
                ),
                ComponentSpec(
                    "J3", "USB_C_16P", "USB_C_PD_CHARGE_IN",
                    38.1, 165.1, 27.0, 29.8, 0.0,
                    {"A1": "GND", "A4": "VBUS_CHG", "A5": "CC1_CHG", "B5": "CC2_CHG", "S1": "GND"},
                ),
                ComponentSpec(
                    "J4", "JST_SH_4P", "BLINK_POD_PORT2",
                    330.2, 165.1, 27.0, 3.0, 180.0,
                    {"1": "+5V_POD_LIM", "2": "USB_DN2_POD_DN", "3": "USB_DN2_POD_DP", "4": "GND"},
                ),
                # Core Active ICs
                ComponentSpec(
                    "U1", "TPS65988", "TPS65988_PD3",
                    127.0, 165.1, 16.5, 20.5, 0.0,
                    {
                        "1": "VBUS_PHONE", "2": "CC1_PHONE", "3": "CC2_PHONE", "4": "SBU1_PHONE", "5": "SBU2_PHONE",
                        "10": "VBUS_CHG", "11": "CC1_CHG", "12": "CC2_CHG", "20": "+3V3", "57": "GND",
                        "30": "VBUS_GLASS", "31": "CC1_GLASS", "32": "CC2_GLASS", "33": "AUX_P", "34": "AUX_N",
                        "40": "PD_I2C_SCL", "41": "PD_I2C_SDA",
                        "45": "FLASH_CLK", "46": "FLASH_MOSI", "47": "FLASH_MISO", "48": "FLASH_CSZ",
                    },
                ),
                ComponentSpec(
                    "U2", "TUSB1046A_DCI", "TUSB1046A-DCI",
                    195.58, 86.36, 27.0, 11.5, 90.0,
                    {
                        "1": "+3V3", "2": "DP_IN_L0P", "3": "DP_IN_L0N", "4": "DP_IN_L1P", "5": "DP_IN_L1N",
                        "6": "DP_IN_L2P", "7": "DP_IN_L2N", "8": "DP_IN_L3P", "9": "DP_IN_L3N",
                        "10": "PD_I2C_SCL", "11": "PD_I2C_SDA", "41": "GND",
                        "21": "DP_OUT_L0P", "22": "DP_OUT_L0N", "23": "DP_OUT_L1P", "24": "DP_OUT_L1N",
                        "25": "DP_OUT_L2P", "26": "DP_OUT_L2N", "27": "DP_OUT_L3P", "28": "DP_OUT_L3N",
                        "29": "AUX_P", "30": "AUX_N",
                    },
                ),
                ComponentSpec(
                    "U3", "USB2512B", "USB2512B_HUB",
                    246.38, 165.1, 37.5, 21.5, 0.0,
                    {
                        "1": "+3V3", "2": "USB_UP_DN", "3": "USB_UP_DP", "10": "HUB_X1", "11": "HUB_X2",
                        "12": "+3V3", "37": "GND",
                        "20": "USB_DN1_VITURE_DN", "21": "USB_DN1_VITURE_DP",
                        "24": "USB_DN2_POD_DN", "25": "USB_DN2_POD_DP",
                    },
                ),
                # Supporting Flash, Crystal, Power Regulators & 500mA Pod Load Switch
                ComponentSpec("U5", "SPI_Flash_SOIC8", "W25Q80_PD_CFG", 127.0, 228.6, 9.5, 29.5, 0.0, {"1": "FLASH_CSZ", "2": "FLASH_MISO", "3": "+3V3", "4": "GND", "5": "FLASH_MOSI", "6": "FLASH_CLK", "7": "+3V3", "8": "+3V3"}),
                ComponentSpec("Y1", "Crystal_4P", "24MHz", 246.38, 220.98, 44.5, 28.0, 0.0, {"1": "HUB_X1", "2": "GND", "3": "HUB_X2", "4": "GND"}),
                ComponentSpec("U4", "Buck_SOT23_6", "TPS54302_5V3A", 190.5, 228.6, 36.5, 4.2, 0.0, {"1": "GND", "2": "BUCK_SW", "3": "VBUS_CHG", "4": "+5V_SYS", "5": "VBUS_CHG", "6": "BUCK_BOOT"}),
                ComponentSpec("L1", "L_Power", "4.7uH_3A", 220.98, 228.6, 42.0, 4.2, 0.0, {"1": "BUCK_SW", "2": "+5V_SYS"}),
                ComponentSpec("U6", "LDO_SOT23_5", "AP2171_500mA", 289.56, 220.98, 19.5, 4.2, 0.0, {"1": "+5V_SYS", "2": "GND", "3": "+3V3", "5": "+5V_POD_LIM"}),
                ComponentSpec("U7", "LDO_SOT23_5", "AP2112K-3.3", 289.56, 246.38, 13.5, 4.2, 0.0, {"1": "+5V_SYS", "2": "GND", "3": "+5V_SYS", "5": "+3V3"}),
                # High-Speed DP 1.4 ESD Protection Arrays (TPD4E05U06)
                ComponentSpec("D1", "TPD4E05U06", "TPD4E05U06", 86.36, 66.04, 12.0, 10.5, 90.0, {"1": "DP_IN_L0P_RAW", "2": "DP_IN_L0N_RAW", "3": "GND", "4": "DP_IN_L1P_RAW", "5": "DP_IN_L1N_RAW", "8": "GND"}),
                ComponentSpec("D2", "TPD4E05U06", "TPD4E05U06", 86.36, 104.14, 12.0, 14.5, 90.0, {"1": "DP_IN_L2P_RAW", "2": "DP_IN_L2N_RAW", "3": "GND", "4": "DP_IN_L3P_RAW", "5": "DP_IN_L3N_RAW", "8": "GND"}),
                ComponentSpec("D3", "TPD4E05U06", "TPD4E05U06", 279.4, 66.04, 42.0, 10.5, 90.0, {"1": "DP_OUT_L0P", "2": "DP_OUT_L0N", "3": "GND", "4": "DP_OUT_L1P", "5": "DP_OUT_L1N", "8": "GND"}),
                ComponentSpec("D4", "TPD4E05U06", "TPD4E05U06", 279.4, 104.14, 42.0, 14.5, 90.0, {"1": "DP_OUT_L2P", "2": "DP_OUT_L2N", "3": "GND", "4": "DP_OUT_L3P", "5": "DP_OUT_L3N", "8": "GND"}),
                # 8x 100nF 0402 AC Coupling Capacitors on 4 DP Input Lanes
                ComponentSpec("C1", "C_0402", "100nF_AC", 137.16, 48.26, 16.5, 9.2, 0.0, {"1": "DP_IN_L0P_RAW", "2": "DP_IN_L0P"}),
                ComponentSpec("C2", "C_0402", "100nF_AC", 137.16, 58.42, 16.5, 10.8, 0.0, {"1": "DP_IN_L0N_RAW", "2": "DP_IN_L0N"}),
                ComponentSpec("C3", "C_0402", "100nF_AC", 137.16, 68.58, 16.5, 12.4, 0.0, {"1": "DP_IN_L1P_RAW", "2": "DP_IN_L1P"}),
                ComponentSpec("C4", "C_0402", "100nF_AC", 137.16, 78.74, 16.5, 14.0, 0.0, {"1": "DP_IN_L1N_RAW", "2": "DP_IN_L1N"}),
                ComponentSpec("C5", "C_0402", "100nF_AC", 137.16, 88.90, 19.5, 9.2, 0.0, {"1": "DP_IN_L2P_RAW", "2": "DP_IN_L2P"}),
                ComponentSpec("C6", "C_0402", "100nF_AC", 137.16, 99.06, 19.5, 10.8, 0.0, {"1": "DP_IN_L2N_RAW", "2": "DP_IN_L2N"}),
                ComponentSpec("C7", "C_0402", "100nF_AC", 137.16, 109.22, 19.5, 12.4, 0.0, {"1": "DP_IN_L3P_RAW", "2": "DP_IN_L3P"}),
                ComponentSpec("C8", "C_0402", "100nF_AC", 137.16, 119.38, 19.5, 14.0, 0.0, {"1": "DP_IN_L3N_RAW", "2": "DP_IN_L3N"}),
                # 4x M2 Enclosure Mounting Holes
                ComponentSpec("H1", "MountingHole_M2", "M2_TL", 330.2, 220.98, 3.0, 3.0, 0.0, {}),
                ComponentSpec("H2", "MountingHole_M2", "M2_TR", 355.6, 220.98, 51.0, 3.0, 0.0, {}),
                ComponentSpec("H3", "MountingHole_M2", "M2_BL", 330.2, 241.30, 3.0, 31.0, 0.0, {}),
                ComponentSpec("H4", "MountingHole_M2", "M2_BR", 355.6, 241.30, 51.0, 31.0, 0.0, {}),
            ],
            tracks=[
                # Starter DP 1.4 85 Ohm differential pair trunks (left UFP -> Redriver -> right VITURE DFP)
                TrackSpec("DP_IN_L0P", 17.0, 9.2, 23.5, 9.2, 0.145, "F.Cu"),
                TrackSpec("DP_IN_L0N", 17.0, 10.8, 23.5, 10.8, 0.145, "F.Cu"),
                TrackSpec("DP_OUT_L0P", 30.5, 10.0, 42.0, 10.0, 0.145, "F.Cu"),
                TrackSpec("DP_OUT_L0N", 30.5, 11.0, 42.0, 11.0, 0.145, "F.Cu"),
                # Starter USB 2.0 90 Ohm trunks from USB2512B to VITURE Port 1 & Blink Pod Port 2
                TrackSpec("USB_DN1_VITURE_DP", 41.0, 20.5, 46.5, 16.5, 0.13, "B.Cu"),
                TrackSpec("USB_DN1_VITURE_DN", 41.0, 21.5, 46.5, 17.5, 0.13, "B.Cu"),
                TrackSpec("USB_DN2_POD_DP", 36.0, 18.0, 27.5, 4.6, 0.13, "B.Cu"),
                TrackSpec("USB_DN2_POD_DN", 35.5, 18.0, 26.5, 4.6, 0.13, "B.Cu"),
                # Power rail trunk
                TrackSpec("VBUS_CHG", 27.0, 26.5, 36.5, 4.2, 0.60, "In2.Cu"),
            ],
            vias=[
                ViaSpec("GND", 17.5, 21.5),
                ViaSpec("GND", 27.0, 11.5),
                ViaSpec("GND", 37.5, 21.5),
                ViaSpec("+3V3", 13.5, 6.2),
            ],
        )
    )

    return boards


def main() -> None:
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    FP_DIR.mkdir(parents=True, exist_ok=True)

    footprints = build_footprint_catalog()
    symbols = build_symbol_catalog()

    # 1. Write shared footprint library (.pretty/*.kicad_mod)
    for fp in footprints.values():
        (FP_DIR / f"{fp.name}.kicad_mod").write_text(render_footprint_mod(fp, standalone=True) + "\n")

    # 2. Write shared symbol library (andblink.kicad_sym)
    sym_lines = [
        '(kicad_symbol_lib',
        '  (version 20231120)',
        '  (generator "andblink_kicad_gen")',
        '  (generator_version "8.0")',
    ]
    for s in symbols.values():
        sym_lines.append(render_symbol_def(s, lib_prefix=""))
    sym_lines.append(')')
    (LIB_DIR / "andblink.kicad_sym").write_text("\n".join(sym_lines) + "\n")

    # 3. Write all 4 interactive KiCad 8 projects
    boards = build_boards()
    for board in boards:
        write_project_files(board, symbols, footprints)
        print(
            f"Generated {board.slug}: {board.layers}L {board.board_w}x{board.board_h}mm, "
            f"{len(board.components)} components"
        )


if __name__ == "__main__":
    main()
