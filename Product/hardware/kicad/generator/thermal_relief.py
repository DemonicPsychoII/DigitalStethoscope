"""Connects the ground pads of design.THERMAL_RELIEF to the top GND pour through thermal-relief spokes.

Run with KiCad's Python after finish.py:  "<KiCad 9>/bin/python.exe" thermal_relief.py

The GND pour connects pads solidly (board.copper_zone). On an 0402 part whose other pad sits on a thin
track, the pour draws heat from the ground pad in reflow, so its solder melts later than the other pad's;
EPCI's mounting guide survey (v2.0, July 2018) names this difference in heat capacity as a cause of
tombstoning, which it finds most with small, light parts. The listed pads get a local thermal-relief
connection with design.THERMAL_SPOKE_WIDTH spokes and a design.THERMAL_GAP gap; their track to the plane
via stays. The zones are refilled.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import design  # noqa: E402


def main():
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    changed = []
    for reference in design.THERMAL_RELIEF:
        footprint = board.FindFootprintByReference(reference)
        pads = [pad for pad in footprint.Pads() if pad.GetNetname() == "GND"]
        if len(pads) != 1:
            raise SystemExit(f"{reference}: expected one GND pad, found {len(pads)}")
        pad = pads[0]
        pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        pad.SetLocalThermalSpokeWidthOverride(board_builder.millimetres(design.THERMAL_SPOKE_WIDTH))
        pad.SetThermalGap(board_builder.millimetres(design.THERMAL_GAP))
        changed.append(f"{reference}.{pad.GetNumber()}")
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"thermal relief on {len(changed)} pads: {' '.join(changed)}")


if __name__ == "__main__":
    main()
