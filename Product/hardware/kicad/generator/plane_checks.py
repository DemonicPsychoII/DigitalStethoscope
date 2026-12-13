"""Checks the ground planes, the power layer and the widths of the supply nets of the finished board.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" plane_checks.py [board.kicad_pcb]
board_checks.py runs the same checks.

- L2 (In1) and L4 (In3): one GND island each, covering at least 85 % of the board outside the insulation
  keep-outs around the screws (design.INSULATED_HOLES and the display screws), and no track.
- L5 (In4): one copper island per supply region (design.VSYS_PLANE and the 3V3 rest), and no track.
- The wide supply nets (net class Supply) have no track narrower than 0.5 mm, except neck-downs: pieces
  shorter than 1 mm that end on a pad.
- 3V3 reaches its loads through its region on L5: its tracks are stubs from pads to vias, none longer than
  STUB_LIMIT.
- Every piece of the outer GND pours holds a GND via or plated GND hole, and a piece with only one reaches no
  farther than ISLAND_REACH from it, except the pieces of ISLAND_EXCEPTIONS.
"""

from __future__ import annotations

import math
import pathlib
import sys
from collections import defaultdict

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

GROUND_FILL_MINIMUM = 0.85
WIDE_MINIMUM = 0.5
NECK_LIMIT = 1.0
STUB_LIMIT = 2.0
SUPPLY_REGIONS = 2  # VSYS and 3V3 on L5
OUTER_LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
# The farthest point of an outer GND piece from its only via, in mm; a longer piece takes a second via.
ISLAND_REACH = 5.0
# (layer, the pad or the via (u, v) that the piece holds, reason): pieces of the outer GND pours that keep fewer
# stitches than the rule asks.
ISLAND_EXCEPTIONS = [
    ("F.Cu", "R42.2", "TMP390 set resistor of channel B, microamperes; its 0.25 mm track joins the via at "
                      "(55.84, 11.13)"),
    ("F.Cu", "U16.25", "the copper inside U16's pad ring, between the pads; U16 pin 18 joins the via at "
                       "(59.76, 19.79) through 0.78 mm of track"),
    ("B.Cu", (24.30, 13.64), "a strip between the J4, SW2 and C25 pads and the tracks of every layer above it"),
    ("B.Cu", (93.01, 11.50), "a strip between the R19 pads, TP16, TP17 and the tracks of every layer above it"),
]


def millimetres(value):
    return pcbnew.ToMM(value)


def pad_points(board):
    points = defaultdict(list)
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            points[pad.GetNetname()].append(pad)
    return points


def ends_on_pad(track, pads):
    for pad in pads:
        for point in (track.GetStart(), track.GetEnd()):
            if pad.HitTest(point):
                return True
    return False


