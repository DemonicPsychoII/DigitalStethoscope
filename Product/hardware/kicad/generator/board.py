"""Builds DigitalStethoscope.kicad_pcb: outline, footprints, nets, keep-outs, planes and silkscreen.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" board.py
Routing is added afterwards by route.py.
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import design  # noqa: E402
import identifiers  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
NAME = "DigitalStethoscope"
BOARD_FILE = PROJECT / f"{NAME}.kicad_pcb"
PRETTY = str(PROJECT / f"{NAME}.pretty")
ORIGIN_X, ORIGIN_Y = 100.0, 100.0

SHEET_FILES = {name: f"{name}.kicad_sch" for name in design.SHEETS}


def point(u: float, v: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(millimetres(ORIGIN_X + u), millimetres(ORIGIN_Y - v))


def millimetres(value: float) -> int:
    """Nanometres, rounded: pcbnew.FromMM cuts off the fraction, which puts 77.9835 mm at 77983499 nm."""
    return int(round(value * 1_000_000))


def add_line(board, start, end, layer=pcbnew.Edge_Cuts, width=0.1):
    shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
    shape.SetStart(point(*start))
    shape.SetEnd(point(*end))
    shape.SetLayer(layer)
    shape.SetWidth(millimetres(width))
    board.Add(shape)


def add_arc(board, start, middle, end, layer=pcbnew.Edge_Cuts, width=0.1):
    shape = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
    shape.SetArcGeometry(point(*start), point(*middle), point(*end))
    shape.SetLayer(layer)
    shape.SetWidth(millimetres(width))
    board.Add(shape)


def corner_middle(centre, radius, angle_degrees):
    angle = math.radians(angle_degrees)
    return (centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle))


def outline(board):
    length, width = design.BOARD_LENGTH, design.BOARD_WIDTH
    rear, front = 5.0, 2.0
    notch_u_min, notch_u_max, notch_v_min, notch_v_max = design.LIGHT_PIPE_NOTCH
    add_line(board, (rear, 0), (length - front, 0))
    add_arc(board, (length - front, 0), corner_middle((length - front, front), front, -45), (length, front))
    add_line(board, (length, front), (length, width - front))
    add_arc(board, (length, width - front), corner_middle((length - front, width - front), front, 45), (length - front, width))
    add_line(board, (length - front, width), (rear, width))
    add_arc(board, (rear, width), corner_middle((rear, width - rear), rear, 135), (0, width - rear))
    add_line(board, (0, width - rear), (0, notch_v_max))
    add_line(board, (0, notch_v_max), (notch_u_max, notch_v_max))
    add_line(board, (notch_u_max, notch_v_max), (notch_u_max, notch_v_min))
    add_line(board, (notch_u_max, notch_v_min), (0, notch_v_min))
    add_line(board, (0, notch_v_min), (0, rear))
    add_arc(board, (0, rear), corner_middle((rear, rear), rear, 225), (rear, 0))


def net_item(board, name: str):
    net = board.FindNet(name)
    if net is None:
        net = pcbnew.NETINFO_ITEM(board, name)
        board.Add(net)
    return net


def set_field(footprint, name, value, visible=False):
    footprint.SetField(name, value)
    field = footprint.GetFieldByName(name)
    if field is not None:
        field.SetVisible(visible)
        field.SetLayer(pcbnew.F_Fab)


def load_footprint(name: str):
    footprint = pcbnew.FootprintLoad(PRETTY, name)
    if footprint is None:
        raise SystemExit(f"footprint {name} missing in {PRETTY}")
    footprint.SetFPID(pcbnew.LIB_ID(NAME, name))
    return footprint


def apply_assembly(footprint, item):
    """Assembly field and the BOM, placement and do-not-populate attributes of the assembly class."""
    set_field(footprint, "Assembly", item.assembly)
    attributes = footprint.GetAttributes() & ~(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_DNP)
    if item.assembly == design.NONE:
        attributes |= pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES
    if item.assembly in (design.DNP, design.HAND):
        if item.assembly == design.DNP:
            attributes |= pcbnew.FP_DNP | pcbnew.FP_EXCLUDE_FROM_POS_FILES
        # The stencil carries no paste for a part that JLCPCB does not place: a part soldered by hand later
        # goes onto bare pads more easily than onto reflowed solder. A footprint refresh restores the paste.
        for pad in footprint.Pads():
            layers = pad.GetLayerSet()
            layers.RemoveLayer(pcbnew.F_Paste)
            layers.RemoveLayer(pcbnew.B_Paste)
            pad.SetLayerSet(layers)
    footprint.SetAttributes(attributes)


def place_parts(board):
    for item in design.PARTS:
        place_part(board, item)


def place_part(board, item):
    """Loads, places and connects the footprint of one part of design.py."""
    footprint = load_footprint(item.footprint)
    footprint.SetReference(item.reference)
    footprint.SetValue(item.value)
    u, v, rotation = (tuple(item.place) + (0.0,))[:3]
    footprint.SetPosition(point(u, v))
    footprint.SetOrientationDegrees(rotation)
    board.Add(footprint)
    if item.bottom:
        footprint.Flip(footprint.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        courtyard = footprint.GetCourtyard(pcbnew.B_CrtYd).BBox()
        centre = courtyard.GetCenter()
        target = point(u, v)
        footprint.Move(pcbnew.VECTOR2I(target.x - centre.x, target.y - centre.y))
    sheet_uuid = identifiers.sheet(item.sheet)
    footprint.SetPath(pcbnew.KIID_PATH(f"/{sheet_uuid}/{identifiers.symbol(item.reference)}"))
    footprint.SetSheetname(item.sheet)
    footprint.SetSheetfile(SHEET_FILES[item.sheet])
    set_field(footprint, "LCSC", item.lcsc)
    set_field(footprint, "MPN", item.manufacturer_part)
    set_field(footprint, "Manufacturer", item.manufacturer)
    apply_assembly(footprint, item)
    for pad in footprint.Pads():
        number = pad.GetNumber()
        if number == "":
            continue
        if number not in item.pins:
            raise SystemExit(f"{item.reference}: pad {number} has no entry in design.py")
        net = item.pins[number]
        if net:
            pad.SetNet(net_item(board, net))
    reference = footprint.Reference()
    reference.SetTextSize(pcbnew.VECTOR2I(millimetres(0.8), millimetres(0.8)))
    reference.SetTextThickness(millimetres(0.12))


def board_only(board, reference, footprint_name, u, v, value):
    footprint = load_footprint(footprint_name)
    footprint.SetReference(reference)
    footprint.SetValue(value)
    footprint.SetPosition(point(u, v))
    footprint.SetAttributes(footprint.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    reference_text = footprint.Reference()
    reference_text.SetVisible(False)
    board.Add(footprint)


def polygon(points):
    chain = pcbnew.SHAPE_LINE_CHAIN()
    for u, v in points:
        chain.Append(point(u, v))
    chain.SetClosed(True)
    return chain


def circle_points(centre, radius, segments=48):
    return [(centre[0] + radius * math.cos(2 * math.pi * index / segments),
             centre[1] + radius * math.sin(2 * math.pi * index / segments)) for index in range(segments)]


def rule_area(board, name, points, layers, tracks=True, vias=True, pads=False, footprints=True, pour=True):
    zone = pcbnew.ZONE(board)
    zone.SetIsRuleArea(True)
    zone.SetZoneName(name)
    layer_set = pcbnew.LSET()
    for layer in layers:
        layer_set.AddLayer(layer)
    zone.SetLayerSet(layer_set)
    zone.Outline().AddOutline(polygon(points))
    zone.SetDoNotAllowTracks(tracks)
    zone.SetDoNotAllowVias(vias)
    zone.SetDoNotAllowPads(pads)
    zone.SetDoNotAllowFootprints(footprints)
    zone.SetDoNotAllowCopperPour(pour)
    board.Add(zone)


# Copper layers: L1 F.Cu, L2 In1.Cu, L3 In2.Cu, L4 In3.Cu, L5 In4.Cu, L6 B.Cu.
ALL_COPPER = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu]
GROUND_LAYERS = [pcbnew.In1_Cu, pcbnew.In3_Cu]
SIGNAL_INNER_LAYER = pcbnew.In2_Cu
POWER_LAYER = pcbnew.In4_Cu
SIGNAL_LAYERS = [pcbnew.F_Cu, SIGNAL_INNER_LAYER, pcbnew.B_Cu]


def supply_planes(board):
    """In4 (L5), the power layer: VSYS over the charger and the converter, 3V3 everywhere else."""
    u0, v0 = design.VSYS_PLANE[0]
    u1 = design.VSYS_PLANE[2][0]
    edge_u, edge_v = design.BOARD_LENGTH + 1, design.BOARD_WIDTH + 1
    copper_zone(board, "VSYS", POWER_LAYER, outline=design.VSYS_PLANE)
    copper_zone(board, "3V3", POWER_LAYER, outline=[(-1, -1), (edge_u, -1), (edge_u, edge_v), (u1, edge_v), (u1, v0),
                                                       (u0, v0), (u0, edge_v), (-1, edge_v)])


def inner_signal_keepouts(board):
    """In2 (L3) runs no track under the converter's switch node, the microphone or the DAC's headphone outputs."""
    for index, (u0, v0, u1, v1) in enumerate(design.INNER_SIGNAL_KEEPOUTS, start=1):
        rule_area(board, f"In2 without tracks {index}", [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], [SIGNAL_INNER_LAYER],
                  tracks=True, vias=False, footprints=False, pour=False)


def copper_zone(board, net_name, layer, priority=0, outline=None):
    zone = pcbnew.ZONE(board)
    zone.SetLayer(layer)
    zone.SetNet(net_item(board, net_name))
    if outline is None:
        outline = [(-1, -1), (design.BOARD_LENGTH + 1, -1), (design.BOARD_LENGTH + 1, design.BOARD_WIDTH + 1), (-1, design.BOARD_WIDTH + 1)]
    zone.Outline().AddOutline(polygon(outline))
    zone.SetAssignedPriority(priority)
    zone.SetLocalClearance(millimetres(0.25))
    zone.SetMinThickness(millimetres(0.2))
    zone.SetThermalReliefGap(millimetres(0.25))
    zone.SetThermalReliefSpokeWidth(millimetres(0.4))
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(zone)
    return zone


def keepouts(board):
    all_copper = ALL_COPPER
    radius = design.BOSS_KEEPOUT_DIAMETER / 2
    for reference, centre in design.MOUNTING_HOLES.items():
        if reference in design.INSULATED_HOLES:
            # Insulation path from the chestpiece: no copper on any layer, pads included. The polygon
            # circumscribes the circle, so that no copper reaches inside the keep-out diameter.
            keepout = design.INSULATION_KEEPOUT_DIAMETER / 2
            rule_area(board, f"insulation {reference}", circle_points(centre, keepout / math.cos(math.pi / 180), 180),
                      all_copper, footprints=False)
        else:
            rule_area(board, f"boss {reference}", circle_points(centre, radius), [pcbnew.F_Cu, pcbnew.B_Cu], footprints=False)
    rule_area(board, "battery cover boss", circle_points(design.BATTERY_COVER_BOSS, radius), [pcbnew.B_Cu])
    rule_area(board, "adapter seal land", circle_points(design.ACOUSTIC_HOLE, design.SEAL_LAND_DIAMETER / 2),
              [pcbnew.B_Cu], tracks=True, vias=True, footprints=True, pour=False)
    for item in design.PARTS:
        if item.footprint == "FC-135_3215":
            # Epson FC-135: no circuit pattern on the top layer between the two pads.
            u, v = item.place[0], item.place[1]
            rule_area(board, f"crystal {item.reference}", [(u - 0.75, v - 0.9), (u + 0.75, v - 0.9), (u + 0.75, v + 0.9), (u - 0.75, v + 0.9)],
                      [pcbnew.F_Cu], footprints=False)
    for reference, centre in design.FIDUCIALS.items():
        # The camera of the assembly line needs a copper-free field around the fiducial's 2 mm mask opening.
        rule_area(board, f"fiducial {reference}", circle_points(centre, design.FIDUCIAL_CLEAR_DIAMETER / 2),
                  [pcbnew.F_Cu], footprints=False)
    inner_signal_keepouts(board)
    for index, (u0, v0, u1, v1) in enumerate(design.DISPLAY_PART_FREE, start=1):
        rule_area(board, f"display part-free {index}", [(u0, v0), (u1, v0), (u1, v1), (u0, v1)],
                  [pcbnew.F_Cu], tracks=False, vias=False, footprints=True, pour=False)
    for index, centre in enumerate(design.DISPLAY_FOOT_PADS, start=1):
        # The display screws touch the module's standoffs: no copper on any layer within the screw head's
        # reach.
        keepout = design.DISPLAY_SCREW_COPPER_KEEPOUT / 2
        rule_area(board, f"display screw {index}", circle_points(centre, keepout / math.cos(math.pi / 48)),
                  all_copper, footprints=False)
    for index, centre in enumerate(design.DISPLAY_FOOT_PADS, start=1):
        # The TPU feet of the display posts stand here: no part and no test point.
        # Part-free around the display spacer; board_checks.py enforces it, because the screw hole itself
        # is a footprint inside the circle.
        rule_area(board, f"display spacer {index}", circle_points(centre, design.DISPLAY_FOOT_PAD_DIAMETER / 2),
                  [pcbnew.F_Cu], tracks=False, vias=False, footprints=False, pour=False)
    u_min, u_max = design.CELL_BAY_RULE_START, design.CELL_BAY[1]
    top = design.BOARD_WIDTH + 1
    # The cell swelling space keeps parts off the bottom, except the window of the TMP390 under the cell.
    w_u0, w_v0, w_u1, w_v1 = design.CELL_BAY_SENSOR_WINDOW
    for name, (u0, v0, u1, v1) in (("cell swelling space", (u_min, -1, w_u0, top)),
                                   ("cell swelling space front", (w_u1, -1, u_max, top)),
                                   ("cell swelling space below sensor", (w_u0, -1, w_u1, w_v0)),
                                   ("cell swelling space above sensor", (w_u0, w_v1, w_u1, top))):
        rule_area(board, name, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)],
                  [pcbnew.B_Cu], tracks=False, vias=False, footprints=True, pour=False)


def silkscreen_text(board, text, u, v, size=1.0, layer=pcbnew.F_SilkS, rotation=0.0, bold=False):
    item = pcbnew.PCB_TEXT(board)
    item.SetText(text)
    item.SetPosition(point(u, v))
    item.SetLayer(layer)
    item.SetTextSize(pcbnew.VECTOR2I(millimetres(size), millimetres(size)))
    item.SetTextThickness(millimetres(size * (0.2 if bold else 0.15)))
    item.SetTextAngleDegrees(rotation)
    item.SetMirrored(layer == pcbnew.B_SilkS)
    board.Add(item)
    return item


def silkscreen(board):
    for text, u, v, size, bold, _near, side in design.SILKSCREEN_LABELS:
        silkscreen_text(board, text, u, v, size, pcbnew.B_SilkS if side == design.BOTTOM_SIDE else pcbnew.F_SilkS, bold=bold)
    u0, v0, u1, v1 = design.SERIAL_NUMBER_BOX
    for start, end in (((u0, v0), (u1, v0)), ((u1, v0), (u1, v1)), ((u1, v1), (u0, v1)), ((u0, v1), (u0, v0))):
        add_line(board, start, end, pcbnew.F_SilkS, 0.12)
    silkscreen_text(board, "1:3V3 2:EN 3:GND", 106.0, 1.0, 0.6)
    silkscreen_text(board, "4:IO0 5:TX 6:RX", 106.0, 6.8, 0.6)
    silkscreen_text(board, "CELL + 1  2 -", 4.2, 14.1, 0.7, layer=pcbnew.B_SilkS, rotation=90)


def design_rules(board):
    settings = board.GetDesignSettings()
    settings.SetCopperLayerCount(6)
    board.SetCopperLayerCount(6)
    settings.SetBoardThickness(millimetres(1.6))
    settings.m_TrackMinWidth = millimetres(0.15)
    settings.m_MinClearance = millimetres(0.15)
    settings.m_ViasMinSize = millimetres(0.5)
    settings.m_MinThroughDrill = millimetres(0.3)
    settings.m_ViasMinAnnularWidth = millimetres(0.13)
    settings.m_CopperEdgeClearance = millimetres(0.3)
    settings.m_HoleToHoleMin = millimetres(0.25)
    settings.m_HoleClearance = millimetres(0.2)
    settings.m_SilkClearance = millimetres(0.0)
    settings.m_MinSilkTextHeight = millimetres(1.0)  # JLCPCB minimum legend text height
    settings.SetAuxOrigin(point(0, 0))
    settings.SetGridOrigin(point(0, 0))


# JLCPCB's 6-layer build without a stack-up requirement, 1.6 mm, 1 oz outer and 0.5 oz inner copper;
# thicknesses in mm and dielectric constants from JLCPCB, "Controlled Impedance PCB Parameters and Stackup",
# https://jlcpcb.com/impedance ("No requirement Stackup"). L1 signals, L2 ground, L3 the long signals,
# L4 ground, L5 power, L6 signals: L1 lies 0.099 mm above L2 and L3 0.116 mm above L4; L6 lies 0.099 mm
# under the power layer L5 and carries few, slow signals under a ground pour.
# The solder mask thickness is the coating above a trace, 0.6 mil.
STACKUP = [
    ("F.SilkS", "Top Silk Screen", None, None, None),
    ("F.Paste", "Top Solder Paste", None, None, None),
    ("F.Mask", "Top Solder Mask", 0.01524, None, 3.8),
    ("F.Cu", "copper", 0.035, None, None),
    ("dielectric 1", "prepreg", 0.0994, "3313", 4.1),
    ("In1.Cu", "copper", 0.0152, None, None),
    ("dielectric 2", "core", 0.55, "FR4", 4.6),
    ("In2.Cu", "copper", 0.0152, None, None),
    ("dielectric 3", "prepreg", 0.1164, "2116", 4.16),
    ("In3.Cu", "copper", 0.0152, None, None),
    ("dielectric 4", "core", 0.55, "FR4", 4.6),
    ("In4.Cu", "copper", 0.0152, None, None),
    ("dielectric 5", "prepreg", 0.0994, "3313", 4.1),
    ("B.Cu", "copper", 0.035, None, None),
    ("B.Mask", "Bottom Solder Mask", 0.01524, None, 3.8),
    ("B.Paste", "Bottom Solder Paste", None, None, None),
    ("B.SilkS", "Bottom Silk Screen", None, None, None),
]
COPPER_FINISH = "ENIG"


def stackup_text() -> str:
    lines = ["\t\t(stackup"]
    for layer, kind, thickness, material, permittivity in STACKUP:
        lines.append(f'\t\t\t(layer "{layer}"')
        lines.append(f'\t\t\t\t(type "{kind}")')
        if thickness is not None:
            lines.append(f"\t\t\t\t(thickness {thickness})")
        if material is not None:
            lines.append(f'\t\t\t\t(material "{material}")')
        if permittivity is not None:
            lines.append(f"\t\t\t\t(epsilon_r {permittivity})")
        lines.append("\t\t\t)")
    lines += [f'\t\t\t(copper_finish "{COPPER_FINISH}")', "\t\t\t(dielectric_constraints no)", "\t\t)"]
    return "\n".join(lines) + "\n"


def write_stackup(board_file=None):
    """Writes JLCPCB's default 6-layer stack-up into the setup section of the board file, replacing any other.

    pcbnew's Python binding does not expose the stack-up items, so the block is written as text."""
    board_file = board_file or BOARD_FILE
    text = board_file.read_text(encoding="utf-8")
    start = text.find("\t\t(stackup\n")
    if start >= 0:
        depth = 0
        index = start + 2
        while True:
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        text = text[:start] + stackup_text() + text[index + 2:]
    else:
        anchor = text.index("\t(setup\n") + len("\t(setup\n")
        text = text[:anchor] + stackup_text() + text[anchor:]
    board_file.write_text(text, encoding="utf-8")


