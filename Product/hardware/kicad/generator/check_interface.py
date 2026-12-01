"""Compares the board STEP with the positions of the electromechanical interface (section 3, 4 and 6).

Two steps, because pcbnew and build123d live in different Python environments:

    "<KiCad 9>/bin/python.exe" check_interface.py features <features.json>
    <build123d python> check_interface.py check <features.json> <board.step>

The first step writes the courtyards, holes and pad features of the housing-relevant parts. The
second imports the board STEP (PCB coordinates u, v; board bottom at z 0), collects the solids of
each part inside its courtyard and checks the measured positions against the interface within
0.1 mm. Exit code 1 if a check fails.
"""

from __future__ import annotations

import json
import pathlib
import sys

TOLERANCE = 0.1
BOARD_THICKNESS = 1.6
# (reference, quantity, expected value, interface source)
EXPECTED = [
    ("MK1 sound port u", "hole:U10:u", 67.3, "section 3/6"), ("MK1 sound port v", "hole:U10:v", 18.0, "section 3/6"),
    ("acoustic hole diameter", "hole:U10:d", 0.8, "section 3"),
    ("SW1 centre u", "box:SW1:cu", 78.3, "section 6"), ("SW1 centre v", "box:SW1:cv", 18.0, "section 6"),
    ("SW1 plunger top above board top", "box:SW1:top", 7.2, "section 5"),
    ("D1 centre u", "box:D1:cu", 62.3, "section 6"), ("D1 centre v", "box:D1:cv", 18.0, "section 6"),
    ("SW2 centre u", "mount:SW2:u", 50.3, "section 6"), ("SW2 centre v", "mount:SW2:v", 18.0, "section 6"),
    ("E1 shaft u", "shaft:E1:u", 82.3, "section 6"), ("E1 shaft v", "shaft:E1:v", 32.5, "section 6"),
    ("E2 shaft u", "shaft:E2:u", 82.3, "section 6"), ("E2 shaft v", "shaft:E2:v", 3.5, "section 6"),
    ("J1 nose tip u", "box:J1:umin", -1.5, "section 6: nose 0.2…2.7 → u −1.5…1.0"),
    ("J1 axis v", "box:J1:cv", 7.0, "section 6"), ("J1 body top above board top", "box:J1:top", 5.0, "section 6"),
    ("J2 shell front u", "box:J2:umin", -0.1, "section 6"), ("J2 centre v", "box:J2:cv", 23.5, "section 6"),
    ("J2 top above board top", "box:J2:top", 3.31, "section 6"),
    ("D2 lens face u", "box:D2:umin", 1.3, "section 6"), ("D2 centre v", "box:D2:cv", 15.0, "section 6"),
    ("S3 centre u", "box:S3:cu", 26.3, "section 6"), ("S3 centre v", "box:S3:cv", 5.0, "section 6"),
    ("S4 centre u", "box:S4:cu", 34.3, "section 6"), ("S4 centre v", "box:S4:cv", 5.0, "section 6"),
    ("U1 rear edge u", "box:U1:umin", 94.8, "section 6"), ("U1 antenna end u", "box:U1:umax", 120.3, "section 6"),
    ("U1 centre v", "box:U1:cv", 18.0, "section 6"),
    ("H1 u", "hole:H1:u", 3.8, "section 4"), ("H1 v", "hole:H1:v", 32.5, "section 4"),
    ("H2 u", "hole:H2:u", 68.3, "section 4"), ("H2 v", "hole:H2:v", 31.5, "section 4"),
    ("H3 u", "hole:H3:u", 68.3, "section 4"), ("H3 v", "hole:H3:v", 4.5, "section 4"),
    ("H4 u", "hole:H4:u", 95.8, "section 4"), ("H4 v", "hole:H4:v", 31.5, "section 4"),
    ("H5 u", "hole:H5:u", 95.8, "section 4"), ("H5 v", "hole:H5:v", 4.5, "section 4"),
    ("mounting hole diameter", "hole:H1:d", 2.7, "section 3"),
    ("board length", "board:length", 114.3, "section 3"), ("board width", "board:width", 36.0, "section 3"),
    ("board thickness", "board:thickness", 1.6, "section 3"),
]
REPORTED = [("J3 body (bottom)", "J3", "interface: u 0.7…5.7, v 19.0…26.95; moved, see design-notes.md section 9")]


