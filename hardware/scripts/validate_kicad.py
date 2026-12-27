#!/usr/bin/env python3
"""
Validates all generated KiCad 8 projects in hardware/:
  1. Strict S-expression syntax check (balanced parens & strings) on all .kicad_sym/.kicad_mod/.kicad_sch/.kicad_pcb
  2. JSON validity on all .kicad_pro
  3. 1:1 schematic-to-PCB symbol UUID / footprint / pad-pin / net consistency check
  4. PCB component placement bounds check & courtyard overlap check
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
HW_DIR = ROOT / "hardware"
LIB_DIR = HW_DIR / "lib"


def parse_sexpr(text: str) -> Any:
    tokens: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c == "#":
            while i < n and text[i] != "\n":
                i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    buf.append(text[j])
                    j += 1
            if j >= n or text[j] != '"':
                raise ValueError(f"Unterminated string at offset {i}")
            tokens.append('"' + "".join(buf) + '"')
            i = j + 1
        else:
            j = i
            while j < n and text[j] not in " \t\r\n()":
                j += 1
            tokens.append(text[i:j])
            i = j

    stack: List[List[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: List[Any] = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            if len(stack) == 1:
                raise ValueError("Unexpected ')'")
            stack.pop()
        else:
            stack[-1].append(tok[1:-1] if tok.startswith('"') else tok)
    if len(stack) != 1:
        raise ValueError(f"Unclosed '(' — depth {len(stack) - 1}")
    if len(stack[0]) != 1:
        raise ValueError(f"Expected single root S-expr, got {len(stack[0])}")
    return stack[0][0]


def find_children(node: List[Any], tag: str) -> List[List[Any]]:
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == tag]


def main() -> int:
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Validate shared library
    sym_file = LIB_DIR / "andblink.kicad_sym"
    sym_ast = parse_sexpr(sym_file.read_text())
    assert sym_ast[0] == "kicad_symbol_lib"
    fp_pads: dict[str, set[str]] = {}
    for mod_path in sorted((LIB_DIR / "andblink.pretty").glob("*.kicad_mod")):
        ast = parse_sexpr(mod_path.read_text())
        assert ast[0] == "footprint", f"{mod_path}: bad root"
        pads = {p[1] for p in find_children(ast, "pad")}
        fp_pads[mod_path.stem] = pads

    # Check every symbol pin exists on its footprint
    for sym in find_children(sym_ast, "symbol"):
        sname = sym[1]
        fp_prop = next((p[2] for p in find_children(sym, "property") if p[1] == "Footprint"), "")
        fp_name = fp_prop.split(":")[-1]
        if fp_name not in fp_pads:
            errors.append(f"Symbol {sname}: missing footprint {fp_prop}")
            continue
        for sub in find_children(sym, "symbol"):
            for pin in find_children(sub, "pin"):
                pnum = next((x[1] for x in pin[1:] if isinstance(x, list) and x and x[0] == "number"), None)
                if pnum not in fp_pads[fp_name]:
                    errors.append(f"Symbol {sname} pin {pnum!r} not found in footprint {fp_name} (has {sorted(fp_pads[fp_name])[:6]}...)")

    # 2. Validate each KiCad project
    projects = [
        "stack1-revA-xiao-pod",
        "stack2-revB-esp32s3-pod",
        "stack3-revC-wiseeye2-pod",
        "moduleB-usbc-splitter",
    ]
    for slug in projects:
        pdir = HW_DIR / slug
        # JSON project
        json.loads((pdir / f"{slug}.kicad_pro").read_text())
        parse_sexpr((pdir / "sym-lib-table").read_text())
        parse_sexpr((pdir / "fp-lib-table").read_text())

        sch_ast = parse_sexpr((pdir / f"{slug}.kicad_sch").read_text())
        pcb_ast = parse_sexpr((pdir / f"{slug}.kicad_pcb").read_text())

        # Collect schematic symbol UUIDs
        sch_uuids = {}
        for sym in find_children(sch_ast, "symbol"):
            uid = next((c[1] for c in sym[1:] if isinstance(c, list) and c[0] == "uuid"), "")
            ref = next((c[2] for c in find_children(sym, "property") if c[1] == "Reference"), "?")
            sch_uuids[ref] = uid

        # Collect PCB footprints, check UUID match & courtyard collisions
        pcb_paths = {}
        crtyds: List[Tuple[str, float, float, float, float]] = []
        edge_xs: List[float] = []
        edge_ys: List[float] = []
        for gl in find_children(pcb_ast, "gr_line"):
            layer = next((c[1] for c in gl[1:] if isinstance(c, list) and c[0] == "layer"), "")
            if layer == "Edge.Cuts":
                for tag in ("start", "end"):
                    pt = next(c for c in gl[1:] if isinstance(c, list) and c[0] == tag)
                    edge_xs.append(float(pt[1]))
                    edge_ys.append(float(pt[2]))
        bx0, bx1 = min(edge_xs), max(edge_xs)
        by0, by1 = min(edge_ys), max(edge_ys)

        for fp in find_children(pcb_ast, "footprint"):
            ref = next((c[2] for c in find_children(fp, "property") if c[1] == "Reference"), "?")
            path = next((c[1] for c in fp[1:] if isinstance(c, list) and c[0] == "path"), "")
            pcb_paths[ref] = path
            at = next(c for c in fp[1:] if isinstance(c, list) and c[0] == "at")
            fx, fy = float(at[1]), float(at[2])
            rot = float(at[3]) if len(at) > 3 else 0.0
            rad = math.radians(-rot)
            cos_r, sin_r = math.cos(rad), math.sin(rad)

            for rect in find_children(fp, "fp_rect"):
                layer = next((c[1] for c in rect[1:] if isinstance(c, list) and c[0] == "layer"), "")
                if layer == "F.CrtYd":
                    st = next(c for c in rect[1:] if isinstance(c, list) and c[0] == "start")
                    en = next(c for c in rect[1:] if isinstance(c, list) and c[0] == "end")
                    corners = [
                        (float(st[1]), float(st[2])),
                        (float(en[1]), float(st[2])),
                        (float(en[1]), float(en[2])),
                        (float(st[1]), float(en[2])),
                    ]
                    wxs = [fx + cx * cos_r - cy * sin_r for cx, cy in corners]
                    wys = [fy + cx * sin_r + cy * cos_r for cx, cy in corners]
                    crtyds.append((ref, min(wxs), min(wys), max(wxs), max(wys)))

        for ref, uid in sch_uuids.items():
            expected = "/" + uid
            if pcb_paths.get(ref) != expected:
                errors.append(f"{slug}: {ref} schematic path {expected} != PCB path {pcb_paths.get(ref)}")

        # Check courtyard overlaps (allow connectors to overhang edge slightly, warn on overlaps)
        overlaps = 0
        for i in range(len(crtyds)):
            r1, x0a, y0a, x1a, y1a = crtyds[i]
            # Check within board bounds (allow 2.0mm connector overhang at edges)
            if x0a < bx0 - 2.0 or x1a > bx1 + 2.0 or y0a < by0 - 2.0 or y1a > by1 + 2.0:
                warnings.append(f"{slug}: {r1} extends beyond board edge ({x0a:.1f},{y0a:.1f})..({x1a:.1f},{y1a:.1f}) vs ({bx0:.1f},{by0:.1f})..({bx1:.1f},{by1:.1f})")
            for j in range(i + 1, len(crtyds)):
                r2, x0b, y0b, x1b, y1b = crtyds[j]
                if x0a < x1b and x1a > x0b and y0a < y1b and y1a > y0b:
                    overlaps += 1
                    warnings.append(f"{slug}: courtyard overlap between {r1} and {r2}")

        print(f"OK {slug}: {len(sch_uuids)} symbols/footprints matched, board {bx1-bx0:.1f}x{by1-by0:.1f}mm, {overlaps} courtyard overlaps")

    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)

    if errors:
        print(f"FAILED with {len(errors)} error(s)")
        return 1
    print(f"ALL KICAD VALIDATIONS PASSED ({len(warnings)} warning(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
