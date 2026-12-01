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
        if not pcbnew.ExportSpecctraDSN(board, path):
            raise SystemExit("DSN export failed")
        text = pathlib.Path(path).read_text(encoding="utf-8")
        for layer in ("In1.Cu",):
            # In1 is the solid GND plane; the router reaches it only through vias.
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
