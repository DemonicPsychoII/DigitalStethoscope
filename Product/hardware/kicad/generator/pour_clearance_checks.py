"""Checks the clearance of every filled copper pour to the copper of other nets; exits with 1 on a violation.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" pour_clearance_checks.py [board.kicad_pcb] [--report]

The fill of each copper zone, the pours and the teardrops, is measured on each of its copper layers against the
pads, tracks, vias and fills of other nets on that layer. The intended clearance of a zone is its own clearance
setting: 0.25 mm for the pours of board.copper_zone, 0.2 mm for the converter copper, 0.15 mm for the teardrops.
Copper of another net inside that distance from the fill is a violation unless the pair is in EXCEPTIONS. A
copper zone without a clearance of its own or without fill on one of its layers is a violation too, since
nothing of it could be measured, and so is a missing pour of EXPECTED_POURS. KiCad's DRC checks a fill
against the resolved rules only, so a custom rule that lowers the clearance of a pour passes DRC; this check
does not depend on the rules. With --report it prints per pour and item kind the smallest distance and how
many items lie in each band of distance.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

# (zone net, footprint reference or net of the item, reason): pairs that may come closer than the zone's clearance.
EXCEPTIONS: list[tuple[str, str, str]] = []
# (net, layer) of every pour the generator lays: board.py the planes, finish.py the outer GND pours,
# converter_copper.py the converter copper. A board without one of them has nothing of it to measure.
EXPECTED_POURS = {("GND", "F.Cu"), ("GND", "In1.Cu"), ("GND", "In3.Cu"), ("GND", "B.Cu"), ("3V3", "In4.Cu"),
                  ("VSYS", "In4.Cu"), ("VSYS", "F.Cu"), ("3V3_CONVERTER", "F.Cu"), ("BUCK_SWITCH_INPUT", "F.Cu"),
                  ("BUCK_SWITCH_OUTPUT", "F.Cu")}
TOLERANCE = board_builder.millimetres(0.0015)  # the fill's arc approximation lies within this of the clearance
MARGIN = board_builder.millimetres(0.05)  # the report also counts items up to this much beyond the clearance
ERROR = board_builder.millimetres(0.001)
TILE = board_builder.millimetres(4.0)
BANDS = (0.09, 0.11, 0.15, 0.2, 0.245)


def item_label(item):
    if item.Type() == pcbnew.PCB_PAD_T:
        return "pad", f"{item.GetParentFootprint().GetReference()}.{item.GetNumber()}"
    if item.Type() == pcbnew.PCB_VIA_T:
        return "via", item.GetNetname()
    if item.Type() == pcbnew.PCB_ZONE_T:
        return "teardrop" if item.IsTeardropArea() else "pour", item.GetNetname()
    return "track", item.GetNetname()


def rectangle(left, top, right, bottom):
    outline = pcbnew.SHAPE_POLY_SET()
    chain = pcbnew.SHAPE_LINE_CHAIN()
    for x, y in ((left, top), (right, top), (right, bottom), (left, bottom)):
        chain.Append(pcbnew.VECTOR2I(int(x), int(y)))
    chain.SetClosed(True)
    outline.AddOutline(chain)
    return outline


def distance(fill, shape, limit):
    """The distance between a fill and a shape in nm if it is below limit, else None; by bisection."""
    if not fill.Collide(shape, limit):
        return None
    if fill.Collide(shape, 0):
        return 0
    low, high = 0, limit
    while high - low > ERROR:
        middle = (low + high) // 2
        if fill.Collide(shape, middle):
            high = middle
        else:
            low = middle
    return high


class Tiles:
    """A fill cut into overlapping square tiles, so that each item is measured against the small piece around it."""

    def __init__(self, fill, overlap):
        box = fill.BBox()
        self.left, self.top = box.GetLeft(), box.GetTop()
        self.pieces = {}
        for column in range((box.GetRight() - self.left) // TILE + 1):
            for row in range((box.GetBottom() - self.top) // TILE + 1):
                x, y = self.left + column * TILE, self.top + row * TILE
                piece = pcbnew.SHAPE_POLY_SET(fill)
                piece.BooleanIntersection(rectangle(x - overlap, y - overlap, x + TILE + overlap, y + TILE + overlap))
                if piece.OutlineCount():
                    self.pieces[column, row] = piece

    def around(self, box):
        """The tiles that a box touches."""
        columns = range((box.GetLeft() - self.left) // TILE, (box.GetRight() - self.left) // TILE + 1)
        rows = range((box.GetTop() - self.top) // TILE, (box.GetBottom() - self.top) // TILE + 1)
        return [self.pieces[key] for key in ((column, row) for column in columns for row in rows) if key in self.pieces]


def other_copper(board, zone, layer, reach):
    """(item, shape, box) of the other-net copper on the layer within reach of the zone's bounding box."""
    area = zone.GetBoundingBox()
    area.Inflate(reach)
    found = []
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNetCode() != zone.GetNetCode() and pad.IsOnLayer(layer) and pad.FlashLayer(layer) \
                    and area.Intersects(pad.GetBoundingBox()):
                found.append((pad, pad.GetEffectiveShape(layer), pad.GetBoundingBox()))
    for track in board.GetTracks():
        if track.GetNetCode() != zone.GetNetCode() and track.IsOnLayer(layer) and area.Intersects(track.GetBoundingBox()):
            found.append((track, track.GetEffectiveShape(layer), track.GetBoundingBox()))
    for other in board.Zones():
        if other is zone or other.GetIsRuleArea() or other.GetNetCode() == zone.GetNetCode():
            continue
        if other.IsOnLayer(layer) and other.HasFilledPolysForLayer(layer) and area.Intersects(other.GetBoundingBox()):
            other_fill = other.GetFilledPolysList(layer)
            for index in range(other_fill.OutlineCount()):
                piece = pcbnew.SHAPE_POLY_SET()
                piece.AddOutline(other_fill.Outline(index))
                found.append((other, piece, piece.BBox()))
    return found


