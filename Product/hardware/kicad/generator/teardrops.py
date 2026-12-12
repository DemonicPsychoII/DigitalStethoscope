"""Adds teardrops where a track enters a pad that a wire, a probe or a hand-soldered part loads.

Run with KiCad's Python after straight_pad_entries.py:  "<KiCad 9>/bin/python.exe" teardrops.py

Pads: the display wire pads J4, RT2's wire pads, the cell header J3, Start/Stop SW1 and every test point.
None on the 0.4 mm pitch parts, the USB pair, J2's signal pads or vias. A teardrop widens the track
where it leaves the pad, so that a pulled wire or a probe does not lift the pad off its track.

Each teardrop is a copper zone on the pad's net and layer, as KiCad stores teardrops: from the pad's
inside, TEARDROP_BASE behind its edge, as wide as TEARDROP_WIDTH of the pad across the track, narrowing
along the track to the track's width over the pad's half size, at most TEARDROP_LENGTH and never past
the track's straight piece. The outline keeps CLEARANCE from the copper of other nets, so the zone's
outline is its copper, as Altium draws it from a region. KiCad 9's Python sets no teardrop type, so the
zones are marked as teardrops in the file text. The script replaces the teardrops it made before and
refills the zones.
"""

from __future__ import annotations

import math
import pathlib
import re
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import sexp  # noqa: E402
import silkscreen  # noqa: E402

NAME = "$teardrop_padvia$"
PRIORITY = 30000
TEARDROP_LENGTH = 1.0
TEARDROP_BASE = 0.2
TEARDROP_WIDTH = 0.8
MIN_THICKNESS = 0.0254
CLEARANCE = 0.15
CLEARANCE_MARGIN = 0.005  # keeps the outline off the clearance limit after rounding to whole nanometres
CURVE_POINTS = 6


def target_pads(board):
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if reference in ("J3", "J4", "RT2", "SW1") or reference.startswith("TP"):
            for pad in footprint.Pads():
                if pad.GetNetname() and not pad.GetNetname().startswith("unconnected"):
                    yield footprint, pad


def pad_layers(pad):
    return [layer for layer in board_builder.ALL_COPPER if pad.IsOnLayer(layer) and pad.FlashLayer(layer)]


def boundary(pad, layer, inside, direction, limit):
    """Distance from inside along direction to the pad's edge, by bisection, at most limit."""
    def hit(distance):
        point = pcbnew.VECTOR2I(int(inside[0] + direction[0] * distance), int(inside[1] + direction[1] * distance))
        return pad.HitTest(point, 0, layer) if hasattr(pad, "HitTest") else False

    low, high = 0.0, limit
    if hit(high):
        return high
    for _ in range(40):
        middle = (low + high) / 2
        if hit(middle):
            low = middle
        else:
            high = middle
    return low


def teardrop_outline(pad, layer, track):
    start, end = track.GetStart(), track.GetEnd()
    if pad.HitTest(start, 0, layer) and not pad.HitTest(end, 0, layer):
        inner, outer = start, end
    elif pad.HitTest(end, 0, layer) and not pad.HitTest(start, 0, layer):
        inner, outer = end, start
    else:
        return None
    length = math.hypot(outer.x - inner.x, outer.y - inner.y)
    direction = ((outer.x - inner.x) / length, (outer.y - inner.y) / length)
    normal = (-direction[1], direction[0])
    exit_distance = boundary(pad, layer, (inner.x, inner.y), direction, length)
    exit_point = (inner.x + direction[0] * exit_distance, inner.y + direction[1] * exit_distance)
    centre = pad.GetPosition()
    half_size = math.hypot(exit_point[0] - centre.x, exit_point[1] - centre.y)
    remaining = length - exit_distance - pcbnew.FromMM(0.02)
    teardrop_length = min(pcbnew.FromMM(TEARDROP_LENGTH), half_size, remaining)
    if teardrop_length < pcbnew.FromMM(0.1):
        return None
    base_offset = min(pcbnew.FromMM(TEARDROP_BASE), exit_distance * 0.9)
    base = (exit_point[0] - direction[0] * base_offset, exit_point[1] - direction[1] * base_offset)
    # Each side reaches TEARDROP_WIDTH of the pad's extent on that side, so an entry off the pad's axis
    # (an oval pad entered at 45 degrees) still gets a teardrop on its wider side.
    half_track = track.GetWidth() / 2
    half_left = max(half_track, TEARDROP_WIDTH * boundary(pad, layer, base, normal, pcbnew.FromMM(3)))
    half_right = max(half_track, TEARDROP_WIDTH * boundary(pad, layer, base, (-normal[0], -normal[1]), pcbnew.FromMM(3)))
    if max(half_left, half_right) <= half_track * 1.05:
        return None
    # The sides follow a concave curve from the base to the track: width falls as (1 - t)^2.
    left, right = [], []
    span = base_offset + teardrop_length
    for index in range(CURVE_POINTS + 1):
        t = index / CURVE_POINTS
        along = -base_offset + span * t
        x = exit_point[0] + direction[0] * along
        y = exit_point[1] + direction[1] * along
        left_half = half_track + (half_left - half_track) * (1 - t) ** 2
        right_half = half_track + (half_right - half_track) * (1 - t) ** 2
        left.append((x + normal[0] * left_half, y + normal[1] * left_half))
        right.append((x - normal[0] * right_half, y - normal[1] * right_half))
    return left + right[::-1], exit_point


