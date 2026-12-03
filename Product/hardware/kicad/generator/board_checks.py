"""Checks the finished board for track angles and silkscreen layout; exits with 1 on any violation.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" board_checks.py [board.kicad_pcb]

- Every straight track piece runs at a multiple of 45 degrees.
- Every visible silkscreen text reads from the bottom edge (0 degrees) or from the right edge
  (90 degrees) and overlaps no other text. Texts and pin-1 dots keep clear of solder-mask openings, vias and the board edge;
  texts also keep clear of the body of every part, pin-1 dots of every part but their own.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import silkscreen  # noqa: E402

# KiCad stores coordinates in whole nanometres; rounding from millimetres leaves up to 2 nm of skew.
ANGLE_TOLERANCE = 2


def is_octilinear(start, end):
    dx, dy = abs(end.x - start.x), abs(end.y - start.y)
    return min(dx, dy) <= ANGLE_TOLERANCE or abs(dx - dy) <= ANGLE_TOLERANCE


def uv(point):
    return pcbnew.ToMM(point.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - pcbnew.ToMM(point.y)


def track_angle_violations(board):
    violations = []
    for track in board.GetTracks():
        if track.Type() == pcbnew.PCB_TRACE_T and not is_octilinear(track.GetStart(), track.GetEnd()):
            u, v = uv(track.GetStart())
            violations.append(f"track {track.GetNetname()} on {board.GetLayerName(track.GetLayer())} at u {u:.2f}, "
                              f"v {v:.2f} is not at a multiple of 45 degrees")
    return violations


def silkscreen_texts(board):
    """Every visible text on a silkscreen layer: board texts, footprint fields and footprint texts."""
    texts = [drawing for drawing in board.GetDrawings() if drawing.GetClass() == "PCB_TEXT"]
    for footprint in board.GetFootprints():
        texts += list(footprint.GetFields())
        texts += [item for item in footprint.GraphicalItems() if item.GetClass() == "PCB_TEXT"]
    return [text for text in texts
            if text.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and text.IsVisible() and text.GetText()]


def silkscreen_violations(board):
    layout = silkscreen.Silkscreen(board)
    violations = []
    for text in silkscreen_texts(board):
        layer = text.GetLayer()
        name = f"silkscreen text {text.GetShownText(False)!r}"
        angle = silkscreen.reading_angle(text)
        if not any(abs(angle - allowed) < 0.01 for allowed in silkscreen.READING_ANGLES):
            violations.append(f"{name} reads at {angle:.0f} degrees")
        box = silkscreen.text_box(text)
        for reason, hit in (("lies on a solder-mask opening", layout.touches_mask(layer, box)),
                            ("lies on a via", layout.touches_via(box)),
                            ("lies within the board edge clearance", layout.near_edge(box)),
                            ("lies under a part", layout.under_part(layer, box))):
            if hit:
                violations.append(f"{name} {reason}")
    texts = silkscreen_texts(board)
    for index, first in enumerate(texts):
        for second in texts[index + 1:]:
            if first.GetLayer() == second.GetLayer() and silkscreen.overlaps(
                    silkscreen.text_box(first), silkscreen.text_box(second)):
                violations.append(f"silkscreen texts {first.GetShownText(False)!r} and "
                                  f"{second.GetShownText(False)!r} overlap")
    for footprint in board.GetFootprints():
        for item in footprint.GraphicalItems():
            if silkscreen.is_pin_one_dot(item) and item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                box = silkscreen.box_mm(item.GetBoundingBox())
                if layout.blocked(item.GetLayer(), box, owner=footprint.GetReference()):
                    violations.append(f"pin-1 mark of {footprint.GetReference()} lies on a pad, a via, a part or the edge")
    return violations


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else str(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(path)
    violations = track_angle_violations(board) + silkscreen_violations(board)
    for violation in violations:
        print(violation)
    print(f"board checks: {len(violations)} violations")
    if violations:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