def copper_layers(zone):
    return [layer for layer in zone.GetLayerSet().Seq() if pcbnew.IsCopperLayer(layer)]


def filled(zone, layer):
    return zone.IsFilled() and zone.HasFilledPolysForLayer(layer) and zone.GetFilledPolysList(layer).OutlineCount() > 0


def measure(board, zone, layer, margin=0):
    """(kind, label, net, distance in mm) of each other-net item within the zone's clearance (plus margin) on layer."""
    limit = zone.GetLocalClearance() - TOLERANCE + margin
    reach = limit + TOLERANCE
    tiles = Tiles(zone.GetFilledPolysList(layer), reach + ERROR)
    found = []
    for item, shape, box in other_copper(board, zone, layer, reach):
        box.Inflate(reach)
        gaps = [gap for gap in (distance(piece, shape, limit) for piece in tiles.around(box)) if gap is not None]
        if gaps:
            kind, label = item_label(item)
            found.append((kind, label, item.GetNetname(), pcbnew.ToMM(min(gaps))))
    return found


def excepted(zone, label, net):
    return any(zone.GetNetname() == zone_net and target in (label.split(".")[0], net) for zone_net, target, _ in EXCEPTIONS)


def zone_name(board, zone, layer):
    return f"{'teardrop' if zone.IsTeardropArea() else 'pour'} {zone.GetNetname()} on {board.GetLayerName(layer)}"


def violations(board, report=False):
    poured = {(zone.GetNetname(), board.GetLayerName(layer)) for zone in board.Zones()
              if not zone.GetIsRuleArea() and not zone.IsTeardropArea() for layer in copper_layers(zone)}
    found = [f"pour {net} on {layer} is missing" for net, layer in sorted(EXPECTED_POURS - poured)]
    summary = {}
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        intended = pcbnew.ToMM(zone.GetLocalClearance() or 0)
        for layer in copper_layers(zone):
            if not intended:
                found.append(f"{zone_name(board, zone, layer)}: no clearance of its own")
                continue
            if not filled(zone, layer):
                found.append(f"{zone_name(board, zone, layer)}: not filled")
                continue
            key = ("teardrops" if zone.IsTeardropArea() else zone.GetNetname(), board.GetLayerName(layer), intended)
            for kind, label, net, gap in measure(board, zone, layer, MARGIN if report else 0):
                summary.setdefault(key, {}).setdefault(kind, []).append(gap)
                if gap < intended - pcbnew.ToMM(TOLERANCE) and not excepted(zone, label, net):
                    found.append(f"{zone_name(board, zone, layer)}: {gap:.4f} mm to {kind} {label} ({net}), below its {intended:.2f} mm")
    if report:
        for (name, layer, intended), kinds in sorted(summary.items()):
            for kind, gaps in sorted(kinds.items()):
                counts = [sum(1 for gap in gaps if low <= gap < high) for low, high in zip((0.0,) + BANDS, BANDS + (9.0,))]
                print(f"{name} on {layer} (clearance {intended:.2f} mm), {kind}: smallest {min(gaps):.4f} mm; "
                      f"items <0.09 / 0.09-0.11 / 0.11-0.15 / 0.15-0.2 / 0.2-0.245 / >=0.245 mm: {counts}")
    return found


def main():
    path = next((argument for argument in sys.argv[1:] if not argument.startswith("--")), str(board_builder.BOARD_FILE))
    board = pcbnew.LoadBoard(path)
    found = violations(board, report="--report" in sys.argv)
    for violation in found[:30]:
        print(violation)
    if len(found) > 30:
        print(f"... and {len(found) - 30} more")
    print(f"pour clearance checks: {len(found)} violations")
    if found:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
