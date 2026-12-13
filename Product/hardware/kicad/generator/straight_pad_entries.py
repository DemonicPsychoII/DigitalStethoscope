"""Lets the tracks into the display wire pads J4 1, 3 and 4 and into RT2's pad 1 leave the pad at a right angle.

Run with KiCad's Python after finish.py:  "<KiCad 9>/bin/python.exe" straight_pad_entries.py

These pads carry wires soldered by hand; a track that leaves a pad straight, and its teardrop
(teardrops.py), keeps the pad on the board when a wire is pulled. Each entry of the approved board is
replaced by a straight piece out of the pad and a bend outside it, to the via the track already reached;
no via moves. Coordinates are board millimetres (u, v) as in design.py.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import debug_uart_resistors  # noqa: E402
import sexp  # noqa: E402
import silkscreen  # noqa: E402

# Per pad: (net, layer, width, segments of the approved entry, new segments). The new pieces end exactly on
# the pad centre and on the via of the approved entry.
ENTRIES = {
    "J4 pad 1": ("DISPLAY_SUPPLY", pcbnew.F_Cu, 0.25,
                 [((30.434, 22.016), (29.75, 22.7)), ((30.574, 22.016), (30.434, 22.016))],
                 [((29.75, 22.7), (30.5736, 22.7)), ((30.5736, 22.7), (30.5736, 22.0165))]),
    "J4 pad 3": ("DISPLAY_DATA", pcbnew.F_Cu, 0.15,
                 [((29.75, 19.7), (31.56, 17.89))],
                 [((29.75, 19.7), (30.5996, 19.7)), ((30.5996, 19.7), (31.5596, 18.74)), ((31.5596, 18.74), (31.5596, 17.8904))]),
    "J4 pad 4": ("DISPLAY_CLOCK", pcbnew.F_Cu, 0.15,
                 [((29.75, 18.2), (30.23, 17.72)), ((30.23, 17.72), (30.722, 17.72))],
                 [((29.75, 18.2), (30.7219, 18.2)), ((30.7219, 18.2), (30.7219, 17.7196))]),
    "RT2 pad 1": ("BATTERY_TEMPERATURE_CELL", pcbnew.B_Cu, 0.15,
                  [((4.55, 24.77), (3.499, 23.719))],
                  [((4.55, 24.77), (3.4995, 24.77)), ((3.4995, 24.77), (3.4995, 23.7195))]),
}


def main():
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    removed = []
    added = 0
    for name, (net, layer, width, old, new) in ENTRIES.items():
        if debug_uart_resistors.find(board, net, layer, *new[0]) is not None:
            continue
        for start, end in old:
            track = debug_uart_resistors.find(board, net, layer, start, end)
            if track is None:
                raise SystemExit(f"{name}: segment {start}-{end} not found: the board differs from the approved one")
            removed.append(track.m_Uuid.AsString())
        net_code = board.FindNet(net).GetNetCode()
        for start, end in new:
            track = pcbnew.PCB_TRACK(board)
            track.SetStart(board_builder.point(*start))
            track.SetEnd(board_builder.point(*end))
            track.SetWidth(board_builder.millimetres(width))
            track.SetLayer(layer)
            track.SetNetCode(net_code)
            track.SetLocked(True)
            board.Add(track)
            added += 1
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    del board
    if removed:
        silkscreen.delete_blocks(board_builder.BOARD_FILE, "segment", lambda block: sexp.find(block, "uuid")[1] in removed)
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{len(removed)} entry segments replaced by {added} straight ones")


if __name__ == "__main__":
    main()
