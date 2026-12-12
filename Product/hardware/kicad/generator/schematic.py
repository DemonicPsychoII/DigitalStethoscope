"""Writes the KiCad schematic from design.py: a root sheet and one sheet per function block.

Every pin gets a short wire and a global label with its net name; unused pins get a no-connect flag.
    python schematic.py
"""

from __future__ import annotations

import copy
import math
import pathlib

import design
import identifiers
import sexp

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
NAME = "DigitalStethoscope"
S = sexp.Symbol
GRID = 2.54
STUB = 2.54
PAPER = {"A3": (420.0, 297.0), "A2": (594.0, 420.0)}


def snap(value: float) -> float:
    return round(value / 1.27) * 1.27


def load_library() -> dict[str, list]:
    tree = sexp.parse((PROJECT / f"{NAME}.kicad_sym").read_text(encoding="utf-8"))
    return {node[1]: node for node in sexp.find_all(tree, "symbol")}


def symbol_pins(node: list) -> list[dict]:
    pins = []

    def walk(item):
        if isinstance(item, list):
            if item and item[0] == "pin":
                at = sexp.find(item, "at")
                length = sexp.find(item, "length")
                number = sexp.find(item, "number")
                name = sexp.find(item, "name")
                hidden = any(child == "hide" for child in item) or (sexp.find(item, "hide") is not None and sexp.find(item, "hide")[1:] == ["yes"])
                pins.append({"number": str(number[1]), "name": str(name[1]) if name else "", "x": float(at[1]), "y": float(at[2]),
                             "angle": float(at[3]) if len(at) > 3 else 0.0, "length": float(length[1]) if length else 2.54, "hidden": hidden})
            else:
                for child in item:
                    walk(child)

    walk(node)
    return pins


def body_box(node: list, pins: list[dict]):
    xs, ys = [], []
    for pin in pins:
        xs.append(pin["x"])
        ys.append(pin["y"])
    if not xs:
        return -2.54, -2.54, 2.54, 2.54
    return min(xs), min(ys), max(xs), max(ys)


def property_node(key, value, x, y, hide=False, angle=0):
    effects = [S("effects"), [S("font"), [S("size"), 1.27, 1.27]]]
    if hide:
        effects.append([S("hide"), S("yes")])
    return [S("property"), key, value, [S("at"), x, y, angle], effects]


def library_entry(node: list, name: str) -> list:
    entry = copy.deepcopy(node)
    entry[1] = f"{NAME}:{name}"
    return entry


def sheet_paths(sheet: str) -> str:
    return f"/{identifiers.ROOT}/{identifiers.sheet(sheet)}"


def make_symbol(item: design.Part, lib_node: list, x: float, y: float, pins: list[dict]) -> list:
    min_x, min_y, max_x, max_y = body_box(lib_node, pins)
    node = [S("symbol"), [S("lib_id"), f"{NAME}:{item.symbol}"], [S("at"), x, y, 0], [S("unit"), 1],
            [S("exclude_from_sim"), S("no")], [S("in_bom"), S("no") if item.assembly == design.NONE else S("yes")],
            [S("on_board"), S("yes")], [S("dnp"), S("yes") if item.assembly == design.DNP else S("no")],
            [S("uuid"), identifiers.symbol(item.reference)]]
    if len(pins) <= 3 and max_x - min_x < 1.0:
        reference = property_node("Reference", item.reference, x + 2.54, y - 1.27)
        value = property_node("Value", item.value, x + 2.54, y + 1.27)
        for field in (reference, value):
            field[4].append([S("justify"), S("left")])
        node.extend([reference, value])
    else:
        node.append(property_node("Reference", item.reference, x, y - max_y - 4.5))
        node.append(property_node("Value", item.value, x, y - max_y - 2.7))
    node.append(property_node("Footprint", f"{NAME}:{item.footprint}", x, y, hide=True))
    node.append(property_node("Datasheet", "", x, y, hide=True))
    node.append(property_node("Description", item.description, x, y, hide=True))
    for key, value in (("LCSC", item.lcsc), ("MPN", item.manufacturer_part), ("Manufacturer", item.manufacturer), ("Assembly", item.assembly)):
        node.append(property_node(key, value, x, y, hide=True))
    for pin in pins:
        node.append([S("pin"), pin["number"], [S("uuid"), identifiers.make("pin", f"{item.reference}.{pin['number']}")]])
    node.append([S("instances"), [S("project"), NAME, [S("path"), sheet_paths(item.sheet), [S("reference"), item.reference], [S("unit"), 1]]]])
    return node


