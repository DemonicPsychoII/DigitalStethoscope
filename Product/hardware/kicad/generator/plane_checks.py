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
- Both outer layers carry a filled GND pour. Every piece of it holds a GND via or plated GND hole, and no point of
  a piece with a single one lies farther than ISLAND_REACH from it, except the pieces of ISLAND_EXCEPTIONS, which
  keep their own stitch and reach.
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
# The farthest a point of an outer GND piece with a single GND via may lie from it, in mm.
ISLAND_REACH = 5.0
CIRCLE_POINTS = 360
REACH_ERROR = 0.005
REACH_SEARCH = 40.0
SLIVER_AREA = 1e8  # nm², 100 µm²: what the polygon arithmetic leaves of a piece that the discs cover
# (layer, the pad or the via (u, v) that the piece holds, the farthest reach in mm, reason): pieces of the outer GND
# pours that a via cannot stitch as the rule asks. Such a piece still needs its stitch: a via in it, or for a piece
# whose pad joins a via through a track, that via; and no point of it farther from that stitch than its reach.
ISLAND_EXCEPTIONS = [
    ("F.Cu", "R42.2", 2.8, "TMP390 set resistor of channel B, microamperes; its 0.25 mm track joins the via at "
                           "(55.84, 11.13)"),
    ("F.Cu", "U16.25", 4.9, "the copper inside U16's pad ring, between the pads; U16 pin 18 joins it to the via at "
                            "(59.76, 19.79), through the neighbouring piece and through 0.78 mm of track"),
    ("B.Cu", (24.30, 13.64), 8.5, "a strip between the J4, SW2 and C25 pads and the tracks of every layer above it"),
    ("B.Cu", (93.01, 11.50), 10.6, "a strip between the R19 pads, TP16, TP17 and the tracks of every layer above it"),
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


def ground_pours(board, layer):
    """The filled GND pours of an outer layer."""
    return [zone for zone in board.Zones()
            if not zone.GetIsRuleArea() and not zone.IsTeardropArea() and zone.GetNetname() == "GND" and zone.IsOnLayer(layer)
            and zone.IsFilled() and zone.HasFilledPolysForLayer(layer) and zone.GetFilledPolysList(layer).OutlineCount() > 0]


def missing_ground_pours(board):
    """A violation for each outer layer without a filled GND pour, whose pieces the checks would otherwise not see."""
    return [f"{board.GetLayerName(layer)} has no filled GND pour" for layer in OUTER_LAYERS if not ground_pours(board, layer)]


def ground_islands(board, layer):
    """The pieces of the outer GND pours on a layer: (piece, stitches inside it)."""
    stitches = ground_stitches(board, layer)
    pieces = []
    for zone in ground_pours(board, layer):
        fill = zone.GetFilledPolysList(layer)
        for index in range(fill.OutlineCount()):
            piece = pcbnew.SHAPE_POLY_SET()
            piece.AddOutline(fill.Outline(index))
            for hole in range(fill.HoleCount(index)):
                piece.AddHole(fill.Hole(index, hole))
            pieces.append((piece, [stitch for stitch in stitches if piece.Contains(stitch)]))
    return pieces


def ground_items(board, layer, pieces):
    """The GND copper of an outer layer as (shape, box, stitch position or None, pad name or None, piece index or None)."""
    ground = board.FindNet("GND").GetNetCode()
    items = []
    for track in board.GetTracks():
        if track.GetNetCode() != ground or not track.IsOnLayer(layer):
            continue
        via = track.Type() == pcbnew.PCB_VIA_T
        shape = track.GetEffectiveShape(layer) if via else track.GetEffectiveShape()
        items.append((shape, track.GetBoundingBox(), track.GetPosition() if via else None, None, None))
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNetCode() == ground and pad.IsOnLayer(layer) and pad.FlashLayer(layer):
                items.append((pad.GetEffectiveShape(layer), pad.GetBoundingBox(), pad.GetPosition() if pad.HasHole() else None,
                              f"{footprint.GetReference()}.{pad.GetNumber()}", None))
    for index, (piece, _stitches) in enumerate(pieces):
        items.append((piece, piece.BBox(), None, None, index))
    return items


def joined(first, second):
    shape, box = first[:2]
    other_shape, other_box = second[:2]
    if not box.Intersects(other_box):
        return False
    if isinstance(shape, pcbnew.SHAPE_POLY_SET):
        return shape.Collide(other_shape, 0) if not isinstance(other_shape, pcbnew.SHAPE_POLY_SET) else False
    if isinstance(other_shape, pcbnew.SHAPE_POLY_SET):
        return other_shape.Collide(shape, 0)
    return shape.Collide(other_shape, 0)


def ground_components(board, layer, pieces):
    """The GND copper of an outer layer joined into connected groups: (items, root of each item index)."""
    items = ground_items(board, layer, pieces)
    parent = list(range(len(items)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for first in range(len(items)):
        for second in range(first + 1, len(items)):
            if root(first) != root(second) and joined(items[first], items[second]):
                parent[root(first)] = root(second)
    return items, [root(index) for index in range(len(items))]


def disc(centre, radius):
    """A polygon inside the circle of radius around centre, within REACH_ERROR of it."""
    chain = pcbnew.SHAPE_LINE_CHAIN()
    for step in range(CIRCLE_POINTS):
        angle = 2 * math.pi * step / CIRCLE_POINTS
        chain.Append(pcbnew.VECTOR2I(int(centre.x + radius * math.cos(angle)), int(centre.y + radius * math.sin(angle))))
    chain.SetClosed(True)
    return chain


def uncovered(piece, stitches, radius):
    """The part of a piece farther than radius from every stitch."""
    discs = pcbnew.SHAPE_POLY_SET()
    for stitch in stitches:
        discs.AddOutline(disc(stitch, radius))
    discs.Simplify()
    rest = pcbnew.SHAPE_POLY_SET(piece)
    rest.BooleanSubtract(discs)
    return rest.Area() > SLIVER_AREA


def reach(piece, stitches):
    """The largest distance in mm from a point of the piece to its nearest stitch."""
    low, high = 0, board_builder.millimetres(REACH_SEARCH)
    while high - low > board_builder.millimetres(REACH_ERROR):
        middle = (low + high) // 2
        if uncovered(piece, stitches, middle):
            low = middle
        else:
            high = middle
    return millimetres(high)


def island_exception(board, layer_name, piece):
    """The entry of ISLAND_EXCEPTIONS whose pad or via lies in the piece, or None."""
    for entry in ISLAND_EXCEPTIONS:
        exception_layer, key = entry[:2]
        if exception_layer != layer_name:
            continue
        if isinstance(key, str):
            reference, number = key.split(".")
            footprint = board.FindFootprintByReference(reference)
            pad = next((pad for pad in footprint.Pads() if pad.GetNumber() == number), None) if footprint else None
            if pad is not None and piece.Contains(pad.GetPosition()):
                return entry
        elif piece.Contains(board_builder.point(*key)):
            return entry
    return None


def island_violations(board, report=False):
    violations = missing_ground_pours(board)
    for layer in OUTER_LAYERS:
        name = board.GetLayerName(layer)
        pieces = ground_islands(board, layer)
        excepted = {index: island_exception(board, name, piece) for index, (piece, _stitches) in enumerate(pieces)}
        joined_stitches = {}
        if any(excepted.values()):
            items, roots = ground_components(board, layer, pieces)
            for index, item in enumerate(items):
                if item[4] is not None and excepted.get(item[4]):
                    joined_stitches[item[4]] = [other[2] for other, other_root in zip(items, roots)
                                                if other_root == roots[index] and other[2] is not None]
        for index, (piece, stitches) in enumerate(pieces):
            box = piece.BBox()
            where = (f"u {millimetres(box.GetLeft()) - board_builder.ORIGIN_X:.1f} to {millimetres(box.GetRight()) - board_builder.ORIGIN_X:.1f}, "
                     f"v {board_builder.ORIGIN_Y - millimetres(box.GetBottom()):.1f} to {board_builder.ORIGIN_Y - millimetres(box.GetTop()):.1f}")
            entry = excepted[index]
            if entry:
                limit, stitches = entry[2], joined_stitches.get(index, [])
                if not stitches:
                    violations.append(f"{name} GND piece at {where} ({entry[1]}) reaches no GND via through its copper")
                    continue
            else:
                limit = ISLAND_REACH
                if not stitches:
                    violations.append(f"{name} GND piece at {where} holds no GND via")
                    continue
                if len(stitches) > 1:
                    continue
            if uncovered(piece, stitches, board_builder.millimetres(limit)):
                violations.append(f"{name} GND piece at {where} reaches {reach(piece, stitches):.2f} mm from its nearest "
                                  f"GND via, more than {limit} mm")
            elif report and entry:
                print(f"{name} GND piece at {where} ({entry[1]}): {reach(piece, stitches):.2f} mm to its nearest GND via, "
                      f"at most {limit} mm")
        if report:
            single = sum(1 for _piece, stitches in pieces if len(stitches) == 1)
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