def features(output: str) -> None:
    import pcbnew

    board = pcbnew.LoadBoard(str(pathlib.Path(__file__).resolve().parent.parent / "DigitalStethoscope.kicad_pcb"))
    origin = board.GetDesignSettings().GetAuxOrigin()

    def uv(point):
        return pcbnew.ToMM(point.x - origin.x), pcbnew.ToMM(origin.y - point.y)

    data = {"courtyards": {}, "holes": {}, "shafts": {}}
    box = board.GetBoardEdgesBoundingBox()
    edge_width = 0.1
    data["board"] = {"length": pcbnew.ToMM(box.GetWidth()) - edge_width, "width": pcbnew.ToMM(box.GetHeight()) - edge_width,
                     "thickness": pcbnew.ToMM(board.GetDesignSettings().GetBoardThickness())}
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        layer = pcbnew.B_CrtYd if footprint.IsFlipped() else pcbnew.F_CrtYd
        courtyard = footprint.GetCourtyard(layer).BBox()
        u1, v1 = uv(pcbnew.VECTOR2I(courtyard.GetLeft(), courtyard.GetBottom()))
        u2, v2 = uv(pcbnew.VECTOR2I(courtyard.GetRight(), courtyard.GetTop()))
        data["courtyards"][reference] = [u1, v1, u2, v2, footprint.IsFlipped()]
        for pad in footprint.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and (reference.startswith("H") or reference == "U10"):
                u, v = uv(pad.GetPosition())
                data["holes"][reference] = {"u": u, "v": v, "d": pcbnew.ToMM(pad.GetDrillSize().x)}
        if reference in ("E1", "E2", "SW2"):
            numbers = ("4", "5") if reference != "SW2" else ("5", "6")
            mounts = [uv(pad.GetPosition()) for pad in footprint.Pads() if pad.GetNumber() in numbers]
            data["shafts"][reference] = {"u": sum(p[0] for p in mounts) / 2, "v": sum(p[1] for p in mounts) / 2}
    pathlib.Path(output).write_text(json.dumps(data, indent=1), encoding="utf-8")


def check(feature_file: str, step_file: str) -> int:
    from build123d import import_step

    data = json.loads(pathlib.Path(feature_file).read_text(encoding="utf-8"))
    solids = import_step(step_file).solids()
    boxes = []
    for solid in solids:
        bb = solid.bounding_box()
        boxes.append((bb.min.X, bb.min.Y, bb.min.Z, bb.max.X, bb.max.Y, bb.max.Z))
    measured = {}

    def part_box(reference):
        u1, v1, u2, v2, bottom = data["courtyards"][reference]
        margin = 0.5
        selected = [b for b in boxes
                    if u1 - margin <= (b[0] + b[3]) / 2 <= u2 + margin and v1 - margin <= (b[1] + b[4]) / 2 <= v2 + margin
                    and ((b[5] <= 0.01) if bottom else b[5] > BOARD_THICKNESS + 0.05)
                    and (b[3] - b[0]) < 40]
        if not selected:
            return None
        return (min(b[0] for b in selected), min(b[1] for b in selected), min(b[2] for b in selected),
                max(b[3] for b in selected), max(b[4] for b in selected), max(b[5] for b in selected))

    failures = 0
    print("| Check | Interface | Board | Δ | Result |")
    print("|---|---|---|---|---|")
    for label, quantity, expected, source in EXPECTED:
        kind, *rest = quantity.split(":")
        value = None
        if kind == "hole":
            hole = data["holes"].get(rest[0])
            value = hole[rest[1]] if hole else None
        elif kind in ("shaft", "mount"):
            value = data["shafts"][rest[0]][rest[1]]
        elif kind == "board":
            value = data["board"][rest[0]]
        elif kind == "box":
            box = part_box(rest[0])
            if box:
                value = {"cu": (box[0] + box[3]) / 2, "cv": (box[1] + box[4]) / 2, "umin": box[0], "umax": box[3],
                         "top": box[5] - BOARD_THICKNESS}[rest[1]]
        if value is None:
            print(f"| {label} | {expected:.2f} | missing | | FAIL |")
            failures += 1
            continue
        delta = value - expected
        passed = abs(delta) <= TOLERANCE + 1e-9
        failures += not passed
        print(f"| {label} | {expected:.2f} ({source}) | {value:.2f} | {delta:+.2f} | {'pass' if passed else 'FAIL'} |")
    for label, reference, note in REPORTED:
        box = part_box(reference)
        if box:
            print(f"| {label} | {note} | u {box[0]:.2f}…{box[3]:.2f}, v {box[1]:.2f}…{box[4]:.2f}, z {box[2]:.2f}…{box[5]:.2f} | | deviation |")
    print(f"\n{len(EXPECTED) - failures} of {len(EXPECTED)} position checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    if sys.argv[1] == "features":
        features(sys.argv[2])
    else:
        sys.exit(check(sys.argv[2], sys.argv[3]))