def wire(x1, y1, x2, y2, key):
    return [S("wire"), [S("pts"), [S("xy"), x1, y1], [S("xy"), x2, y2]], [S("stroke"), [S("width"), 0], [S("type"), S("default")]],
            [S("uuid"), identifiers.make("wire", key)]]


def global_label(net, x, y, angle, key):
    justify = {0: "left", 180: "right", 90: "left", 270: "right"}[int(angle) % 360]
    return [S("global_label"), net, [S("shape"), S("passive")], [S("at"), x, y, angle], [S("fields_autoplaced"), S("yes")],
            [S("effects"), [S("font"), [S("size"), 1.27, 1.27]], [S("justify"), S(justify)]],
            [S("uuid"), identifiers.make("label", key)],
            [S("property"), "Intersheetrefs", "${INTERSHEET_REFS}", [S("at"), x, y, 0],
             [S("effects"), [S("font"), [S("size"), 1.27, 1.27]], [S("hide"), S("yes")]]]]


def no_connect(x, y, key):
    return [S("no_connect"), [S("at"), x, y], [S("uuid"), identifiers.make("noconnect", key)]]


def text(content, x, y, size=2.0, key=""):
    return [S("text"), content, [S("exclude_from_sim"), S("no")], [S("at"), x, y, 0],
            [S("effects"), [S("font"), [S("size"), size, size], [S("bold"), S("yes")]], [S("justify"), S("left"), S("bottom")]],
            [S("uuid"), identifiers.make("text", key or content)]]


def label_length(net: str) -> float:
    return 1.27 * 0.75 * len(net) + 3.0


def footprint_size(item, pins, lib_node):
    min_x, min_y, max_x, max_y = body_box(lib_node, pins)
    left = right = up = down = 0.0
    for pin in pins:
        net = item.pins.get(pin["number"])
        extent = STUB + (label_length(net) if net else 1.0)
        outward = (pin["angle"] + 180) % 360
        if outward == 180:
            left = max(left, extent)
        elif outward == 0:
            right = max(right, extent)
        elif outward == 90:
            up = max(up, extent)
        else:
            down = max(down, extent)
    width = (max_x - min_x) + left + right + 6
    height = (max_y - min_y) + up + down + 10
    return width, height, left - min_x, up + max_y


def title_block(title, sheet_number):
    return [S("title_block"), [S("title"), title], [S("date"), ""], [S("rev"), design.REVISION],
            [S("company"), "DigitalStethoscope"], [S("comment"), 1, design.BOARD_NAME]]


