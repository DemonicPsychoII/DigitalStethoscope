"""Adds GND vias at the far ends of outer-layer GND pour islands that a single via ties to the planes.

Run with KiCad's Python after silkscreen.py:  "<KiCad 9>/bin/python.exe" ground_stitching_vias.py

The pours keep 0.25 mm from the copper of other nets, which closes necks of the outer GND pours: pieces of them
hang on one via over up to 10 mm. Each via of VIAS sits at the end of such a piece farthest from its via, where
it keeps the clearances of the board's rules on all six layers and stays out of the keep-outs, the display
spacers, the pads and the solder-mask openings. plane_checks.py tests the pieces. Coordinates are board
millimetres (u, v) as in design.py. A via the board already has is not added again. The zones are refilled.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import complete_routes  # noqa: E402

# (u, v) of each via, with the piece it ties: layer, extent (u, v ranges) before the via.
VIAS = [
    ((32.84, 14.53), "F.Cu, u 29.1 to 33.7, v 13.6 to 22.9"),
    ((83.68, 15.76), "F.Cu, u 80.8 to 89.7, v 13.7 to 17.7"),
    ((82.66, 20.08), "F.Cu, u 78.0 to 88.8, v 17.7 to 22.3"),
    ((34.11, 24.16), "F.Cu, u 30.8 to 40.6, v 22.1 to 26.5, beside U5"),
    ((23.16, 27.75), "F.Cu, u 22.8 to 27.0, v 23.6 to 28.8"),
    ((97.27, 10.82), "B.Cu, u 94.2 to 103.5, v 9.9 to 12.8"),
    ((58.05, 15.59), "B.Cu, u 53.5 to 63.1, v 12.8 to 17.8"),
    ((62.07, 24.10), "B.Cu, u 59.3 to 64.8, v 23.6 to 26.2"),
]
TOLERANCE = 0.01


def uv(position):
    return pcbnew.ToMM(position.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - pcbnew.ToMM(position.y)


def main():
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    ground = board_builder.net_item(board, "GND").GetNetCode()
    existing = [uv(track.GetPosition()) for track in board.GetTracks()
                if track.Type() == pcbnew.PCB_VIA_T and track.GetNetCode() == ground]
    added = 0
    for (u, v), _piece in VIAS:
        if any(math.hypot(u - x, v - y) < TOLERANCE for x, y in existing):
            continue
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(board_builder.point(u, v))
        via.SetWidth(board_builder.millimetres(complete_routes.VIA_DIAMETER))
        via.SetDrill(board_builder.millimetres(complete_routes.VIA_DRILL))
        via.SetNetCode(ground)
        via.SetLocked(True)
        board.Add(via)
        added += 1
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{added} GND vias added, {len(VIAS) - added} already in place")


if __name__ == "__main__":
    main()