NET_CLASSES = {
    "Default": {"track_width": 0.15, "clearance": 0.15, "via_diameter": 0.6, "via_drill": 0.3},
    "Power": {"track_width": 0.25, "clearance": 0.15, "via_diameter": 0.6, "via_drill": 0.3},
    "Supply": {"track_width": 0.5, "clearance": 0.2, "via_diameter": 0.6, "via_drill": 0.3},
    # The module's USB runs at full speed: its 4 to 20 ns edges make the 95 mm pair electrically short, so the
    # pair needs no controlled impedance; route_usb_pair.py lays it 0.2 mm wide with a 0.2 mm gap.
    "USB": {"track_width": 0.2, "clearance": 0.15, "via_diameter": 0.6, "via_drill": 0.3,
            "diff_pair_width": 0.2, "diff_pair_gap": 0.2},
    "Audio": {"track_width": 0.25, "clearance": 0.15, "via_diameter": 0.6, "via_drill": 0.3},
}
NET_CLASS_PATTERNS = {
    # 3V3 runs in its region on In4 (L5); its tracks are the stubs from pads to vias.
    "Power": ["3V3_AUDIO", "3V3_MICROPHONE", "1V8_MICROPHONE", "1V8", "GND", "DISPLAY_SUPPLY", "3V3"],
    "Supply": ["VBUS", "VBAT", "VSYS", "VBAT_PROTECTED", "CELL_POSITIVE", "3V3_CONVERTER", "BUCK_SWITCH_INPUT",
               "BUCK_SWITCH_OUTPUT"],
    "USB": ["USB_DATA_PLUS", "USB_DATA_MINUS", "USB_DATA_PLUS_MODULE", "USB_DATA_MINUS_MODULE"],
    "Audio": ["HEADPHONE_LEFT", "HEADPHONE_RIGHT", "HEADPHONE_LEFT_DRIVER", "HEADPHONE_RIGHT_DRIVER"],
}