def write_sheet(sheet: str, title: str, library: dict[str, list]) -> None:
    items = [item for item in design.PARTS if item.sheet == sheet]
    used = sorted({item.symbol for item in items})
    body = []
    placements = []
    sizes = []
    for item in items:
        lib_node = library[item.symbol]
        pins = symbol_pins(lib_node)
        sizes.append((item, lib_node, pins, footprint_size(item, pins, lib_node)))
    paper = "A3"
    for candidate in ("A3", "A2"):
        paper = candidate
        width_limit = PAPER[candidate][0] - 30
        x, y, row_height = 20.0, 30.0, 0.0
        placements = []
        fits = True
        for item, lib_node, pins, (width, height, offset_x, offset_y) in sizes:
            if x + width > width_limit:
                x = 20.0
                y += row_height
                row_height = 0.0
            placements.append((item, lib_node, pins, snap(x + offset_x), snap(y + offset_y)))
            x += width
            row_height = max(row_height, height)
        if y + row_height < PAPER[candidate][1] - 40:
            break
    for item, lib_node, pins, sx, sy in placements:
        body.append(make_symbol(item, lib_node, sx, sy, pins))
        seen = set()
        for pin in pins:
            px, py = sx + pin["x"], sy - pin["y"]
            if (round(px, 2), round(py, 2)) in seen:
                continue
            seen.add((round(px, 2), round(py, 2)))
            net = item.pins.get(pin["number"])
            key = f"{item.reference}.{pin['number']}"
            if not net:
                body.append(no_connect(px, py, key))
                continue
            outward = (pin["angle"] + 180) % 360
            dx, dy = round(math.cos(math.radians(outward))), -round(math.sin(math.radians(outward)))
            ex, ey = px + dx * STUB, py + dy * STUB
            body.append(wire(px, py, ex, ey, key))
            body.append(global_label(net, ex, ey, outward, key))
    body.insert(0, text(title, 20.0, 20.0, 3.0, key=f"title:{sheet}"))
    lib_symbols = [S("lib_symbols")] + [library_entry(library[name], name) for name in used]
    tree = [S("kicad_sch"), [S("version"), 20250114], [S("generator"), "eeschema"], [S("generator_version"), "9.0"],
            [S("uuid"), identifiers.make("file", sheet)], [S("paper"), paper], title_block(title, 0), lib_symbols] + body
    (PROJECT / f"{sheet}.kicad_sch").write_text(sexp.dump(tree) + "\n", encoding="utf-8")


def write_root() -> None:
    body = []
    x, y = 30.0, 40.0
    for page, (sheet, title) in enumerate(design.SHEETS.items(), start=2):
        width, height = 60.0, 20.0
        body.append([S("sheet"), [S("at"), x, y], [S("size"), width, height], [S("exclude_from_sim"), S("no")],
                     [S("in_bom"), S("yes")], [S("on_board"), S("yes")], [S("dnp"), S("no")], [S("fields_autoplaced"), S("yes")],
                     [S("stroke"), [S("width"), 0.1524], [S("type"), S("solid")]], [S("fill"), [S("color"), 0, 0, 0, 0.0]],
                     [S("uuid"), identifiers.sheet(sheet)],
                     [S("property"), "Sheetname", sheet, [S("at"), x, y - 0.7, 0],
                      [S("effects"), [S("font"), [S("size"), 1.27, 1.27]], [S("justify"), S("left"), S("bottom")]]],
                     [S("property"), "Sheetfile", f"{sheet}.kicad_sch", [S("at"), x, y + height + 0.6, 0],
                      [S("effects"), [S("font"), [S("size"), 1.27, 1.27]], [S("justify"), S("left"), S("top")]]],
                     [S("instances"), [S("project"), NAME, [S("path"), f"/{identifiers.ROOT}", [S("page"), str(page)]]]]])
        body.append(text(title, x + 65.0, y + 11.0, 1.8, key=f"root:{sheet}"))
        y += 32.0
    body.insert(0, text(f"{design.BOARD_NAME}, revision {design.REVISION}", 30.0, 25.0, 3.0, key="root:title"))
    tree = [S("kicad_sch"), [S("version"), 20250114], [S("generator"), "eeschema"], [S("generator_version"), "9.0"],
            [S("uuid"), identifiers.ROOT], [S("paper"), "A4"], title_block(design.BOARD_NAME, 1), [S("lib_symbols")]] + body + [
        [S("sheet_instances"), [S("path"), "/", [S("page"), "1"]]]]
    (PROJECT / f"{NAME}.kicad_sch").write_text(sexp.dump(tree) + "\n", encoding="utf-8")


def main() -> None:
    library = load_library()
    for sheet, title in design.SHEETS.items():
        write_sheet(sheet, title, library)
    write_root()
    print("schematic written")


if __name__ == "__main__":
    main()
