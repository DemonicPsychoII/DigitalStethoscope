"""Lays 0.25 mm neck-downs from the fine-pitch pads of the wide supply nets before the autorouter runs.

Run with KiCad's Python after converter_copper.py:  "<KiCad 9>/bin/python.exe" neck_downs.py
A supply net is routed 0.5 mm wide (net class Supply). A 0.5 mm track cannot enter a pad of a 0.5 mm
pitch package without breaking the clearance to the neighbouring pins, so each such pad gets a straight
0.25 mm stub away from its package, at most 0.8 mm long, and the autorouter joins the wide track at the
stub's end. The stubs are locked.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

NECK_WIDTH = 0.25
NECK_LENGTH = 0.8  # from the pad edge
WIDE_NETS = set(board_builder.NET_CLASS_PATTERNS["Supply"])
LAID_BY_CONVERTER_COPPER = {"U5"}


def main() -> None:
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    laid = 0
    for footprint in board.GetFootprints():
        if footprint.GetReference() in LAID_BY_CONVERTER_COPPER:
            continue
        centre = footprint.GetPosition()
        for pad in footprint.Pads():
            if pad.GetNetname() not in WIDE_NETS or pad.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            box = pad.GetBoundingBox()
            if min(pcbnew.ToMM(box.GetWidth()), pcbnew.ToMM(box.GetHeight())) >= 0.5:
                continue
            position = pad.GetPosition()
            dx, dy = position.x - centre.x, position.y - centre.y
            if abs(dx) >= abs(dy):
                direction = (1 if dx > 0 else -1, 0)
                half = pcbnew.ToMM(box.GetWidth()) / 2
            else:
                direction = (0, 1 if dy > 0 else -1)
                half = pcbnew.ToMM(box.GetHeight()) / 2
            length = pcbnew.FromMM(half + NECK_LENGTH)
            end = pcbnew.VECTOR2I(position.x + direction[0] * length, position.y + direction[1] * length)
            track = pcbnew.PCB_TRACK(board)
            track.SetStart(position)
            track.SetEnd(end)
            track.SetWidth(pcbnew.FromMM(NECK_WIDTH))
            track.SetLayer(pcbnew.B_Cu if footprint.IsFlipped() else pcbnew.F_Cu)
            track.SetNet(pad.GetNet())
            track.SetLocked(True)
            board.Add(track)
            laid += 1
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{laid} neck-downs laid")


if __name__ == "__main__":
    main()
