"""Compares the board STEP with the positions of the electromechanical interface (sections 3, 4, 6 and 13).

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
    ("acoustic hole diameter", "hole:U10:d", 0.6, "section 6/9"),
    ("SW1 centre u", "box:SW1:cu", 78.3, "section 6"), ("SW1 centre v", "box:SW1:cv", 18.0, "section 6"),
    ("SW1 plunger top above board top", "box:SW1:top", 7.2, "section 5"),
    ("D1 centre u", "box:D1:cu", 10.3, "section 6"), ("D1 centre v", "box:D1:cv", 18.0, "section 6"),
    ("SW2 centre u", "mount:SW2:u", 22.3, "section 6/13"), ("SW2 centre v", "mount:SW2:v", 18.0, "section 6/13"),
    ("SW2 terminal 1 u", "mount:SW2:pin1u", 18.3, "section 13"), ("SW2 terminal 1 v", "mount:SW2:pin1v", 15.25, "section 13"),
    ("E1 shaft u", "shaft:E1:u", 82.3, "section 6"), ("E1 shaft v", "shaft:E1:v", 33.5, "section 6"),
    ("E2 shaft u", "shaft:E2:u", 82.3, "section 6"), ("E2 shaft v", "shaft:E2:v", 2.5, "section 6"),
    ("J1 nose tip u", "box:J1:umin", -1.5, "section 6: nose 0.2…2.7 → u −1.5…1.0"),
    ("J1 axis v", "box:J1:cv", 7.0, "section 6"), ("J1 body top above board top", "box:J1:top", 5.0, "section 6"),
    ("J2 shell front u", "box:J2:umin", 0.15, "section 6/13"), ("J2 centre v", "box:J2:cv", 23.5, "section 6"),
    ("J2 top above board top", "box:J2:top", 3.31, "section 6"),
    ("D2 lens face u", "box:D2:umin", 1.3, "section 6"), ("D2 centre v", "box:D2:cv", 15.0, "section 6"),
    ("S3 centre u", "box:S3:cu", 26.3, "section 6"), ("S3 centre v", "box:S3:cv", 5.0, "section 6"),
    ("S4 centre u", "box:S4:cu", 34.9, "section 6"), ("S4 centre v", "box:S4:cv", 4.8, "section 6"),
    ("U1 rear edge u", "box:U1:umin", 94.8, "section 6"), ("U1 antenna end u", "box:U1:umax", 120.3, "section 6"),
    ("U1 centre v", "box:U1:cv", 18.0, "section 6"),
    ("H1 u", "hole:H1:u", 3.8, "section 4"), ("H1 v", "hole:H1:v", 32.5, "section 4"),
    ("H2 u", "hole:H2:u", 68.3, "section 4"), ("H2 v", "hole:H2:v", 31.5, "section 4"),
    ("H3 u", "hole:H3:u", 68.3, "section 4"), ("H3 v", "hole:H3:v", 4.5, "section 4"),
    ("H4 u", "hole:H4:u", 95.8, "section 4"), ("H4 v", "hole:H4:v", 31.5, "section 4"),
    ("H5 u", "hole:H5:u", 95.8, "section 4"), ("H5 v", "hole:H5:v", 4.5, "section 4"),
    ("mounting hole diameter", "hole:H1:d", 2.7, "section 3"),
    ("H6 u", "hole:H6:u", 40.0, "section 13"), ("H6 v", "hole:H6:v", 4.65, "section 13"),
    ("H7 u", "hole:H7:u", 40.0, "section 13"), ("H7 v", "hole:H7:v", 31.35, "section 13"),
    ("H8 u", "hole:H8:u", 58.6, "section 13"), ("H8 v", "hole:H8:v", 4.65, "section 13"),
    ("H9 u", "hole:H9:u", 58.6, "section 13"), ("H9 v", "hole:H9:v", 31.35, "section 13"),
    ("display hole diameter", "hole:H6:d", 2.2, "section 13"),
    ("board length", "board:length", 114.3, "section 3"), ("board width", "board:width", 36.0, "section 3"),
    ("board thickness", "board:thickness", 1.6, "section 3"),
    ("J3 body rear end u", "box:J3:umin", 2.6, "section 13"), ("J3 body front end u", "box:J3:umax", 7.1, "section 13"),
    ("J3 body v min", "box:J3:vmin", 11.12, "section 13"), ("J3 body v max", "box:J3:vmax", 17.02, "section 13"),
    ("U14 centre u", "box:U14:cu", 51.5, "section 7/13"), ("U14 centre v", "box:U14:cv", 6.5, "section 7/13"),
]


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
            if reference == "SW2":
                mounts = [uv(pad.GetPosition()) for pad in footprint.Pads()]
                first = next(uv(pad.GetPosition()) for pad in footprint.Pads() if pad.GetNumber() == "1")
                data["shafts"][reference] = {"u": sum(p[0] for p in mounts) / len(mounts), "v": sum(p[1] for p in mounts) / len(mounts),
                                             "pin1u": first[0], "pin1v": first[1]}
            else:
                mounts = [uv(pad.GetPosition()) for pad in footprint.Pads() if pad.GetNumber() in ("4", "5")]
                data["shafts"][reference] = {"u": sum(p[0] for p in mounts) / 2, "v": sum(p[1] for p in mounts) / 2}
    pathlib.Path(output).write_text(json.dumps(data, indent=1), encoding="utf-8")


def load_solids(step_file: str):
    """The solids of the board STEP; a .step.zip from the release folder is unpacked first."""
    import tempfile
    import zipfile

    from build123d import import_step

    if step_file.endswith(".zip"):
        folder = tempfile.mkdtemp(prefix="board-step-")
        with zipfile.ZipFile(step_file) as archive:
            name = next(member for member in archive.namelist() if member.lower().endswith(".step"))
            archive.extract(name, folder)
        step_file = str(pathlib.Path(folder) / name)
    return import_step(step_file).solids()


def zone_checks(solids, boxes, data) -> tuple[int, int]:
    """Height and depth limits of the interface sections 7 and 13, from the bounding boxes of the part
    solids (conservative: a box is larger than its part)."""
    import math

    top = BOARD_THICKNESS
    parts = [b for b in boxes if (b[3] - b[0]) < 40]
    rows = []

    def inside(b, court):
        return court[0] - 0.5 <= (b[0] + b[3]) / 2 <= court[2] + 0.5 and court[1] - 0.5 <= (b[1] + b[4]) / 2 <= court[3] + 0.5

    def distances(b, cu, cv):
        nearest = math.hypot(max(b[0] - cu, 0, cu - b[3]), max(b[1] - cv, 0, cv - b[4]))
        farthest = max(math.hypot(x - cu, y - cv) for x in (b[0], b[3]) for y in (b[1], b[4]))
        return nearest, farthest

    # Interface section 13: nothing below the PCB bottom over the cell bay x 9.5…62.5, y ±17.75
    # (u 7.8…60.8, v 0.25…35.75), except U14 inside x 20.0…55.0, y ±15.0 (u 18.3…53.3, v 3.0…33.0),
    # at most 0.7 below the PCB bottom (z 0) with its solder. Real geometry: each solid that reaches
    # under the bay is cut with the region.
    from build123d import Box, Location

    def region(u0, u1, v0, v1):
        return Box(u1 - u0, v1 - v0, 20.0).moved(Location(((u0 + u1) / 2, (v0 + v1) / 2, -10.0)))

    bay = region(7.8, 60.8, 0.25, 35.75)
    sensor_zone = region(18.3, 53.3, 3.0, 33.0)
    for label, zone, limit in (("lowest point over the cell bay outside the U14 zone, below the PCB bottom", bay - sensor_zone, 0.0),
                               ("lowest point inside the U14 zone u 18.3…53.3, v 3.0…33.0, below the PCB bottom", sensor_zone, -0.7)):
        zone_box = zone.bounding_box()
        lowest = 0.0
        for solid, b in zip(solids, boxes):
            if b[2] >= -0.01 or b[3] <= zone_box.min.X or b[0] >= zone_box.max.X or b[4] <= zone_box.min.Y or b[1] >= zone_box.max.Y:
                continue
            common = solid & zone
            if common is not None and common.volume > 1e-6:
                lowest = min(lowest, common.bounding_box().min.Z)
        rows.append((label, f"≥ {limit:.2f}", f"{lowest:.2f}", lowest >= limit - 1e-6))
    # Status light shroud: annulus Ø3.6…6.4 around D1, from z 19.3 up; parts in it at most 3.5 above the PCB top.
    in_ring = [b for b in parts if b[5] > top + 0.01 and distances(b, 10.3, 18.0)[0] < 3.2 and distances(b, 10.3, 18.0)[1] > 1.8]
    tallest = max((b[5] - top for b in in_ring), default=0.0)
    rows.append(("tallest part in the D1 shroud annulus Ø3.6…6.4", "≤ 3.50", f"{tallest:.2f}", tallest <= 3.5 + 1e-6))
    # Wheel footprints R9.5 around the shafts: parts at most 2.5 high, the encoders excepted.
    encoders = [data["courtyards"][name] for name in ("E1", "E2")]
    for name, (wu, wv) in (("left", (82.3, 33.5)), ("right", (82.3, 2.5))):
        near = [b for b in parts if b[5] > top + 0.01 and not any(inside(b, court) for court in encoders)
                and distances(b, wu, wv)[0] < 9.5]
        tallest = max((b[5] - top for b in near), default=0.0)
        rows.append((f"tallest part under the {name} wheel, R9.5, encoders excepted", "≤ 2.50", f"{tallest:.2f}", tallest <= 2.5 + 1e-6))
    # Top side: parts at most 6.0 high, except the fixed parts SW1 and SW2 of section 6.
    fixed = [data["courtyards"][name] for name in ("SW1", "SW2")]
    general = [b for b in parts if b[5] > top + 0.01 and not any(inside(b, court) for court in fixed)]
    tallest = max((b[5] - top for b in general), default=0.0)
    rows.append(("tallest top-side part, SW1 and SW2 excepted", "≤ 6.00", f"{tallest:.2f}", tallest <= 6.0 + 1e-6))
    # Along x to the chestpiece axis and thumb dish at x 103.0 (u 101.3).
    microphone = data["holes"]["U10"]["u"]
    rows.append(("microphone port behind the chestpiece axis", "34.00", f"{101.3 - microphone:.2f}", abs(101.3 - microphone - 34.0) <= TOLERANCE))
    button = (data["courtyards"]["SW1"][0] + data["courtyards"]["SW1"][2]) / 2
    rows.append(("Start/Stop behind the thumb dish", "23.00", f"{101.3 - button:.2f}", abs(101.3 - button - 23.0) <= TOLERANCE))
    print("\n| Zone check | Limit | Board | Result |")
    print("|---|---|---|---|")
    failures = 0
    for label, limit, value, passed in rows:
        failures += not passed
        print(f"| {label} | {limit} | {value} | {'pass' if passed else 'FAIL'} |")
    return failures, len(rows)


def check(feature_file: str, step_file: str) -> int:
    data = json.loads(pathlib.Path(feature_file).read_text(encoding="utf-8"))
    solids = load_solids(step_file)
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
                    and ((b[2] < -0.01) if bottom else b[5] > BOARD_THICKNESS + 0.05)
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
                         "vmin": box[1], "vmax": box[4], "top": box[5] - BOARD_THICKNESS}[rest[1]]
        if value is None:
            print(f"| {label} | {expected:.2f} | missing | | FAIL |")
            failures += 1
            continue
        delta = value - expected
        passed = abs(delta) <= TOLERANCE + 1e-9
        failures += not passed
        print(f"| {label} | {expected:.2f} ({source}) | {value:.2f} | {delta:+.2f} | {'pass' if passed else 'FAIL'} |")
    print(f"\n{len(EXPECTED) - failures} of {len(EXPECTED)} position checks passed")
    zone_failures, zone_count = zone_checks(solids, boxes, data)
    print(f"\n{zone_count - zone_failures} of {zone_count} zone checks passed")
    return 1 if failures or zone_failures else 0


if __name__ == "__main__":
    if sys.argv[1] == "features":
        features(sys.argv[2])
    else:
        sys.exit(check(sys.argv[2], sys.argv[3]))
