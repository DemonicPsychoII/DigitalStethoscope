"""Replaces every track piece that is not at 0, 45 or 90 degrees by two pieces that are.

Run with KiCad's Python after the routing and before finish.py:
    "<KiCad 9>/bin/python.exe" octilinear.py

Freerouting and the grid router end their paths on pad centres, via centres and track centre lines that
lie off their grid, which leaves short pieces at other angles. Each such piece from A to B becomes a bend
A -> corner -> B with one diagonal and one straight piece. Of the two possible corners the script takes
the first whose pieces keep the clearance to the copper of every other net, the board edge and the
keep-out areas. A piece too short for a bend that ends inside a pad of its own net has that end moved
within the pad onto the nearest 0, 45 or 90 degree direction instead. Zone fills do not count as
obstacles, because finish.py fills the zones again.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
from board_checks import is_octilinear  # noqa: E402

BOARD_FILE = board_builder.BOARD_FILE
CLEARANCE = pcbnew.FromMM(0.15)
EDGE_CLEARANCE = pcbnew.FromMM(0.3)
HOLE_CLEARANCE = pcbnew.FromMM(0.2)


def off_angle_tracks(board):
    """Straight track pieces whose direction is not a multiple of 45 degrees."""
    return [track for track in board.GetTracks()
            if track.Type() == pcbnew.PCB_TRACE_T and not is_octilinear(track.GetStart(), track.GetEnd())]


def corners(start, end):
    """The two corners of a bend from start to end with one diagonal and one straight piece."""
    dx, dy = end.x - start.x, end.y - start.y
    diagonal = min(abs(dx), abs(dy))
    step_x, step_y = diagonal * (1 if dx > 0 else -1), diagonal * (1 if dy > 0 else -1)
    return [pcbnew.VECTOR2I(start.x + step_x, start.y + step_y), pcbnew.VECTOR2I(end.x - step_x, end.y - step_y)]


def end_in_pad_alternatives(board, track):
    """Same piece with one end moved, inside the pad of its own net that holds it, onto a 0/45/90
    degree direction from the other end; nearest first."""
    import math
    start, end = track.GetStart(), track.GetEnd()
    candidates = []
    for fixed, loose, loose_is_end in ((start, end, True), (end, start, False)):
        pads = [pad for footprint in board.GetFootprints() for pad in footprint.Pads()
                if pad.GetNetCode() == track.GetNetCode() and pad.IsOnLayer(track.GetLayer()) and pad.HitTest(loose)]
        if not pads:
            continue
        dx, dy = loose.x - fixed.x, loose.y - fixed.y
        for angle in range(0, 360, 45):
            ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            along = dx * ux + dy * uy
            if along <= 0:
                continue
            if angle % 90:
                step = round(along / math.sqrt(2))
                moved = pcbnew.VECTOR2I(fixed.x + step * round(ux * math.sqrt(2)), fixed.y + step * round(uy * math.sqrt(2)))
            else:
                moved = pcbnew.VECTOR2I(fixed.x + round(along * ux), fixed.y + round(along * uy))
            if any(pad.HitTest(moved) for pad in pads):
                distance = math.hypot(moved.x - loose.x, moved.y - loose.y)
                candidates.append((distance, (fixed, moved) if loose_is_end else (moved, fixed)))
    return [pair for _distance, pair in sorted(candidates, key=lambda item: item[0])]


class Obstacles:
    """Copper of the other nets, holes, keep-out areas and the board edge, per copper layer."""

    def __init__(self, board):
        self.board = board
        self.edge = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(self.edge)
        self.keep_outs = [zone for zone in board.Zones() if zone.GetIsRuleArea() and zone.GetDoNotAllowTracks()]

    def blocks(self, track):
        layer, net_code = track.GetLayer(), track.GetNetCode()
        shape = track.GetEffectiveShape(layer)
        outline = self.edge.Outline(0)
        if not all(self.edge.Contains(point) for point in (track.GetStart(), track.GetEnd())):
            return True
        half_width = track.GetWidth() // 2
        segment = pcbnew.SEG(track.GetStart(), track.GetEnd())
        for index in range(outline.SegmentCount()):
            if outline.CSegment(index).Distance(segment) < half_width + EDGE_CLEARANCE:
                return True
        for zone in self.keep_outs:
            if zone.GetLayerSet().Contains(layer) and zone.Outline().Collide(shape, 0):
                return True
        for footprint in self.board.GetFootprints():
            for pad in footprint.Pads():
                if pad.HasHole() and pad.GetEffectiveHoleShape().Collide(shape, HOLE_CLEARANCE):
                    if pad.GetNetCode() != net_code or not pad.IsOnLayer(layer):
                        return True
                if pad.IsOnLayer(layer) and pad.GetNetCode() != net_code and \
                        pad.GetEffectiveShape(layer).Collide(shape, CLEARANCE):
                    return True
        for item in self.board.GetTracks():
            if item.GetNetCode() == net_code or not item.IsOnLayer(layer):
                continue
            if item.GetEffectiveShape(layer).Collide(shape, CLEARANCE):
                return True
        return False


def straighten(board):
    obstacles = Obstacles(board)
    fixed, failed = 0, []
    for track in off_angle_tracks(board):
        start, end = track.GetStart(), track.GetEnd()
        layouts = [((start, corner), (corner, end)) for corner in corners(start, end)]
        layouts += [(pair,) for pair in end_in_pad_alternatives(board, track)]
        for layout in layouts:
            pieces = []
            for a, b in layout:
                if a == b:
                    continue
                piece = pcbnew.PCB_TRACK(board)
                piece.SetStart(a)
                piece.SetEnd(b)
                piece.SetWidth(track.GetWidth())
                piece.SetLayer(track.GetLayer())
                piece.SetNetCode(track.GetNetCode())
                pieces.append(piece)
            if not any(obstacles.blocks(piece) for piece in pieces):
                board.Remove(track)
                for piece in pieces:
                    board.Add(piece)
                fixed += 1
                break
        else:
            failed.append((track.GetNetname(), pcbnew.ToMM(start.x) - board_builder.ORIGIN_X,
                           board_builder.ORIGIN_Y - pcbnew.ToMM(start.y), pcbnew.ToMM(track.GetLength())))
    return fixed, failed


def main():
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    fixed, failed = straighten(board)
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    print(f"{fixed} track pieces bent to 0/45/90 degrees")
    for net, u, v, length in failed:
        print(f"  no clear bend: {net} at u {u:.2f}, v {v:.2f}, {length:.2f} mm long")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
