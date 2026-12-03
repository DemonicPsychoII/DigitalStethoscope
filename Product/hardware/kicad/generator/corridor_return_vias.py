"""Puts a ground via next to every via of a signal that runs in an In2 corridor.

Run with KiCad's Python after the corridor signals are routed:  "<KiCad 9>/bin/python.exe" corridor_return_vias.py
A signal in an In2 corridor uses In1 as its reference plane; on the outer layers it refers to In1 too,
but its return current changes from one side of In1 to the other at each via. A ground via within
RETURN_DISTANCE of the signal via gives that return current a short path.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import complete_routes  # noqa: E402

RETURN_DISTANCE = 1.2


def via_blocked(grid, net, x, y):
    """Like complete_routes.via_blocked, but the In2 track limits (marked -1 on In2 only) do not stop a via."""
    j, i = grid.index(x, y)
    if not (0 <= j < grid.ny and 0 <= i < grid.nx) or grid.blocked[j, i]:
        return True
    for layer in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        value = grid.maps[layer][j, i]
        if value not in (0, net) and not (layer == pcbnew.In2_Cu and value == -1):
            return True
    return False


def corridor_nets():
    return {net for _, nets in board_builder.design.IN2_CORRIDORS for net in nets}


def main() -> None:
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    ground = board.FindNet("GND").GetNetCode()
    grid = complete_routes.build_grid(board, complete_routes.VIA_DIAMETER / 2 + 0.2)
    nets = corridor_nets()
    signal_vias = [item for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA) and item.GetNetname() in nets]
    ground_vias = [item for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA) and item.GetNetCode() == ground]
    added = 0
    missing = []
    for via in signal_vias:
        x, y = pcbnew.ToMM(via.GetPosition().x), pcbnew.ToMM(via.GetPosition().y)
        if any(math.hypot(pcbnew.ToMM(other.GetPosition().x) - x, pcbnew.ToMM(other.GetPosition().y) - y) <= RETURN_DISTANCE
               for other in ground_vias):
            continue
        placed = None
        for radius in (0.75, 0.9, 1.05, 1.2):
            for step in range(16):
                angle = 2 * math.pi * step / 16
                candidate = (x + radius * math.cos(angle), y + radius * math.sin(angle))
                if not via_blocked(grid, ground, *candidate):
                    placed = candidate
                    break
            if placed:
                break
        if not placed:
            missing.append((via.GetNetname(), round(x - board_builder.ORIGIN_X, 2), round(board_builder.ORIGIN_Y - y, 2)))
            continue
        complete_routes.add_via(board, ground, *placed)
        for layer in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            grid.add_segment(layer, ground, placed, placed, complete_routes.VIA_DIAMETER, complete_routes.VIA_DIAMETER / 2 + 0.2)
        added += 1
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{added} return vias added; {len(signal_vias)} corridor signal vias; without a return via: {missing}")


if __name__ == "__main__":
    main()