def other_net_copper(board, layer, net_code, near):
    """The copper of other nets on a layer within the box near, grown by the clearance."""
    copper = pcbnew.SHAPE_POLY_SET()
    grown = board_builder.millimetres(CLEARANCE + CLEARANCE_MARGIN)
    items = [pad for footprint in board.GetFootprints() for pad in footprint.Pads() if pad.FlashLayer(layer)]
    items += list(board.GetTracks())
    for item in items:
        if item.GetNetCode() != net_code and item.IsOnLayer(layer) and near.Intersects(item.GetBoundingBox()):
            item.TransformShapeToPolygon(copper, layer, grown, board_builder.millimetres(0.002), pcbnew.ERROR_OUTSIDE)
    return copper


def clipped_outline(board, layer, net_code, outline, inside):
    """The piece of the outline that holds the point inside, after the copper of other nets has been cut out."""
    chain = pcbnew.SHAPE_LINE_CHAIN()
    for x, y in outline:
        chain.Append(pcbnew.VECTOR2I(int(round(x)), int(round(y))))
    chain.SetClosed(True)
    shape = pcbnew.SHAPE_POLY_SET()
    shape.AddOutline(chain)
    near = shape.BBox()
    near.Inflate(board_builder.millimetres(1.0))
    shape.BooleanSubtract(other_net_copper(board, layer, net_code, near))
    point = pcbnew.VECTOR2I(int(round(inside[0])), int(round(inside[1])))
    for index in range(shape.OutlineCount()):
        if shape.Outline(index).PointInside(point):
            # A copy, because the outline belongs to the set, which ends with this function.
            return pcbnew.SHAPE_LINE_CHAIN(shape.Outline(index))
    return None


def remove_previous(board_file):
    return silkscreen.delete_blocks(board_file, "zone", lambda block: (sexp.find(block, "name") or [None, ""])[1] == NAME)


def mark_teardrops(board_file):
    """Adds KiCad's teardrop attribute to the zones named NAME that lack it."""
    text = board_file.read_text(encoding="utf-8")
    pattern = re.compile(r'(\(name "' + re.escape(NAME) + r'"\)\n)(?!\s*\(attr)')
    text, count = pattern.subn(lambda match: match.group(1) + "\t\t(attr\n\t\t\t(teardrop\n\t\t\t\t(type padvia)\n\t\t\t)\n\t\t)\n", text)
    board_file.write_text(text, encoding="utf-8")
    return count


def main():
    removed = remove_previous(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    tracks = [track for track in board.GetTracks() if track.Type() == pcbnew.PCB_TRACE_T]
    made = []
    for footprint, pad in target_pads(board):
        for layer in pad_layers(pad):
            for track in tracks:
                if track.GetLayer() != layer or track.GetNetCode() != pad.GetNetCode():
                    continue
                outline = teardrop_outline(pad, layer, track)
                if outline is None:
                    continue
                chain = clipped_outline(board, layer, pad.GetNetCode(), *outline)
                if chain is None:
                    continue
                zone = pcbnew.ZONE(board)
                zone.SetLayer(layer)
                zone.SetNetCode(pad.GetNetCode())
                zone.SetZoneName(NAME)
                zone.Outline().AddOutline(chain)
                # Intersecting zones need distinct priorities, also two teardrops of one pad.
                zone.SetAssignedPriority(PRIORITY + len(made))
                zone.SetLocalClearance(board_builder.millimetres(CLEARANCE))
                zone.SetMinThickness(board_builder.millimetres(MIN_THICKNESS))
                zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
                zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
                board.Add(zone)
                made.append(f"{footprint.GetReference()}.{pad.GetNumber()}@{board.GetLayerName(layer)}")
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    del board
    marked = mark_teardrops(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{removed} earlier teardrops removed; {len(made)} teardrops ({marked} marked): {' '.join(made)}")


if __name__ == "__main__":
    main()
