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
