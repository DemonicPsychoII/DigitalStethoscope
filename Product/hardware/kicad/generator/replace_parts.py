"""Brings the routed board in line with design.py for parts that were added, removed or changed.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" replace_parts.py [--refresh] <reference> [<reference> ...]
For each reference the script compares the board with design.py. A part missing on the board is
placed from the project library. A part no longer in design.py is removed. A part with a different
footprint, or every listed part with --refresh after its library footprint changed, is replaced by
a new one from the project library with the nets, fields and sheet path of design.py. A part with a
different position or orientation is moved, and its pads take the nets of design.py. Footprints are
deleted in the file text, because pcbnew's BOARD.Remove() breaks the SWIG type table of KiCad 9's
Python. Tracks that ended on old pads stay and are rerouted afterwards with repair_routes.py.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import design  # noqa: E402


def footprint_block_span(text: str, uuid: str) -> tuple[int, int]:
    """Start and end of the top-level footprint block whose own uuid is the given one."""
    position = 0
    while True:
        start = text.find("\n\t(footprint ", position)
        if start < 0:
            raise SystemExit(f"footprint {uuid} not found")
        depth = 0
        index = start + 1
        while True:
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        block = text[start:index + 1]
        header = block.split("\n\t\t(property", 1)[0]
        if f'(uuid "{uuid}")' in header:
            return start, index + 1
        position = index + 1


def place(board, item):
    footprint = board_builder.load_footprint(item.footprint)
    footprint.SetReference(item.reference)
    footprint.SetValue(item.value)
    u, v, rotation = (tuple(item.place) + (0.0,))[:3]
    footprint.SetPosition(board_builder.point(u, v))
    footprint.SetOrientationDegrees(rotation)
    board.Add(footprint)
    footprint.SetPath(pcbnew.KIID_PATH(f"/{board_builder.identifiers.sheet(item.sheet)}/{board_builder.identifiers.symbol(item.reference)}"))
    footprint.SetSheetname(item.sheet)
    footprint.SetSheetfile(board_builder.SHEET_FILES[item.sheet])
    for name, value in (("LCSC", item.lcsc), ("MPN", item.manufacturer_part), ("Manufacturer", item.manufacturer)):
        board_builder.set_field(footprint, name, value)
    board_builder.apply_assembly(footprint, item)
    set_nets(board, footprint, item)
    reference = footprint.Reference()
    reference.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.0), pcbnew.FromMM(1.0)))
    reference.SetTextThickness(pcbnew.FromMM(0.15))
    return footprint


def set_nets(board, footprint, item):
    for pad in footprint.Pads():
        net = item.pins.get(pad.GetNumber())
        if net:
            pad.SetNet(board_builder.net_item(board, net))
        elif pad.GetNumber() in item.pins:
            pad.SetNetCode(0)


def main():
    arguments = sys.argv[1:]
    refresh = "--refresh" in arguments
    references = [argument for argument in arguments if argument != "--refresh"]
    parts = {item.reference: item for item in design.PARTS}
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    deleted = []
    for reference in references:
        footprint = board.FindFootprintByReference(reference)
        if reference not in parts:
            if footprint is not None:
                deleted.append(footprint.m_Uuid.AsString())
                print(f"{reference}: removed")
            continue
        item = parts[reference]
        if footprint is None:
            place(board, item)
            print(f"{reference}: placed {item.footprint}")
            continue
        name = footprint.GetFPID().GetLibItemName().wx_str()
        if name != item.footprint or refresh:
            deleted.append(footprint.m_Uuid.AsString())
            place(board, item)
            print(f"{reference}: {name} replaced by {item.footprint}")
            continue
        u, v, rotation = (tuple(item.place) + (0.0,))[:3]
        # A bottom-side part is placed by its courtyard centre after the flip (board.py); it keeps its place here.
        if not item.bottom:
            footprint.SetPosition(board_builder.point(u, v))
            footprint.SetOrientationDegrees(rotation)
        footprint.SetValue(item.value)
        for name, value in (("LCSC", item.lcsc), ("MPN", item.manufacturer_part), ("Manufacturer", item.manufacturer)):
            board_builder.set_field(footprint, name, value)
        board_builder.apply_assembly(footprint, item)
        set_nets(board, footprint, item)
        print(f"{reference}: placed at {u}, {v}, {rotation}°, nets and assembly class from design.py")
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    del board
    text = board_builder.BOARD_FILE.read_text(encoding="utf-8")
    for uuid in deleted:
        start, end = footprint_block_span(text, uuid)
        text = text[:start] + text[end:]
    board_builder.BOARD_FILE.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