def uv(position):
    return millimetres(position.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - millimetres(position.y)


def ground_stitches(board, layer):
    """Positions of the GND vias and plated GND holes on an outer layer."""
    ground = board.FindNet("GND").GetNetCode()
    vias = [track.GetPosition() for track in board.GetTracks() if track.Type() == pcbnew.PCB_VIA_T and track.GetNetCode() == ground
            and track.IsOnLayer(layer)]
    holes = [pad.GetPosition() for footprint in board.GetFootprints() for pad in footprint.Pads()
             if pad.HasHole() and pad.GetNetCode() == ground and pad.IsOnLayer(layer)]
    return vias + holes


def ground_islands(board, layer):
    """The pieces of the outer GND pours on a layer: (piece, stitches inside it, outline points)."""
    stitches = ground_stitches(board, layer)
    pieces = []
    for zone in board.Zones():
        if zone.GetIsRuleArea() or zone.IsTeardropArea() or zone.GetNetname() != "GND" or not zone.IsOnLayer(layer):
            continue
        if not zone.HasFilledPolysForLayer(layer):
            continue
        fill = zone.GetFilledPolysList(layer)
        for index in range(fill.OutlineCount()):
            piece = pcbnew.SHAPE_POLY_SET()
            piece.AddOutline(fill.Outline(index))
            for hole in range(fill.HoleCount(index)):
                piece.AddHole(fill.Hole(index, hole))
            outline = fill.Outline(index)
            points = [uv(outline.CPoint(point)) for point in range(outline.PointCount())]
            pieces.append((piece, [stitch for stitch in stitches if piece.Contains(stitch)], points))
    return pieces


def island_exception(board, layer_name, piece):
    for exception_layer, key, _reason in ISLAND_EXCEPTIONS:
        if exception_layer != layer_name:
            continue
        if isinstance(key, str):
            reference, number = key.split(".")
            footprint = board.FindFootprintByReference(reference)
            pad = next((pad for pad in footprint.Pads() if pad.GetNumber() == number), None) if footprint else None
            if pad is not None and piece.Contains(pad.GetPosition()):
                return True
        elif piece.Contains(board_builder.point(*key)):
            return True
    return False


def island_violations(board, report=False):
    violations = []
    for layer in OUTER_LAYERS:
        name = board.GetLayerName(layer)
        pieces = ground_islands(board, layer)
        single = 0
        for piece, stitches, points in pieces:
            if island_exception(board, name, piece):
                continue
            box = piece.BBox()
            where = (f"u {millimetres(box.GetLeft()) - board_builder.ORIGIN_X:.1f} to {millimetres(box.GetRight()) - board_builder.ORIGIN_X:.1f}, "
                     f"v {board_builder.ORIGIN_Y - millimetres(box.GetBottom()):.1f} to {board_builder.ORIGIN_Y - millimetres(box.GetTop()):.1f}")
            if not stitches:
                violations.append(f"{name} GND piece at {where} holds no GND via")
                continue
            if len(stitches) == 1:
                single += 1
                reach = max(math.dist(point, uv(stitches[0])) for point in points)
                if reach > ISLAND_REACH:
                    violations.append(f"{name} GND piece at {where} reaches {reach:.2f} mm from its only via, "
                                      f"more than {ISLAND_REACH} mm")
        if report:
            print(f"{name} GND: {len(pieces)} pieces, {single} of them with one via")
    return violations


def plane_violations(board, report=False):
    violations = []
    design = board_builder.design
    board_area = design.BOARD_LENGTH * design.BOARD_WIDTH
    plane_layers = list(board_builder.GROUND_LAYERS) + [board_builder.POWER_LAYER]
    islands = defaultdict(int)
    filled = defaultdict(float)
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        for layer in plane_layers:
            if zone.IsOnLayer(layer) and zone.HasFilledPolysForLayer(layer):
                fill = zone.GetFilledPolysList(layer)
                islands[(layer, zone.GetNetname())] += fill.OutlineCount()
                filled[(layer, zone.GetNetname())] += fill.Area() / 1e12
    lengths = defaultdict(float)
    narrow = []
    three_volt_longest = 0.0
    three_volt_total = 0.0
    pads = pad_points(board)
    wide_nets = set(board_builder.NET_CLASS_PATTERNS["Supply"])
    for track in board.GetTracks():
        if track.Type() != pcbnew.PCB_TRACE_T:
            continue
        length = millimetres(track.GetLength())
        lengths[track.GetLayer()] += length
        net = track.GetNetname()
        width = millimetres(track.GetWidth())
        if net in wide_nets and width < WIDE_MINIMUM - 1e-6:
            if not (length < NECK_LIMIT and ends_on_pad(track, pads[net])):
                narrow.append((net, width, length))
        if net == "3V3":
            three_volt_total += length
            three_volt_longest = max(three_volt_longest, length)
    # The insulation keep-outs around the screws take copper off every layer; the fill target applies to
    # the board outside them.
    keepout_area = (len(design.INSULATED_HOLES) * math.pi * (design.INSULATION_KEEPOUT_DIAMETER / 2) ** 2
                    + len(design.DISPLAY_FOOT_PADS) * math.pi * (design.DISPLAY_SCREW_COPPER_KEEPOUT / 2) ** 2)
    names = {pcbnew.In1_Cu: "L2 (In1)", pcbnew.In3_Cu: "L4 (In3)", pcbnew.In4_Cu: "L5 (In4)"}
    for layer in board_builder.GROUND_LAYERS:
        count = islands[(layer, "GND")]
        fill_board = filled[(layer, "GND")] / board_area
        fill = filled[(layer, "GND")] / (board_area - keepout_area)
        if report:
            print(f"{names[layer]} GND: {count} island(s), {100 * fill_board:.1f} % of the board, {100 * fill:.1f} % "
                  f"outside the {keepout_area:.0f} mm2 screw keep-outs, {lengths[layer]:.1f} mm of track")
        if count != 1:
            violations.append(f"{names[layer]} GND has {count} islands")
        if fill < GROUND_FILL_MINIMUM:
            violations.append(f"{names[layer]} GND covers {100 * fill:.1f} % of the board outside the screw keep-outs, "
                              f"below {100 * GROUND_FILL_MINIMUM:.0f} %")
        if lengths[layer] > 0:
            violations.append(f"{names[layer]} carries {lengths[layer]:.1f} mm of track")
    power = board_builder.POWER_LAYER
    supply_islands = sum(count for (layer, _), count in islands.items() if layer == power)
    if report:
        print(f"{names[power]}: " + ", ".join(f"{net} {count} island(s) {filled[(power, net)]:.0f} mm2"
                                             for (layer, net), count in sorted(islands.items(), key=str) if layer == power)
              + f"; {lengths[power]:.1f} mm of track")
        print(f"supply nets: {len(narrow)} track piece(s) narrower than {WIDE_MINIMUM} mm outside neck-downs")
        print(f"3V3 tracks: {three_volt_total:.1f} mm in total, longest piece {three_volt_longest:.2f} mm")
    if supply_islands != SUPPLY_REGIONS:
        violations.append(f"{names[power]} has {supply_islands} copper islands for {SUPPLY_REGIONS} supply regions")
    if lengths[power] > 0:
        violations.append(f"{names[power]} carries {lengths[power]:.1f} mm of track")
    for net, width, length in narrow:
        violations.append(f"{net} has a {width:.2f} mm wide, {length:.2f} mm long track piece")
    violations += island_violations(board, report=report)
    if three_volt_longest > STUB_LIMIT:
        violations.append(f"a 3V3 track piece is {three_volt_longest:.2f} mm long; 3V3 runs in its L5 region")
    return violations


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else str(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(path)
    violations = plane_violations(board, report=True)
    for violation in violations:
        print(violation)
    print(f"plane checks: {len(violations)} violations")
    if violations:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
