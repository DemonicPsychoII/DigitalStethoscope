"""Routes DigitalStethoscope.kicad_pcb with Freerouting and refills the planes.

    "<KiCad 9>/bin/python.exe" route.py lock
    "<KiCad 9>/bin/python.exe" route.py export <file.dsn> [board.kicad_pcb]
    java -jar freerouting.jar -de <file.dsn> -do <file.ses> -mp 30
    "<KiCad 9>/bin/python.exe" route.py import <file.ses> [board.kicad_pcb]

lock fixes all copper on the board as construction. The export writes locked copper as fixed and other
copper as wires the router may rip up and route again; the import puts back the locked copper the session
does not carry.
"""

from __future__ import annotations

import os
import pathlib
import re
import sys

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
BOARD_FILE = HERE.parent / "DigitalStethoscope.kicad_pcb"


# Nets that cross the narrow middle of the board between the rear, the centre and the module. Freerouting routes
# the nets of this class first (settings in freerouting-home: router.autorouter.priority_net_classes); routed
# after the local nets, these found no way through the corridors.
PRIORITY_NETS = ("DISPLAY_DATA", "DISPLAY_CLOCK", "DISPLAY_DATA_COMMAND", "STATUS_RED", "STATUS_GREEN", "STATUS_BLUE",
                 "UART_RECEIVE", "UART_TRANSMIT", "BOOT", "POWER_KILL", "MODULE_ENABLE", "FILTER_RAW",
                 "DISPLAY_BACKLIGHT", "MICROPHONE_WORD_SELECT", "CHARGER_STATUS", "CHARGER_FAULT", "USB_POWER_SENSE",
                 "BUCK_ENABLE", "STATUS_RED_CATHODE", "STATUS_GREEN_CATHODE", "STATUS_BLUE_CATHODE")


def priority_class(text: str) -> str:
    """Moves PRIORITY_NETS from the default net class of the DSN into a class Priority with the same rules."""
    start = text.index("(class kicad_default ")
    circuit = text.index("(circuit", start)
    names = text[start + len("(class kicad_default "):circuit].split()
    end = text.index("\n    )\n", circuit) + len("\n    )\n")
    rules = text[circuit:end]
    kept = [name for name in names if name not in PRIORITY_NETS]
    moved = [name for name in PRIORITY_NETS if name in names]
    return (text[:start] + "(class kicad_default " + " ".join(kept) + "\n      " + rules
            + "    (class Priority " + " ".join(moved) + "\n      " + rules + text[end:])


def is_constructed(track) -> bool:
    return track.IsLocked()


def copper_record(track) -> tuple:
    if isinstance(track, pcbnew.PCB_VIA):
        position = track.GetPosition()
        return ("via", track.GetNetname(), position.x, position.y, track.GetWidth(pcbnew.F_Cu), track.GetDrill(),
                track.TopLayer(), track.BottomLayer(), track.IsLocked())
    return ("track", track.GetNetname(), track.GetStart().x, track.GetStart().y, track.GetEnd().x,
            track.GetEnd().y, track.GetWidth(), track.GetLayer(), track.IsLocked())


def add_copper(board, record) -> None:
    kind, net = record[0], board.FindNet(record[1])
    if kind == "via":
        _, _, x, y, width, drill, top, bottom, locked = record
        item = pcbnew.PCB_VIA(board)
        item.SetPosition(pcbnew.VECTOR2I(x, y))
        item.SetWidth(width)
        item.SetDrill(drill)
        item.SetLayerPair(top, bottom)
    else:
        _, _, start_x, start_y, end_x, end_y, width, layer, locked = record
        item = pcbnew.PCB_TRACK(board)
        item.SetStart(pcbnew.VECTOR2I(start_x, start_y))
        item.SetEnd(pcbnew.VECTOR2I(end_x, end_y))
        item.SetWidth(width)
        item.SetLayer(layer)
    item.SetNet(net)
    item.SetLocked(locked)
    board.Add(item)


def main() -> None:
    action = sys.argv[1]
    path = sys.argv[2] if len(sys.argv) > 2 else ""
    board_file = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else BOARD_FILE
    board = pcbnew.LoadBoard(str(board_file))
    if action == "lock":
        # Everything on the board before the autorouter runs is construction (jobs of repairs/, plane vias).
        for track in board.GetTracks():
            track.SetLocked(True)
        pcbnew.SaveBoard(str(board_file), board)
        print("locked", board_file)
        return
    if action == "export":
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
        text = priority_class(text)
        pathlib.Path(path).write_text(text, encoding="utf-8")
        print("exported", path, flush=True)
        # The board object lost zones through Remove(); its destructor crashes, so leave without it.
        os._exit(0)
    if action == "import":
        # The session replaces every track and leaves out the router's fixed wires, so the copper laid by
        # construction is recorded first and put back where the session does not carry it.
        constructed = [copper_record(track) for track in board.GetTracks() if is_constructed(track)]
        if not pcbnew.ImportSpecctraSES(board, path):
            raise SystemExit("SES import failed")
        present = {copper_record(track)[:-1] for track in board.GetTracks()}
        restored = [record for record in constructed if record[:-1] not in present]
        for record in restored:
            add_copper(board, record)
        print(f"{len(restored)} constructed tracks and vias restored", flush=True)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(board_file), board)
    print("saved", board_file)


if __name__ == "__main__":
    main()
