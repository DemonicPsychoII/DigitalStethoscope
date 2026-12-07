"""Removes every track, arc and via and every copper zone on a signal layer (F.Cu, In2.Cu, B.Cu) from the board,
keeping the parts, the outline, the rule areas and the plane zones on In1.Cu, In3.Cu and In4.Cu, which are refilled.
The board is then ready to be routed from nothing."""
import pathlib

import pcbnew

BOARD = pathlib.Path(__file__).resolve().parent.parent / "DigitalStethoscope.kicad_pcb"
SIGNAL_LAYERS = {pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu}


def main() -> None:
    board = pcbnew.LoadBoard(str(BOARD))
    tracks = list(board.GetTracks())
    for item in tracks:
        board.Remove(item)
    zones = [zone for zone in board.Zones()
             if not zone.GetIsRuleArea() and any(layer in SIGNAL_LAYERS for layer in zone.GetLayerSet().Seq())]
    for zone in zones:
        board.Remove(zone)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD), board)
    print(f"removed {len(tracks)} tracks, arcs and vias and {len(zones)} signal-layer zones; "
          f"planes kept: {sorted({(zone.GetNetname(), board.GetLayerName(zone.GetLayer())) for zone in board.Zones() if not zone.GetIsRuleArea()})}")


if __name__ == "__main__":
    main()
