"""Routes DigitalStethoscope.kicad_pcb with Freerouting and refills the planes.

    "<KiCad 9>/bin/python.exe" route.py export <file.dsn>
    java -jar freerouting.jar -de <file.dsn> -do <file.ses> -mp 30
    "<KiCad 9>/bin/python.exe" route.py import <file.ses>
"""

from __future__ import annotations

import pathlib
import re
import sys

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
BOARD_FILE = HERE.parent / "DigitalStethoscope.kicad_pcb"


def main() -> None:
    action, path = sys.argv[1], sys.argv[2]
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    if action == "export":
        # Copper laid before the autorouter (converter loop, USB pair) is exported as fixed wiring.
        for track in board.GetTracks():
            track.SetLocked(True)
        # The Specctra export turns every rule area into a full keep-out; rule areas that only keep parts
        # out (the cell swelling space on the bottom) must not stop tracks and vias.
        # The In2 track limits concern only the plane layer, which the router does not use; exported, they
        # would stop every via.
        for zone in list(board.Zones()):
            in2_only = zone.GetLayerSet().Seq() and all(layer == pcbnew.In2_Cu for layer in zone.GetLayerSet().Seq())
            if zone.GetIsRuleArea() and (in2_only or (not zone.GetDoNotAllowTracks() and not zone.GetDoNotAllowVias())):
                board.Remove(zone)
        if not pcbnew.ExportSpecctraDSN(board, path):
            raise SystemExit("DSN export failed")
        text = pathlib.Path(path).read_text(encoding="utf-8")
        for layer in ("In1.Cu", "In2.Cu"):
            # In1 is the solid GND plane and In2 the VSYS and 3V3 regions; the router reaches them only
            # through vias, so signals run on the top and bottom layers.
            text = re.sub(rf"(\(layer {re.escape(layer)}\s+\(type )signal\)", r"\1power)", text)
        pathlib.Path(path).write_text(text, encoding="utf-8")
        print("exported", path)
        return
    if action == "import":
        if not pcbnew.ImportSpecctraSES(board, path):
            raise SystemExit("SES import failed")
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    print("saved", BOARD_FILE)


if __name__ == "__main__":
    main()
