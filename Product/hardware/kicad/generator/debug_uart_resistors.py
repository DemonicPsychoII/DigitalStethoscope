"""Puts the 1 kOhm series resistors R79 and R80 between the Tag-Connect pads of J5 and the module's UART0 pins.

Run with KiCad's Python after finish.py:  "<KiCad 9>/bin/python.exe" debug_uart_resistors.py

R79 sits in the top-layer track from J5 pad 6 to the module's GPIO44 (pin 36), R80 in the branch from the
junction via of GPIO43 (pin 37) to J5 pad 5. The J5 side of each resistor carries the nets
DEBUG_UART_RECEIVE and DEBUG_UART_TRANSMIT of design.py. The script places the two parts from design.py
if the board lacks them, re-applies the assembly class of every part (R3 is soldered by hand), and
replaces the copper of the two J5 branches; every other track, via and zone stays. Coordinates are board
millimetres (u, v) as in design.py. The zones are refilled.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import complete_routes  # noqa: E402
import design  # noqa: E402
import sexp  # noqa: E402
import silkscreen  # noqa: E402

WIDTH = 0.15
TOLERANCE = 0.01

# Segments of the approved board that the two branches replace: (net, layer, start, end).
REMOVED = [
    ("UART_RECEIVE", pcbnew.F_Cu, (107.27, 7.82), (107.27, 4.64)),
    ("UART_TRANSMIT", pcbnew.In2_Cu, (107.27, 2.66), (107.27, 6.48)),
    ("UART_TRANSMIT", pcbnew.In2_Cu, (107.27, 6.48), (108.99, 8.2)),
]
# Copper of the J5 side whose net changes: (old net, new net, layer or None for a via, start, end).
RENAMED = [
    ("UART_TRANSMIT", "DEBUG_UART_TRANSMIT", pcbnew.F_Cu, (107.27, 3.36), (107.27, 2.66)),
    ("UART_TRANSMIT", "DEBUG_UART_TRANSMIT", None, (107.27, 2.66), (107.27, 2.66)),
]
# New copper: (net, layer, start, end); a via where layer is None. Each piece ends exactly on the pad
# centre, via or track end of the approved board that it joins. The via keeps 0.31 mm of copper from J5's
# alignment hole, against JLCPCB's 0.2 mm from a non-plated hole to copper.
ADDED = [
    ("DEBUG_UART_RECEIVE", pcbnew.F_Cu, (107.27, 4.635), (107.27, 6.49)),
    ("UART_RECEIVE", pcbnew.F_Cu, (107.27, 7.51), (107.27, 7.8233)),
    ("DEBUG_UART_TRANSMIT", pcbnew.In2_Cu, (107.27, 2.6561), (107.27, 5.28)),
    ("DEBUG_UART_TRANSMIT", pcbnew.In2_Cu, (107.27, 5.28), (107.92, 5.93)),
    ("DEBUG_UART_TRANSMIT", None, (107.92, 5.93), (107.92, 5.93)),
    ("DEBUG_UART_TRANSMIT", pcbnew.F_Cu, (107.92, 5.93), (108.48, 6.49)),
    ("UART_TRANSMIT", pcbnew.F_Cu, (108.6, 7.51), (108.6, 7.8098)),
    ("UART_TRANSMIT", pcbnew.F_Cu, (108.6, 7.8098), (108.99, 8.1998)),
]


def uv(position):
    return pcbnew.ToMM(position.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - pcbnew.ToMM(position.y)


def same(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1]) < TOLERANCE


def matches(track, net, layer, start, end):
    if track.GetNetname() != net:
        return False
    if layer is None:
        return track.Type() == pcbnew.PCB_VIA_T and same(uv(track.GetPosition()), start)
    if track.Type() != pcbnew.PCB_TRACE_T or track.GetLayer() != layer:
        return False
    ends = (uv(track.GetStart()), uv(track.GetEnd()))
    return (same(ends[0], start) and same(ends[1], end)) or (same(ends[0], end) and same(ends[1], start))


def find(board, net, layer, start, end):
    found = [track for track in board.GetTracks() if matches(track, net, layer, start, end)]
    return found[0] if len(found) == 1 else None


def main():
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    parts = {item.reference: item for item in design.PARTS}
    placed = []
    for reference in ("R79", "R80"):
        if board.FindFootprintByReference(reference) is None:
            board_builder.place_part(board, parts[reference])
            placed.append(reference)
    for footprint in board.GetFootprints():
        item = parts.get(footprint.GetReference())
        if item is None:
            continue
        board_builder.apply_assembly(footprint, item)
        for pad in footprint.Pads():
            net = item.pins.get(pad.GetNumber())
            if net and pad.GetNetname() != net:
                pad.SetNet(board_builder.net_item(board, net))
    removed = []
    if find(board, *ADDED[0]) is not None:
        print("copper of the J5 branches already in place")
    else:
        # Everything is looked up before the board changes; deleting through pcbnew breaks the SWIG type
        # table of KiCad 9's Python, so the replaced segments go by their identifiers in the file text.
        for entry in REMOVED:
            track = find(board, *entry)
            if track is None:
                raise SystemExit(f"segment {entry} not found: the board differs from the approved one")
            removed.append(track.m_Uuid.AsString())
        renamed = []
        for old, new, layer, start, end in RENAMED:
            track = find(board, old, layer, start, end)
            if track is None:
                raise SystemExit(f"{old} at {start} not found")
            renamed.append((track, new))
        for track, new in renamed:
            track.SetNet(board_builder.net_item(board, new))
        for net, layer, start, end in ADDED:
            net_code = board_builder.net_item(board, net).GetNetCode()
            if layer is None:
                via = pcbnew.PCB_VIA(board)
                via.SetPosition(board_builder.point(*start))
                via.SetWidth(board_builder.millimetres(complete_routes.VIA_DIAMETER))
                via.SetDrill(board_builder.millimetres(complete_routes.VIA_DRILL))
                via.SetNetCode(net_code)
                via.SetLocked(True)
                board.Add(via)
                continue
            track = pcbnew.PCB_TRACK(board)
            track.SetStart(board_builder.point(*start))
            track.SetEnd(board_builder.point(*end))
            track.SetWidth(board_builder.millimetres(WIDTH))
            track.SetLayer(layer)
            track.SetNetCode(net_code)
            track.SetLocked(True)
            board.Add(track)
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    del board
    if removed:
        silkscreen.delete_blocks(board_builder.BOARD_FILE, "segment",
                                 lambda block: sexp.find(block, "uuid")[1] in removed)
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"placed {' '.join(placed) or 'nothing new'}; J5 branches through R79 and R80")



if __name__ == "__main__":
    main()
