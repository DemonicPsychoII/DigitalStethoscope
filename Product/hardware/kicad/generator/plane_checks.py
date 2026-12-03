"""Checks the ground plane, the supply regions and the widths of the supply nets of the finished board.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" plane_checks.py [board.kicad_pcb]
board_checks.py runs the same checks.

- In1: one GND island covering at least 85 % of the board, and no track.
- In2: one copper island per supply region (design.VSYS_PLANE and the 3V3 rest). Tracks on In2 belong
  only to the nets of design.IN2_CORRIDORS and lie inside their corridor rectangles.
- The wide supply nets (net class Supply) have no track narrower than 0.5 mm, except neck-downs: pieces
  shorter than 1 mm that end on a pad.
- 3V3 reaches its loads through the In2 region: its tracks are stubs from pads to vias, none longer than
  STUB_LIMIT.
"""

from __future__ import annotations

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
SUPPLY_REGIONS = 2  # VSYS and 3V3 on In2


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
    board_area = board_builder.design.BOARD_LENGTH * board_builder.design.BOARD_WIDTH
    islands = defaultdict(int)
    filled = defaultdict(float)
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):
            if zone.IsOnLayer(layer) and zone.HasFilledPolysForLayer(layer):
                fill = zone.GetFilledPolysList(layer)
                islands[(layer, zone.GetNetname())] += fill.OutlineCount()
                filled[(layer, zone.GetNetname())] += fill.Area() / 1e12
    lengths = defaultdict(float)
    corridor_lengths = defaultdict(float)
    stray = []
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
        if track.GetLayer() == pcbnew.In2_Cu:
            inside = False
            for (u0, v0, u1, v1), nets in board_builder.design.IN2_CORRIDORS:
                ends = [(millimetres(point.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - millimetres(point.y))
                        for point in (track.GetStart(), track.GetEnd())]
                if net in nets and all(u0 - 1e-3 <= u <= u1 + 1e-3 and v0 - 1e-3 <= v <= v1 + 1e-3 for u, v in ends):
                    inside = True
                    corridor_lengths[net] += length
            if not inside:
                stray.append((net, length))
        width = millimetres(track.GetWidth())
        if net in wide_nets and width < WIDE_MINIMUM - 1e-6:
            if not (length < NECK_LIMIT and ends_on_pad(track, pads[net])):
                narrow.append((net, width, length))
        if net == "3V3":
            three_volt_total += length
            three_volt_longest = max(three_volt_longest, length)
    ground_islands = islands[(pcbnew.In1_Cu, "GND")]
    ground_fill = filled[(pcbnew.In1_Cu, "GND")] / board_area
    supply_islands = sum(count for (layer, _), count in islands.items() if layer == pcbnew.In2_Cu)
    if report:
        print(f"In1 GND: {ground_islands} island(s), {100 * ground_fill:.1f} % of the board, "
              f"{lengths[pcbnew.In1_Cu]:.1f} mm of track")
        print("In2: " + ", ".join(f"{net} {count} island(s) {filled[(pcbnew.In2_Cu, net)]:.0f} mm2"
                                  for (layer, net), count in sorted(islands.items(), key=str) if layer == pcbnew.In2_Cu)
              + f"; {lengths[pcbnew.In2_Cu]:.1f} mm of track, all in corridors: "
              + ", ".join(f"{net} {length:.1f} mm" for net, length in sorted(corridor_lengths.items())))
        print(f"supply nets: {len(narrow)} track piece(s) narrower than {WIDE_MINIMUM} mm outside neck-downs")
        print(f"3V3 tracks: {three_volt_total:.1f} mm in total, longest piece {three_volt_longest:.2f} mm")
    if ground_islands != 1:
        violations.append(f"In1 GND has {ground_islands} islands")
    if ground_fill < GROUND_FILL_MINIMUM:
        violations.append(f"In1 GND covers {100 * ground_fill:.1f} % of the board, below {100 * GROUND_FILL_MINIMUM:.0f} %")
    if lengths[pcbnew.In1_Cu] > 0:
        violations.append(f"In1 carries {lengths[pcbnew.In1_Cu]:.1f} mm of track")
    if supply_islands != SUPPLY_REGIONS:
        violations.append(f"In2 has {supply_islands} copper islands for {SUPPLY_REGIONS} supply regions")
    for net, length in stray:
        violations.append(f"In2 carries a {length:.2f} mm track of {net} outside the corridors of its net")
    for net, width, length in narrow:
        violations.append(f"{net} has a {width:.2f} mm wide, {length:.2f} mm long track piece")
    if three_volt_longest > STUB_LIMIT:
        violations.append(f"a 3V3 track piece is {three_volt_longest:.2f} mm long; 3V3 runs in its In2 region")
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