def write_project():
    project_file = PROJECT / f"{NAME}.kicad_pro"
    data = json.loads(project_file.read_text(encoding="utf-8")) if project_file.exists() else {}
    template = {
        "bus_width": 12, "clearance": 0.15, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
        "pcb_color": "rgba(0, 0, 0, 0.000)", "priority": 2147483647, "schematic_color": "rgba(0, 0, 0, 0.000)",
        "track_width": 0.2, "via_diameter": 0.6, "via_drill": 0.3, "wire_width": 6,
    }
    classes = []
    for index, (name, values) in enumerate(NET_CLASSES.items()):
        entry = dict(template, name=name, priority=2147483647 if name == "Default" else index)
        entry.update(values)
        classes.append(entry)
    patterns = [{"netclass": name, "pattern": pattern} for name, items in NET_CLASS_PATTERNS.items() for pattern in items]
    data.setdefault("net_settings", {})
    data["net_settings"].update({"classes": classes, "meta": {"version": 4}, "netclass_patterns": patterns,
                                 "netclass_assignments": None})
    data.setdefault("meta", {"filename": f"{NAME}.kicad_pro", "version": 3})
    data.setdefault("sheets", [[identifiers.ROOT, "Root"]] + [[identifiers.sheet(name), title] for name, title in design.SHEETS.items()])
    project_file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (PROJECT / f"{NAME}.kicad_dru").write_text(
        "(version 1)\n"
        "# The 0.4 mm pitch UQFN of U15 leaves 0.1975 mm between its corner pads, below the Supply class clearance.\n"
        "(rule \"Translator pads\"\n"
        "  (condition \"A.Parent == 'U15' && B.Parent == 'U15'\")\n"
        "  (constraint clearance (min 0.15mm)))\n"
        "# The fine-pitch supply pins of the converter U5, the charger U3, the fuel gauge U4 and the USB-C\n"
        "# receptacle J2 leave 0.2 to 0.25 mm between pads; pads, tracks and vias that reach into these courtyards\n"
        "# keep 0.1 mm, above JLCPCB's 0.09 mm (3.5 mil) minimum spacing. Zones keep their own clearance: a pour\n"
        "# spans the whole board and so intersects every courtyard.\n"
        "(rule \"Fine-pitch supply pins\"\n"
        "  (condition \"A.Type != 'Zone' && B.Type != 'Zone' && (A.intersectsCourtyard('U5') || B.intersectsCourtyard('U5') || "
        "A.intersectsCourtyard('U3') || B.intersectsCourtyard('U3') || "
        "A.intersectsCourtyard('U4') || B.intersectsCourtyard('U4') || "
        "A.intersectsCourtyard('J2') || B.intersectsCourtyard('J2'))\")\n"
        "  (constraint clearance (min 0.1mm)))\n", encoding="utf-8")


def main():
    board = pcbnew.BOARD()
    design_rules(board)
    outline(board)
    place_parts(board)
    for reference, (u, v) in design.MOUNTING_HOLES.items():
        board_only(board, reference, "MountingHole_2.7", u, v, "M2.5")
    for index, (u, v) in enumerate(design.DISPLAY_FOOT_PADS, start=6):
        # Display screws, M2 ultra-low-head from the bottom, in plain holes.
        board_only(board, f"H{index}", "MountingHole_2.2", u, v, "M2 low head")
    for reference, (u, v) in design.FIDUCIALS.items():
        board_only(board, reference, "Fiducial_1.0", u, v, "Fiducial")
    keepouts(board)
    for layer in GROUND_LAYERS:
        copper_zone(board, "GND", layer)
    supply_planes(board)
    silkscreen(board)
    board.SetFileName(str(BOARD_FILE))
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    write_stackup()
    write_project()
    print("saved", BOARD_FILE)


if __name__ == "__main__":
    main()
