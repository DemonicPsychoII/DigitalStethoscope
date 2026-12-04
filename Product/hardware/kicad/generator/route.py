"""Routes DigitalStethoscope.kicad_pcb with Freerouting and refills the planes.

    "<KiCad 9>/bin/python.exe" route.py export <file.dsn>
    java -jar freerouting.jar -de <file.dsn> -do <file.ses> -mp 30
    "<KiCad 9>/bin/python.exe" route.py import <file.ses>
"""

from __future__ import annotations

import os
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
        # Copper laid by construction (converter loop, neck-downs, long signals) is locked by its script; the
        # USB pair is locked here. Earlier autorouter copper stays movable, so a further run can rip it up.
        for track in board.GetTracks():
            if track.GetNetname() in ("USB_DATA_PLUS", "USB_DATA_MINUS"):
                track.SetLocked(True)
        # The Specctra export turns every rule area into a full keep-out; rule areas that only keep parts
        # out (the cell swelling space on the bottom) must not stop tracks and vias.
        for zone in list(board.Zones()):
            if zone.GetIsRuleArea() and not zone.GetDoNotAllowTracks() and not zone.GetDoNotAllowVias():
                board.Remove(zone)
        if not pcbnew.ExportSpecctraDSN(board, path):
            raise SystemExit("DSN export failed")
        text = pathlib.Path(path).read_text(encoding="utf-8")
        for layer in ("In1.Cu", "In3.Cu", "In4.Cu"):
            # In1 and In3 are the ground planes and In4 the power layer; the router reaches them only through
            # vias. Signals run on F.Cu, In2.Cu and B.Cu.
            text = re.sub(rf"(\(layer {re.escape(layer)}\s+\(type )signal\)", r"\1power)", text)
        # The In2 rule areas forbid tracks only: as wire keep-outs they leave vias through In2 free.
        text = re.sub(r"\(keepout (\"[^\"]*\") \(polygon In2\.Cu", r"(wire_keepout \1 (polygon In2.Cu", text)
        pathlib.Path(path).write_text(text, encoding="utf-8")
        print("exported", path, flush=True)
        # The board object lost zones through Remove(); its destructor crashes, so leave without it.
        os._exit(0)
    if action == "import":
        if not pcbnew.ImportSpecctraSES(board, path):
            raise SystemExit("SES import failed")
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    print("saved", BOARD_FILE)


if __name__ == "__main__":
    main()
