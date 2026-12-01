"""Lays out the silkscreen of the routed board for JLCPCB.

Run with KiCad's Python after finish.py:  "<KiCad 9>/bin/python.exe" silkscreen.py

- Footprint silkscreen that touches a solder-mask opening or lies within 0.3 mm of the board edge
  moves to the fabrication layer, where it still shows in the assembly drawings.
- Each reference designator takes the first free place around its part (above, below, left, right,
  then rotated), 1.0 mm high; where no place is free it is hidden on the silkscreen. The assembly
  drawings of release.py print every designator.
- A filled dot marks pin 1 of every diode, transistor and IC.
- Board texts: name, revision, serial-number field, date-code field (WWYY) and order-number field
  (JLCJLCJLCJLC).
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

TEXT_HEIGHT = 1.0  # JLCPCB minimum legend text height
TEXT_THICKNESS = 0.15
SILK_TO_MASK = 0.2  # JLCPCB 0.15 mm, plus room for the Altium stroke font, which reaches below its anchor
SILK_TO_SILK = 0.1
SILK_TO_EDGE = 0.3
MASK_EXPANSION = 0.05
CELL_LABEL = "CELL + 1  2 -"  # board.py label at J3; the silkscreen keeps the "+" at pin 1
PIN_LEGENDS = {"1:3V3 2:EN 3:GND", "4:IO0 5:TX 6:RX"}  # Tag-Connect pin-out; the silkscreen keeps the pin-1 mark


def mm(value):
    return pcbnew.ToMM(value)


def box_mm(item_box):
    return (mm(item_box.GetLeft()), mm(item_box.GetTop()), mm(item_box.GetRight()), mm(item_box.GetBottom()))


def grow(box, amount):
    return (box[0] - amount, box[1] - amount, box[2] + amount, box[3] + amount)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class Silkscreen:
    def __init__(self, board):
        self.board = board
        outline = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(outline)
        self.outline = outline
        self.mask = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
        for footprint in board.GetFootprints():
            for pad in footprint.Pads():
                for silk, copper in ((pcbnew.F_SilkS, pcbnew.F_Cu), (pcbnew.B_SilkS, pcbnew.B_Cu)):
                    if pad.IsOnLayer(copper) or pad.HasHole():
                        mask_layer = pcbnew.F_Mask if silk == pcbnew.F_SilkS else pcbnew.B_Mask
                        expansion = max(MASK_EXPANSION, mm(pad.GetSolderMaskExpansion(mask_layer)))
                        self.mask[silk].append(grow(box_mm(pad.GetBoundingBox()), expansion + SILK_TO_MASK))
        self.placed = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}

    def near_edge(self, box):
        """True if any corner or edge midpoint of the box lies outside the outline shrunk by SILK_TO_EDGE."""
        x0, y0, x1, y1 = box
        points = [(x0, y0), (x1, y0), (x0, y1), (x1, y1), ((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1), (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)]
        for x, y in points:
            point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            if not self.outline.Contains(point):
                return True
            if self.outline.COutline(0).SquaredDistance(point, True) < pcbnew.FromMM(SILK_TO_EDGE) ** 2:
                return True
        return False

    def touches_mask(self, layer, box):
        return any(overlaps(box, other) for other in self.mask[layer])

    def free(self, layer, box):
        return (not self.touches_mask(layer, box) and not self.near_edge(box)
                and not any(overlaps(grow(box, SILK_TO_SILK), other) for other in self.placed[layer]))

    def claim(self, layer, box):
        self.placed[layer].append(box)


def nudge(silk, item, layer, reach=5.0):
    """Moves a text to the nearest free place within reach of where it stands, upright or turned by
    90 degrees; True if one was found. A text without a free place stays and is still reserved."""
    origin = item.GetPosition()
    angle = item.GetTextAngleDegrees()
    steps = [0.0] + [0.2 * k for k in range(1, int(reach / 0.2) + 1)]
    for turn in (angle, angle + 90):
        item.SetTextAngleDegrees(turn)
        for distance in steps:
            for dx, dy in ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
                if distance == 0 and (dx, dy) != (0, 0) or distance > 0 and (dx, dy) == (0, 0):
                    continue
                item.SetPosition(pcbnew.VECTOR2I(origin.x + pcbnew.FromMM(dx * distance), origin.y + pcbnew.FromMM(dy * distance)))
                box = text_box(item)
                if silk.free(layer, box):
                    silk.claim(layer, box)
                    return True
    item.SetTextAngleDegrees(angle)
    item.SetPosition(origin)
    silk.claim(layer, text_box(item))
    return False


def text_box(text):
    """Box of a text that also holds the same text in Altium's stroke font, whose characters each take
    one text height along the line and whose strokes reach 0.19 of the height beyond the glyph cell."""
    left, top, right, bottom = box_mm(text.GetBoundingBox())
    height = mm(text.GetTextSize().y)
    length = (len(text.GetText()) + 0.04) * height
    across = 1.38 * height
    half_x, half_y = (length / 2, across / 2) if int(round(text.GetTextAngleDegrees())) % 180 == 0 else (across / 2, length / 2)
    centre_x, centre_y = (left + right) / 2, (top + bottom) / 2
    return min(left, centre_x - half_x), min(top, centre_y - half_y), max(right, centre_x + half_x), max(bottom, centre_y + half_y)


def footprint_graphics(silk, footprint):
    """Moves footprint silkscreen that touches a mask opening or the edge zone to the fabrication layer;
    marks such as the anode "+" first try a free place nearby."""
    moved = 0
    for item in footprint.GraphicalItems():
        layer = item.GetLayer()
        if layer not in (pcbnew.F_SilkS, pcbnew.B_SilkS) or is_pin_one_dot(item):
            continue
        box = box_mm(item.GetBoundingBox())
        if item.GetClass() == "PCB_TEXT":
            item.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(TEXT_HEIGHT), pcbnew.FromMM(TEXT_HEIGHT)))
            item.SetTextThickness(pcbnew.FromMM(TEXT_THICKNESS))
            if not nudge(silk, item, layer):
                item.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
                moved += 1
            continue
        if silk.touches_mask(layer, box) or silk.near_edge(box):
            item.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
            moved += 1
        else:
            silk.claim(layer, box)
    return moved


def place_reference(silk, footprint):
    text = footprint.Reference()
    layer = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
    text.SetLayer(layer)
    text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(TEXT_HEIGHT), pcbnew.FromMM(TEXT_HEIGHT)))
    text.SetTextThickness(pcbnew.FromMM(TEXT_THICKNESS))
    text.SetKeepUpright(True)
    body = box_mm(footprint.GetBoundingBox(False, False))
    centre = ((body[0] + body[2]) / 2, (body[1] + body[3]) / 2)
    gap = 0.15 + TEXT_HEIGHT / 2
    candidates = []
    for angle in (0, 90):
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
            for extra in (0.0, 0.6, 1.2):
                x = centre[0] + dx * ((body[2] - body[0]) / 2 + gap + extra)
                y = centre[1] + dy * ((body[3] - body[1]) / 2 + gap + extra)
                candidates.append((angle, x, y))
    for angle, x, y in candidates:
        text.SetTextAngleDegrees(angle)
        text.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        box = text_box(text)
        if silk.free(layer, box):
            text.SetVisible(True)
            silk.claim(layer, box)
            return True
    text.SetVisible(False)
    return False


def board_texts(silk, board):
    """Re-sizes the board texts from board.py and adds the date-code and order-number fields."""
    wanted = {
        "WWYY": (61.0, 1.9, TEXT_HEIGHT),
        "JLCJLCJLCJLC": (70.0, 1.6, TEXT_HEIGHT),
    }
    existing = set()
    for drawing in board.GetDrawings():
        if drawing.GetClass() != "PCB_TEXT":
            continue
        existing.add(drawing.GetText())
        size = max(TEXT_HEIGHT, mm(drawing.GetTextHeight()))
        drawing.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        drawing.SetTextThickness(pcbnew.FromMM(max(TEXT_THICKNESS, size * 0.15)))
    for text, (u, v, size) in wanted.items():
        if text in existing:
            continue
        board_builder.silkscreen_text(board, text, u, v, size)
    programming = board.FindFootprintByReference("J4")
    if programming is not None and "1" not in existing:
        pad = next(pad for pad in programming.Pads() if pad.GetNumber() == "1")
        board_builder.silkscreen_text(board, "1", mm(pad.GetPosition().x) - board_builder.ORIGIN_X - 1.2,
                                      board_builder.ORIGIN_Y - mm(pad.GetPosition().y), TEXT_HEIGHT)
    cell = board.FindFootprintByReference("J3")
    for drawing in board.GetDrawings():
        if drawing.GetClass() != "PCB_TEXT":
            continue
        if drawing.GetText() in wanted:
            u, v, _size = wanted[drawing.GetText()]
            drawing.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(board_builder.ORIGIN_X + u), pcbnew.FromMM(board_builder.ORIGIN_Y - v)))
        elif drawing.GetText() in PIN_LEGENDS:
            drawing.SetLayer(pcbnew.F_Fab)
        elif drawing.GetText() in (CELL_LABEL, "+") and drawing.GetLayer() == pcbnew.B_SilkS and cell is not None:
            pad = next(pad for pad in cell.Pads() if pad.GetNumber() == "1")
            drawing.SetText("+")
            drawing.SetTextAngleDegrees(0)
            drawing.SetPosition(pad.GetPosition())
    for drawing in board.GetDrawings():
        layer = drawing.GetLayer()
        if layer not in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            continue
        if drawing.GetClass() == "PCB_TEXT":
            if not nudge(silk, drawing, layer):
                print(f"no free place for the board text {drawing.GetText()!r}")
        else:
            silk.claim(layer, box_mm(drawing.GetBoundingBox()))


PIN_ONE_RADIUS = 0.1  # filled dot, 0.35 mm across with the 0.15 mm line


def is_pin_one_dot(item):
    return (item.GetClass() == "PCB_SHAPE" and item.GetShape() == pcbnew.SHAPE_T_CIRCLE and item.IsFilled()
            and abs(mm(item.GetRadius()) - PIN_ONE_RADIUS) < 0.001)


def pin_one_marks(silk, board):
    """A filled dot next to pin 1 of every diode, transistor and IC (the module has its own outline),
    in the first free place outside the part; it is part of the footprint and moves with it."""
    unmarked = []
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if reference[:1] not in ("D", "Q", "U") or reference == "U1":
            continue
        pad = next((pad for pad in footprint.Pads() if pad.GetNumber() == "1"), None)
        if pad is None:
            continue
        layer = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
        dot = next((item for item in footprint.GraphicalItems() if is_pin_one_dot(item)), None)
        if dot is None:
            dot = pcbnew.PCB_SHAPE(footprint, pcbnew.SHAPE_T_CIRCLE)
            dot.SetFilled(True)
            dot.SetWidth(pcbnew.FromMM(TEXT_THICKNESS))
            footprint.Add(dot)
        pad_box = box_mm(pad.GetBoundingBox())
        body = box_mm(footprint.GetBoundingBox(False, False))
        pad_centre = ((pad_box[0] + pad_box[2]) / 2, (pad_box[1] + pad_box[3]) / 2)
        outward = (pad_centre[0] - (body[0] + body[2]) / 2, pad_centre[1] - (body[1] + body[3]) / 2)
        directions = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
        directions.sort(key=lambda direction: -(direction[0] * outward[0] + direction[1] * outward[1]))
        placed = False
        for gap in (0.35, 0.5, 0.7, 0.9):
            for dx, dy in directions:
                x = pad_centre[0] + dx * ((pad_box[2] - pad_box[0]) / 2 + gap)
                y = pad_centre[1] + dy * ((pad_box[3] - pad_box[1]) / 2 + gap)
                reach = PIN_ONE_RADIUS + TEXT_THICKNESS / 2
                box = (x - reach, y - reach, x + reach, y + reach)
                if silk.free(layer, box):
                    dot.SetLayer(layer)
                    dot.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
                    dot.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x + PIN_ONE_RADIUS), pcbnew.FromMM(y)))
                    silk.claim(layer, box)
                    placed = True
                    break
            if placed:
                break
        if not placed:
            dot.SetLayer(pcbnew.B_Fab if footprint.IsFlipped() else pcbnew.F_Fab)
            dot.SetStart(pad.GetPosition())
            dot.SetEnd(pad.GetPosition() + pcbnew.VECTOR2I(pcbnew.FromMM(PIN_ONE_RADIUS), 0))
            unmarked.append(reference)
    return unmarked


def main():
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    silk = Silkscreen(board)
    moved = sum(footprint_graphics(silk, footprint) for footprint in board.GetFootprints())
    unmarked = pin_one_marks(silk, board)
    if unmarked:
        print("no free place for a pin-1 mark at " + " ".join(sorted(unmarked)))
    board_texts(silk, board)
    footprints = sorted(board.GetFootprints(), key=lambda footprint: -(box_mm(footprint.GetBoundingBox(False, False))[2]
                                                                       - box_mm(footprint.GetBoundingBox(False, False))[0]))
    hidden = []
    for footprint in footprints:
        reference = footprint.GetReference()
        if reference.startswith(("H", "FID")) and reference[-1].isdigit() and footprint.GetAttributes() & pcbnew.FP_BOARD_ONLY:
            footprint.Reference().SetVisible(False)
            continue
        if not place_reference(silk, footprint):
            hidden.append(reference)
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{moved} footprint silkscreen items moved to the fabrication layer; "
          f"{len(hidden)} references hidden on the silkscreen: {' '.join(sorted(hidden))}")


if __name__ == "__main__":
    main()
