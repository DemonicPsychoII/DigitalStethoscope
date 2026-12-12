"""Lays 0.25 mm neck-downs from the fine-pitch pads of the wide supply nets before the autorouter runs.

Run with KiCad's Python after converter_copper.py:  "<KiCad 9>/bin/python.exe" neck_downs.py
A supply net is routed 0.5 mm wide (net class Supply). A 0.5 mm track cannot enter a pad of a 0.5 mm
pitch package without breaking the clearance to the neighbouring pins, so each such pad gets a straight
0.25 mm stub away from its package, at most 0.8 mm past the pad edge and under 1 mm from the pad centre,
and the autorouter joins the wide track at the stub's end. The stubs are locked.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

NECK_WIDTH = 0.25
NECK_LENGTH = 0.8  # from the pad edge
NECK_LIMIT = 0.95  # from the pad centre; plane_checks.py allows narrow supply pieces only under 1 mm
BRIDGE_LENGTH = 1.0  # centre to centre
CLEARANCE = 0.2  # Supply net class
FINE_PITCH_CLEARANCE = 0.12  # the DRC rule "Fine-pitch supply pins" of board.py allows 0.1 mm in these courtyards
FINE_PITCH_PARTS = {"U3", "U4", "J2"}
WIDE_NETS = set(board_builder.NET_CLASS_PATTERNS["Supply"])
LAID_BY_CONVERTER_COPPER = {"U5"}
LAID_BY_HARD_NET_COPPER = {"U3.1", "U3.2"}  # repairs/31-hard-nets.json lays the charger outputs


def row_neighbour(footprint, pad, direction) -> bool:
    """True where another pin of the footprint lies on the pad's row in the given direction."""
    position = pad.GetPosition()
    for other in footprint.Pads():
        offset = other.GetPosition() - position
        along = offset.x * direction[0] + offset.y * direction[1]
        across = abs(offset.x * direction[1] - offset.y * direction[0])
        if other.GetNumber() != pad.GetNumber() and along > 0 and across < pcbnew.FromMM(0.05):
            return True
    return False


def main() -> None:
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    laid = 0
    skipped = []
    bridged = []
    obstacles = [pad for item in board.GetFootprints() for pad in item.Pads()] + list(board.GetTracks())
    for footprint in board.GetFootprints():
        if footprint.GetReference() in LAID_BY_CONVERTER_COPPER:
            continue
        centre = footprint.GetPosition()
        for pad in footprint.Pads():
            if pad.GetNetname() not in WIDE_NETS or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            if f"{footprint.GetReference()}.{pad.GetNumber()}" in LAID_BY_HARD_NET_COPPER:
                continue
            box = pad.GetBoundingBox()
            if min(pcbnew.ToMM(box.GetWidth()), pcbnew.ToMM(box.GetHeight())) >= 0.5:
                continue
            position = pad.GetPosition()
            dx, dy = position.x - centre.x, position.y - centre.y
            outward = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
            # The stub leaves away from the package; a pin at the end of its row leaves along the row first, so
            # that its stub diverges from the neighbouring pin's stub and both ends take a full-width track.
            # Where a direction runs into another net's copper, the next one is tried.
            sideways = [(outward[1], outward[0]), (-outward[1], -outward[0])]
            row_ends = [direction for direction in sideways if not row_neighbour(footprint, pad, direction)]
            candidates = row_ends + [outward] + [direction for direction in sideways if direction not in row_ends]
            required = pcbnew.FromMM(FINE_PITCH_CLEARANCE if footprint.GetReference() in FINE_PITCH_PARTS
                                     else CLEARANCE)
            end = None
            for direction in candidates:
                half = pcbnew.ToMM(box.GetWidth() if direction[0] else box.GetHeight()) / 2
                length = pcbnew.FromMM(min(half + NECK_LENGTH, NECK_LIMIT))
                trial = pcbnew.VECTOR2I(position.x + direction[0] * length, position.y + direction[1] * length)
                segment = pcbnew.SHAPE_SEGMENT(position, trial, pcbnew.FromMM(NECK_WIDTH))
                layer = pcbnew.B_Cu if footprint.IsFlipped() else pcbnew.F_Cu
                if not any(other.GetNetCode() != pad.GetNetCode() and other.IsOnLayer(layer)
                           and other.GetEffectiveShape(layer).Collide(segment, required)
                           for other in obstacles):
                    end = trial
                    break
            if end is None:
                # A pin hemmed in by other nets is bridged to a neighbouring pin of the same net, whose stub then
                # carries both.
                partners = sorted((other for other in footprint.Pads() if other.GetNumber() != pad.GetNumber()
                                   and other.GetNetCode() == pad.GetNetCode()),
                                  key=lambda other: (other.GetPosition() - position).EuclideanNorm())
                for partner in partners:
                    if (partner.GetPosition() - position).EuclideanNorm() > pcbnew.FromMM(BRIDGE_LENGTH):
                        break
                    segment = pcbnew.SHAPE_SEGMENT(position, partner.GetPosition(), pcbnew.FromMM(NECK_WIDTH))
                    if not any(other.GetNetCode() != pad.GetNetCode() and other.IsOnLayer(layer)
                               and other.GetEffectiveShape(layer).Collide(segment, required)
                               for other in obstacles):
                        end = partner.GetPosition()
                        bridged.append(f"{footprint.GetReference()}.{pad.GetNumber()}-{partner.GetNumber()}")
                        break
            if end is None:
                skipped.append(f"{footprint.GetReference()}.{pad.GetNumber()}")
                continue
            track = pcbnew.PCB_TRACK(board)
            track.SetStart(position)
            track.SetEnd(end)
            track.SetWidth(pcbnew.FromMM(NECK_WIDTH))
            track.SetLayer(pcbnew.B_Cu if footprint.IsFlipped() else pcbnew.F_Cu)
            track.SetNet(pad.GetNet())
            track.SetLocked(True)
            board.Add(track)
            obstacles.append(track)
            laid += 1
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{laid} neck-downs laid, of which bridges {bridged}; no free direction at {skipped}")


if __name__ == "__main__":
    main()
