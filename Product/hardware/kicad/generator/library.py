"""Builds the project symbol and footprint library from the LCSC/EasyEDA parts and KiCad's library.

Inputs that live outside the repository (given on the command line):
  --easyeda   folder written by `easyeda2kicad --full --output <folder>/DS` for the LCSC parts
  --kicad     KiCad 9 `share/kicad` folder (symbols and footprints)
  --models    folder with the KiCad STEP models of the standard footprints

Writes DigitalStethoscope.kicad_sym, DigitalStethoscope.pretty/ and 3dmodels/ next to this folder.
The library is committed; this script runs only when a part changes.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil

import sexp

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
LIBRARY_NAME = "DigitalStethoscope"

# Project symbol name: (source, symbol name in source)
SYMBOLS = {
    "ESP32-S3-WROOM-1": ("easyeda", "ESP32-S3-WROOM-1"),
    "T5848": ("easyeda", "MMICT5848-00-012"),
    "SN74AXC4T774": ("easyeda", "SN74AXC4T774RSVR"),
    "TPS7A20": ("easyeda", "TPS7A2018PDBVR"),
    "TCA6416A": ("easyeda", "TCA6416ARTWR"),
    "TPS3420": ("easyeda", "TPS3420DDRYR"),
    "Conn_01x02": ("Connector_Generic", "Conn_01x02"),
    "Conn_01x08": ("Connector_Generic", "Conn_01x08"),
    "SolderJumper_2_Bridged": ("Jumper", "SolderJumper_2_Bridged"),
    "SolderJumper_3_Bridged12": ("Jumper", "SolderJumper_3_Bridged12"),
    "TLV320DAC3100": ("easyeda", "TLV320DAC3100IRHBR"),
    "BQ25185": ("easyeda", "BQ25185DLHR"),
    "TPS63802": ("easyeda", "TPS63802DLAR"),
    "MAX17048": ("easyeda", "MAX17048G+T10"),
    "USB4105-GF-A": ("easyeda", "USB4105-GF-A"),
    "SJ-3524-SMT": ("easyeda", "SJ-3524-SMT-TR"),
    "EC05E1220401": ("easyeda", "EC05E1220401"),
    "JS203011SCQN": ("easyeda", "JS203011SCQN"),
    "LTST-C19HE1WT": ("easyeda", "LTST-C19HE1WT_C458749"),
    "LTST-S270KGKT": ("easyeda", "LTST-S270KGKT"),
    "TS-1187A": ("easyeda", "TS-1187A-B-A-B"),
    "B2B-PH-SM4-TB": ("easyeda", "B2B-PH-SM4-TB"),
    "USBLC6-2SC6": ("easyeda", "USBLC6-2SC6"),
    "TLV75518": ("easyeda", "TLV75518PDBVR"),
    "R": ("Device", "R"),
    "C": ("Device", "C"),
    "L": ("Device", "L"),
    "FerriteBead": ("Device", "FerriteBead"),
    "Thermistor_NTC": ("Device", "Thermistor_NTC"),
    "D_TVS": ("Device", "D_TVS"),
    "AO3400A": ("easyeda", "AO3400A"),
    "AO3401A": ("easyeda", "AO3401A"),
    "BAT54C": ("easyeda", "BAT54C,215"),
    "SRV05-4": ("easyeda", "SRV05-4-P-T7"),
    "TPD1E10B06": ("easyeda", "TPD1E10B06DPYR"),
    "TVS_SMF": ("easyeda", "SMF12A-C123800"),
    "TestPoint": ("Connector", "TestPoint"),
    "MountingHole": ("Mechanical", "MountingHole"),
    "Conn_02x03": ("Connector_Generic", "Conn_02x03_Odd_Even"),
    "Crystal": ("Device", "Crystal"),
    "TMP390": ("easyeda", "TMP390A2DRLR"),
    "MMBT3904": ("Transistor_BJT", "MMBT3904"),
}

# Project footprint name: (source, footprint name in source, STEP model file or None)
FOOTPRINTS = {
    "ESP32-S3-WROOM-1": ("easyeda", "WIRELM-SMD_ESP32-S3-WROOM-1", "WIRELM-SMD_ESP32-S3-WROOM-1"),
    "TLV320DAC3100_VQFN-32": ("easyeda", "LFCSP-32_L5.0-W5.0-P0.50-BL-EP", "LFCSP-32_L5.0-W5.0-H0.8-P0.50"),
    "BQ25185_WSON-10": ("easyeda", "WSON-10_L2.2-W2.0-P0.40-BL-EP_TI_DLH0010A", "WSON-10_L2.2-W2.0-P0.40-BL-EP_TI_DLH0010A"),
    "TPS63802_VSON-10": ("easyeda", "VSON-10_L3.0-W2.0-P0.50-TL", "VSON-10_L3.0-W2.0-P0.50-TL"),
    "MAX17048_TDFN-8": ("easyeda", "TDFN-8_L2.0-W2.0-P0.50-BL-EP1.2", "TDFN-8_L2.0-W2.0-P0.50-BL-EP1.2"),
    "USB4105-GF-A": ("easyeda_custom_model", "TYPE-C-SMD_SBC-160S1A-20-S412", "USB4105-GF-A"),
    "SJ-3524-SMT": ("easyeda_custom_model", "AUDIO-SMD_SJ-3524-SMT-TR", "SJ-3524-SMT"),
    "EC05E1220401": ("easyeda", "SW-SMD_EC05E1220401", "SW-SMD_EC05E1220401-L7.6-W6.2-H2.7-P2.0"),
    "JS203011SCQN": ("easyeda_custom_model", "SW-SMD_JS203011SCQN", "JS203011SCQN"),
    "LTST-C19HE1WT": ("easyeda", "LED-ARRAY-SMD_4P-L1.6-W1.6-TL-CW", "LED-ARRAY-SMD_4P-L1.6-W1.6-H0.4-TL-CW"),
    "LTST-S270KGKT": ("easyeda_custom_model", "LED-SMD_L1.7-W0.6-RD", "LTST-S270KGKT"),
    "TS-1187A": ("easyeda", "SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5", "SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5"),
    "B2B-PH-SM4-TB": ("easyeda", "CONN-SMD_B2B-PH-SM4-TB-LF-SN", "CONN-SMD_B2B-PH-SM4-TB-LF-SN"),
    "USBLC6_SOT-23-6": ("easyeda", "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL", "SOT-23-6_L2.9-W1.6-H1.5-LS2.8-P0.95"),
    "TLV75518_SOT-23-5": ("easyeda", "SOT-23-5_L2.9-W1.6-P0.95-LS2.8-BR", "SOT-23-5_L2.9-W1.6-P0.95-LS2.8-BR"),
    # LCSC's footprint of the TPS7A2018PDBVR (C963430), turned 90 degrees against the TLV75518's.
    "TPS7A2018_SOT-23-5": ("easyeda", "TSOT-23-5_L2.9-W1.6-P0.95-LS2.8-BL", "TSOT-23-5_L2.9-W1.6-H1.00-LS2.8-P0.95"),
    "R_0402": ("kicad", "Resistor_SMD.pretty/R_0402_1005Metric", "R_0402_1005Metric"),
    "C_0402": ("kicad", "Capacitor_SMD.pretty/C_0402_1005Metric", "C_0402_1005Metric"),
    "C_0603": ("kicad", "Capacitor_SMD.pretty/C_0603_1608Metric", "C_0603_1608Metric"),
    "C_0805": ("kicad", "Capacitor_SMD.pretty/C_0805_2012Metric", "C_0805_2012Metric"),
    "C_1206": ("kicad", "Capacitor_SMD.pretty/C_1206_3216Metric", "C_1206_3216Metric"),
    "L_1008": ("kicad", "Inductor_SMD.pretty/L_1008_2520Metric", "L_1008_2520Metric"),
    "L_0603": ("kicad", "Inductor_SMD.pretty/L_0603_1608Metric", "L_0603_1608Metric"),
    "BAT54C_SOT-23": ("easyeda", "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR", "SOT-23-3L_L2.9-W1.6-H1.1-LS2.8-P0.95"),
    "AO3400A_SOT-23": ("easyeda", "SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR", "SOT-23-3P_L2.9-W1.3-H1.0-LS2.4-P0.95"),
    "AO3401A_SOT-23": ("easyeda", "SOT-23_L2.9-W1.3-P1.90-LS2.4-BR", "SOT-23-3P_L2.9-W1.3-H1.0-LS2.4-P0.95"),
    # LCSC's footprint of the MMBT3904 (C20526); JLCPCB places parts by the zero orientation of LCSC's footprint.
    "MMBT3904_SOT-23": ("easyeda", "SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR", "SOT-23-3P_L2.9-W1.3-H1.0-LS2.4-P0.95"),
    "SRV05-4_SOT-23-6": ("easyeda", "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR", "SOT-23-6_L2.9-W1.6-H1.5-LS2.8-P0.95"),
    "TPD1E10B06_X1SON-2": ("easyeda", "X1SON-2_L1.0-W0.6-P0.65-BI-1", "X1SON-2_L1.0-W0.6-P0.65-BI-1"),
    "SOD-123F": ("easyeda", "SOD-123F_L2.8-W1.8-LS3.7-RD", "SOD-123FL_L2.8-W1.8-LS3.7-RD-1"),
    "TestPoint_D1.0": ("kicad", "TestPoint.pretty/TestPoint_Pad_D1.0mm", None),
    "TC2030-IDC-NL": ("kicad", "Connector.pretty/Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical", None),
    "Fiducial_1.0": ("kicad", "Fiducial.pretty/Fiducial_1mm_Mask2mm", None),
    "MountingHole_2.7": ("kicad", "MountingHole.pretty/MountingHole_2.7mm", None),
    "MountingHole_2.2": ("kicad", "MountingHole.pretty/MountingHole_2.2mm_M2", None),
    "FC-135_3215": ("easyeda", "FC-135R_L3.2-W1.5", "FC-135R_L3.2-W1.5"),
    "SN74AXC4T774_UQFN-16": ("easyeda", "UQFN-16_L2.6-W1.8-P0.40-BL", "UQFN-16_L2.6-W1.8-H0.5-P0.40-BL"),
    "TCA6416A_WQFN-24": ("easyeda", "WQFN-24_L4.0-W4.0-P0.50-TL-EP2.5", "WQFN-24_L4.0-W4.0-H0.8-P0.50"),
    "TPS3420_SON-6": ("easyeda", "SON-6_L1.5-W1.0-P0.50-BL", "SON-6_L1.5-W1.0-H0.5-P0.50"),
    "B2B-PH-K-S": ("kicad", "Connector_JST.pretty/JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical"),
    "SolderJumper_2": ("kicad", "Jumper.pretty/SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm", None),
    "SolderJumper_3": ("kicad", "Jumper.pretty/SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", None),
    "TMP390_SOT-563": ("easyeda", "SOT-563_L1.6-W1.2-P0.50-LS1.6-BR", "SOT-563-6P_L1.6-W1.2-H0.6-LS1.6-P0.50"),
}


# 3D model offset and rotation where the LCSC model is not centred on the footprint origin:
# the WROOM-1 model is centred on the module body, whose centre lies 3.64 mm from the footprint
# origin towards the antenna (datasheet Fig. 10-1 against the footprint's pad field).
MODEL_PLACEMENT = {
    "ESP32-S3-WROOM-1": ((0.0, 3.64, 0.0), (0.0, 0.0, 0.0)),
    # The LCSC models of the JST header and the Alps encoder sit off their own pads: the header's
    # tabs 1.41 mm from the tab pads; the encoder's model origin lies 2.07 mm from the line of its
    # mounting tabs, on which the Alps land pattern puts the shaft, and its shaft bore 0.6 mm from
    # the model origin towards the tabs.
    "B2B-PH-SM4-TB": ((0.0, -1.41, 0.0), (0.0, 0.0, 0.0)),
    "EC05E1220401": ((0.0, 1.47, 0.0), (0.0, 0.0, 0.0)),
}

# Courtyards that also cover the pads where the LCSC footprint draws the body only:
# (x half-width, y half-height) in mm around the footprint origin.
COURTYARD = {
    "JS203011SCQN": (6.75, 4.25),
}

# Exposed pads whose paste is split into apertures: (pad number, [(x, y, width, height), ...]). The
# DAC's 3.5 mm pad gets four 1.4 mm squares, 64 % of its area, around a 0.6 mm cross-shaped gap that
# takes the thermal vias, so no paste lies over a via hole.
EXPOSED_PAD_PASTE = {
    "TLV320DAC3100_VQFN-32": ("33", [(x, y, 1.4, 1.4) for x in (-1.0, 1.0) for y in (-1.0, 1.0)]),
    # The expander's 2.5 mm pad takes Texas Instruments' RTW0024B stencil example: four 1.08 mm squares at
    # 0.64 mm from the centre.
    "TCA6416A_WQFN-24": ("25", [(x, y, 1.08, 1.08) for x in (-0.64, 0.64) for y in (-0.64, 0.64)]),
}


def load_symbols(path: pathlib.Path) -> dict[str, list]:
    tree = sexp.parse(path.read_text(encoding="utf-8"))
    return {node[1]: node for node in sexp.find_all(tree, "symbol")}


def flatten(symbols: dict[str, list], name: str) -> list:
    node = symbols[name]
    extends = sexp.find(node, "extends")
    if not extends:
        return node
    parent = flatten(symbols, extends[1])
    merged = [child for child in node if not (isinstance(child, list) and child[0] == "extends")]
    for child in parent:
        if isinstance(child, list) and child[0] == "symbol":
            body = list(child)
            body[1] = body[1].replace(parent[1], name, 1)
            merged.append(body)
        elif isinstance(child, list) and child[0] in ("pin_names", "pin_numbers", "exclude_from_sim", "in_bom", "on_board"):
            if not sexp.find(merged, child[0]):
                merged.insert(2, child)
    return merged


def rename(node: list, old: str, new: str) -> list:
    node = list(node)
    node[1] = new
    for index, child in enumerate(node):
        if isinstance(child, list) and child and child[0] == "symbol" and isinstance(child[1], str):
            sub = list(child)
            sub[1] = new + sub[1][len(old):] if sub[1].startswith(old) else sub[1]
            node[index] = sub
    return node


def passive_pins(node):
    """EasyEDA symbols mark every pin 'unspecified'; the netlist is checked by label, so pins become passive."""
    if isinstance(node, list):
        if node and node[0] == "pin" and len(node) > 2 and isinstance(node[1], sexp.Symbol):
            node[1] = sexp.Symbol("passive")
        for child in node:
            passive_pins(child)


def set_property(node: list, key: str, value: str) -> None:
    for child in node:
        if isinstance(child, list) and child[:2] == ["property", key]:
            child[2] = value
            return


def tl1240_symbol() -> list:
    text = """
(symbol "TL1240" (pin_names (offset 0.762)) (exclude_from_sim no) (in_bom yes) (on_board yes)
  (property "Reference" "SW" (at 0 7.62 0) (effects (font (size 1.27 1.27))))
  (property "Value" "TL1240RQ" (at 0 -7.62 0) (effects (font (size 1.27 1.27))))
  (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
  (property "Datasheet" "https://www.e-switch.com/wp-content/uploads/2022/06/TL1240.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
  (property "Description" "Illuminated tact switch with LED" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
  (symbol "TL1240_0_1"
    (rectangle (start -6.35 5.08) (end 6.35 -5.08) (stroke (width 0.254) (type default)) (fill (type background)))
    (polyline (pts (xy -3.81 2.54) (xy -2.54 2.54)) (stroke (width 0) (type default)) (fill (type none)))
    (polyline (pts (xy 2.54 2.54) (xy 3.81 2.54)) (stroke (width 0) (type default)) (fill (type none)))
    (polyline (pts (xy -2.54 2.54) (xy 2.54 3.81)) (stroke (width 0.254) (type default)) (fill (type none)))
    (polyline (pts (xy 0 3.3) (xy 0 4.57)) (stroke (width 0) (type default)) (fill (type none)))
    (polyline (pts (xy -3.81 -2.54) (xy -1.27 -2.54)) (stroke (width 0) (type default)) (fill (type none)))
    (polyline (pts (xy 1.27 -2.54) (xy 3.81 -2.54)) (stroke (width 0) (type default)) (fill (type none)))
    (polyline (pts (xy -1.27 -1.27) (xy -1.27 -3.81) (xy 1.27 -2.54) (xy -1.27 -1.27)) (stroke (width 0.254) (type default)) (fill (type outline)))
    (polyline (pts (xy 1.27 -1.27) (xy 1.27 -3.81)) (stroke (width 0.254) (type default)) (fill (type none)))
  )
  (symbol "TL1240_1_1"
    (pin passive line (at -8.89 2.54 0) (length 2.54) (name "S1" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
    (pin passive line (at -8.89 2.54 0) (length 2.54) hide (name "S1" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27)))))
    (pin passive line (at 8.89 2.54 180) (length 2.54) (name "S2" (effects (font (size 1.27 1.27)))) (number "3" (effects (font (size 1.27 1.27)))))
    (pin passive line (at 8.89 2.54 180) (length 2.54) hide (name "S2" (effects (font (size 1.27 1.27)))) (number "4" (effects (font (size 1.27 1.27)))))
    (pin passive line (at -8.89 -2.54 0) (length 2.54) (name "A" (effects (font (size 1.27 1.27)))) (number "5" (effects (font (size 1.27 1.27)))))
    (pin passive line (at 8.89 -2.54 180) (length 2.54) (name "K" (effects (font (size 1.27 1.27)))) (number "6" (effects (font (size 1.27 1.27)))))
  )
)"""
    return sexp.parse(text)


def build_symbols(easyeda: pathlib.Path, kicad: pathlib.Path) -> None:
    sources = {"easyeda": load_symbols(easyeda / "DS.kicad_sym")}
    output = [sexp.Symbol("kicad_symbol_lib"), [sexp.Symbol("version"), 20241209],
              [sexp.Symbol("generator"), "digital_stethoscope_library"], [sexp.Symbol("generator_version"), "1.0"]]
    for project_name, (source, source_name) in SYMBOLS.items():
        if source not in sources:
            sources[source] = load_symbols(kicad / "symbols" / f"{source}.kicad_sym")
        node = flatten(sources[source], source_name)
        node = rename(node, source_name, project_name)
        passive_pins(node)
        set_property(node, "Footprint", "")
        output.append(node)
    output.append(tl1240_symbol())
    (PROJECT / f"{LIBRARY_NAME}.kicad_sym").write_text(sexp.dump(output) + "\n", encoding="utf-8")


# GND ring of the microphone land: radius of its centre line and its width, also used by altium_export.py.
MICROPHONE_RING_RADIUS = 0.6625
MICROPHONE_RING_WIDTH = 0.3
MICROPHONE_SOUND_HOLE = 0.6


def mic_footprint() -> str:
    """T5848 land pattern (DS-000479 rev 1.1, Fig. 37) with a 0.6 mm NPTH sound hole under the 0.375 mm port.

    The origin and the orientation are those of the JLCPCB library footprint of MMICT5848-00-012, so that
    the placement file needs no offset or rotation correction: the port lies 0.67 mm right of the origin,
    pin 1 at the lower left. The five 0.522 x 0.60 mm pads lie 0.82 mm apart with the inner column 1.252 mm
    from the port; the 0.30 x 0.30 mm pads WAKE (4) and THSEL (5) lie 0.765 mm beyond the port at
    +/-1.05 mm. Pin numbers follow the bottom view of Fig. 39 seen from above. The stencil apertures are
    0.422 x 0.50 mm and 0.27 x 0.27 mm (Fig. 38). The GND ring is TDK's, 1.025 mm inside and 1.625 mm outside
    (Fig. 37), and its paste TDK's four arcs between 1.125 mm and 1.625 mm with 0.1 mm gaps (Fig. 38). TDK
    recommends a sound hole of 0.5 to 1 mm (section 9); 0.6 mm keeps the ring 0.2125 mm from the hole wall,
    above the 0.2 mm the fabricator keeps between copper and a non-plated hole. A keep-out of 1.9 mm diameter
    around the port holds the ground pour away from the ring, so that the ring is defined by its copper.
    """
    import math
    port_x = 0.67
    pads = []
    for number, y in (("1", 0.9), ("8", 0.0), ("7", -0.9)):
        pads.append(f'\t(pad "{number}" smd rect (at {port_x - 2.072:.3f} {y}) (size 0.522 0.6) '
                    f'(layers "F.Cu" "F.Paste" "F.Mask") (solder_paste_margin -0.05))')
    for number, y in (("2", 0.9), ("6", -0.9)):
        pads.append(f'\t(pad "{number}" smd rect (at {port_x - 1.252:.3f} {y}) (size 0.522 0.6) '
                    f'(layers "F.Cu" "F.Paste" "F.Mask") (solder_paste_margin -0.05))')
    for number, y in (("4", 1.05), ("5", -1.05)):
        pads.append(f'\t(pad "{number}" smd rect (at {port_x + 0.765:.3f} {y}) (size 0.3 0.3) '
                    f'(layers "F.Cu" "F.Paste" "F.Mask") (solder_paste_margin -0.015))')
    ring = (
        f'\t(pad "3" smd custom (at {port_x + MICROPHONE_RING_RADIUS} 0) (size 0.2 0.2) (layers "F.Cu" "F.Mask")\n'
        f'\t\t(options (clearance outline) (anchor circle))\n'
        f'\t\t(primitives (gr_circle (center {-MICROPHONE_RING_RADIUS} 0) (end 0 0) (width {MICROPHONE_RING_WIDTH}) (fill no))))'
    )
    paste = []
    inner, outer, gap = 0.5625, 0.8125, 0.1
    for quadrant in range(4):
        start = quadrant * 90 + math.degrees(gap / 2 / inner)
        end = (quadrant + 1) * 90 - math.degrees(gap / 2 / inner)
        points = []
        for step in range(9):
            angle = math.radians(start + (end - start) * step / 8)
            points.append((port_x + outer * math.cos(angle), outer * math.sin(angle)))
        for step in range(8, -1, -1):
            angle = math.radians(start + (end - start) * step / 8)
            points.append((port_x + inner * math.cos(angle), inner * math.sin(angle)))
        xy = " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in points)
        paste.append(f'\t(fp_poly (pts {xy}) (stroke (width 0) (type solid)) (fill solid) (layer "F.Paste"))')
    body_left = port_x - 2.458
    circle = " ".join(f"(xy {port_x + 0.95 * math.cos(math.radians(a)):.4f} {0.95 * math.sin(math.radians(a)):.4f})" for a in range(0, 360, 15))
    keepout = (f'\t(zone (net 0) (net_name "") (layers "F.Cu") (name "microphone ring") (hatch edge 0.5)\n'
               f'\t\t(connect_pads (clearance 0)) (min_thickness 0.25) (filled_areas_thickness no)\n'
               f'\t\t(keepout (tracks allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))\n'
               f'\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))\n'
               f'\t\t(polygon (pts {circle})))')
    return "\n".join([
        '(footprint "T5848" (version 20241229) (generator "digital_stethoscope_library") (layer "F.Cu")',
        '\t(descr "TDK InvenSense T5848 LGA-8 3.50x2.65 mm, land pattern DS-000479 rev 1.1 Fig. 37, sound hole 0.6 mm")',
        '\t(attr smd)',
        '\t(property "Reference" "REF**" (at 0 -2.2 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '\t(property "Value" "T5848" (at 0 2.2 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        f'\t(fp_rect (start {body_left:.3f} -1.325) (end {body_left + 3.5:.3f} 1.325) (stroke (width 0.1) (type solid)) (fill no) (layer "F.Fab"))',
        f'\t(fp_line (start {body_left - 0.13:.3f} -1.45) (end {body_left - 0.13:.3f} 1.45) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        f'\t(fp_circle (center {body_left - 0.38:.3f} 1.0) (end {body_left - 0.28:.3f} 1.0) (stroke (width 0.2) (type solid)) (fill yes) (layer "F.SilkS"))',
        f'\t(fp_rect (start {body_left - 0.25:.3f} -1.45) (end {body_left + 3.75:.3f} 1.45) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))',
        *pads,
        ring,
        f'\t(pad "" np_thru_hole circle (at {port_x} 0) (size {MICROPHONE_SOUND_HOLE} {MICROPHONE_SOUND_HOLE}) '
        f'(drill {MICROPHONE_SOUND_HOLE}) (layers "*.Cu" "*.Mask"))',
        keepout,
        *paste,
        # The T5848 has the body of the ICS-43434 (3.50 x 2.65 x 0.98 mm); its LCSC model has the port 0.79 mm
        # right of its origin.
        f'\t(model "${{KIPRJMOD}}/3dmodels/MIC-SMD_6P-L3.5-W2.7-P0.90-BL.step" (offset (xyz {port_x - 0.79:.2f} 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 270)))',
        ')',
    ])


def display_wire_pads_footprint() -> str:
    """Eight 1.3 x 0.9 mm wire pads at 1.5 mm pitch in one row for the 30 AWG display harness. Surface
    pads keep the cell bay below free of leads. The 3D body stands for the soldered wire ends."""
    lines = [
        '(footprint "Display_WirePads" (version 20241229) (generator "digital_stethoscope_library") (layer "F.Cu")',
        '	(descr "Solder pads for the eight wires of the display cable, pin 1 at the top")',
        '	(attr smd exclude_from_pos_files)',
        '	(property "Reference" "REF**" (at 0 -7.0 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '	(property "Value" "Display cable" (at 0 7.0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '	(fp_rect (start -0.7 -6.25) (end 0.7 6.25) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))',
    ]
    for index in range(8):
        lines.append(f'	(pad "{index + 1}" smd roundrect (at 0 {-5.25 + 1.5 * index:.2f}) (size 1.3 0.9) '
                     f'(roundrect_rratio 0.15) (layers "F.Cu" "F.Mask"))')
    lines.append('	(model "${KIPRJMOD}/3dmodels/Display_WirePads.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')
    lines.append(")")
    return "\n".join(lines)


def ntc_wire_pads_footprint() -> str:
    """Two 1.5 × 3.0 mm wire pads, 2.54 mm apart, for the leads of an NTC taped to the cell."""
    lines = [
        '(footprint "NTC_WirePads" (version 20241229) (generator "digital_stethoscope_library") (layer "F.Cu")',
        '\t(descr "Solder pads for the two leads of an external NTC")',
        '\t(attr smd exclude_from_bom exclude_from_pos_files)',
        '\t(property "Reference" "REF**" (at 0 -2.4 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '\t(property "Value" "NTC" (at 0 2.4 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '\t(fp_rect (start -2.3 -1.75) (end 2.3 1.75) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))',
    ]
    for number, x in (("1", -1.27), ("2", 1.27)):
        lines.append(f'\t(pad "{number}" smd roundrect (at {x} 0) (size 1.5 3.0) (roundrect_rratio 0.15) (layers "F.Cu" "F.Mask"))')
    lines.append(")")
    return "\n".join(lines)


def tl1240_footprint() -> str:
    """E-Switch TL1240 P.C. mounting: switch Ø1.0 on 4.5 × 6.5, LED Ø0.75 at ±2.7 on the centre line."""
    lines = [
        '(footprint "TL1240" (version 20241229) (generator "digital_stethoscope_library") (layer "F.Cu")',
        '\t(descr "E-Switch TL1240 illuminated tact switch, through hole, catalogue p. 42 P.C. mounting")',
        '\t(attr through_hole)',
        '\t(property "Reference" "REF**" (at 0 -4.6 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '\t(property "Value" "TL1240RQ" (at 0 4.6 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '\t(fp_rect (start -3 -3) (end 3 3) (stroke (width 0.1) (type solid)) (fill no) (layer "F.Fab"))',
        '\t(fp_rect (start -3.1 -3.1) (end 3.1 3.1) (stroke (width 0.12) (type solid)) (fill no) (layer "F.SilkS"))',
        '\t(fp_text user "+" (at 3.6 0 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        '\t(fp_rect (start -3.5 -3.75) (end 3.5 3.75) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))',
    ]
    for number, x, y in (("1", 2.25, -3.25), ("2", 2.25, 3.25), ("3", -2.25, -3.25), ("4", -2.25, 3.25)):
        shape = "rect" if number == "1" else "circle"
        lines.append(f'\t(pad "{number}" thru_hole {shape} (at {x} {y}) (size 1.7 1.7) (drill 1.0) (layers "*.Cu" "*.Mask"))')
    lines.append('\t(pad "5" thru_hole rect (at 2.7 0) (size 1.3 1.3) (drill 0.75) (layers "*.Cu" "*.Mask"))')
    lines.append('\t(pad "6" thru_hole circle (at -2.7 0) (size 1.3 1.3) (drill 0.75) (layers "*.Cu" "*.Mask"))')
    lines.append('\t(model "${KIPRJMOD}/3dmodels/TL1240.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))')
    lines.append(")")
    return "\n".join(lines)


def model_node(model: str, offset=(0, 0, 0), rotate=(0, 0, 0)) -> list:
    S = sexp.Symbol
    return [S("model"), f"${{KIPRJMOD}}/3dmodels/{model}.step",
            [S("offset"), [S("xyz"), *[float(value) for value in offset]]],
            [S("scale"), [S("xyz"), 1.0, 1.0, 1.0]],
            [S("rotate"), [S("xyz"), *[float(value) for value in rotate]]]]


def build_footprint(project_name: str, source: str, source_name: str, model: str | None, easyeda: pathlib.Path,
                    kicad: pathlib.Path, models: pathlib.Path) -> None:
    """Writes one footprint of FOOTPRINTS into the project library."""
    pretty = PROJECT / f"{LIBRARY_NAME}.pretty"
    model_folder = PROJECT / "3dmodels"
    if source in ("easyeda", "easyeda_custom_model"):
        path = easyeda / "DS.pretty" / f"{source_name}.kicad_mod"
        model_source = easyeda / "DS.3dshapes" if source == "easyeda" else models
    else:
        path = kicad / "footprints" / f"{source_name}.kicad_mod"
        model_source = models
    tree = sexp.parse(path.read_text(encoding="utf-8"))
    tree[0] = sexp.Symbol("footprint")
    tree[1] = project_name
    for pad in sexp.find_all(tree, "pad"):
        # EasyEDA exports plastic locating pegs as plated holes without copper; they are non-plated holes.
        if pad[1] == "" and pad[2] == "thru_hole":
            pad[2] = sexp.Symbol("np_thru_hole")
    offset, rotate = (0, 0, 0), (0, 0, 0)
    for old in sexp.find_all(tree, "model"):
        if source == "easyeda" and project_name not in MODEL_PLACEMENT:
            offset_node = sexp.find(old, "offset") or sexp.find(old, "at")
            rotate_node = sexp.find(old, "rotate")
            if offset_node:
                offset = tuple(float(value) for value in offset_node[1][1:])
            if rotate_node:
                rotate = tuple(float(value) for value in rotate_node[1][1:])
        tree.remove(old)
    if project_name in EXPOSED_PAD_PASTE:
        number, apertures = EXPOSED_PAD_PASTE[project_name]
        for pad in sexp.find_all(tree, "pad"):
            if str(pad[1]) == number:
                layers = sexp.find(pad, "layers")
                layers[1:] = [layer for layer in layers[1:] if str(layer) != "F.Paste"]
        for x, y, width, height in apertures:
            tree.append(sexp.parse(
                f"(fp_rect (start {x - width / 2:.3f} {y - height / 2:.3f}) (end {x + width / 2:.3f} {y + height / 2:.3f}) "
                f"(stroke (width 0) (type solid)) (fill yes) (layer \"F.Paste\"))"))
    if project_name in COURTYARD:
        half_x, half_y = COURTYARD[project_name]
        for item in list(tree[1:]):
            if isinstance(item, list) and item and str(item[0]) in ("fp_line", "fp_rect", "fp_poly") and                         any(isinstance(node, list) and str(node[0]) == "layer" and node[1] == "F.CrtYd" for node in item):
                tree.remove(item)
        tree.append(sexp.parse(f"(fp_rect (start {-half_x} {-half_y}) (end {half_x} {half_y}) (stroke (width 0.05) (type solid)) (fill none) (layer \"F.CrtYd\"))"))
    if model:
        shutil.copy(model_source / f"{model}.step", model_folder / f"{model}.step")
        offset, rotate = MODEL_PLACEMENT.get(project_name, (offset, rotate))
        tree.append(model_node(model, offset, rotate))
    (pretty / f"{project_name}.kicad_mod").write_text(sexp.dump(tree) + "\n", encoding="utf-8")


def build_footprints(easyeda: pathlib.Path, kicad: pathlib.Path, models: pathlib.Path) -> None:
    pretty = PROJECT / f"{LIBRARY_NAME}.pretty"
    model_folder = PROJECT / "3dmodels"
    pretty.mkdir(exist_ok=True)
    model_folder.mkdir(exist_ok=True)
    for project_name, (source, source_name, model) in FOOTPRINTS.items():
        build_footprint(project_name, source, source_name, model, easyeda, kicad, models)
    (pretty / "T5848.kicad_mod").write_text(mic_footprint() + "\n", encoding="utf-8")
    shutil.copy(easyeda / "DS.3dshapes" / "MIC-SMD_6P-L3.5-W2.7-P0.90-BL.step", model_folder / "MIC-SMD_6P-L3.5-W2.7-P0.90-BL.step")
    (pretty / "TL1240.kicad_mod").write_text(tl1240_footprint() + "\n", encoding="utf-8")
    (pretty / "Display_WirePads.kicad_mod").write_text(display_wire_pads_footprint() + "\n", encoding="utf-8")
    (pretty / "NTC_WirePads.kicad_mod").write_text(ntc_wire_pads_footprint() + "\n", encoding="utf-8")
    shutil.copy(models / "TL1240.step", model_folder / "TL1240.step")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--easyeda", type=pathlib.Path, required=True)
    parser.add_argument("--kicad", type=pathlib.Path, required=True)
    parser.add_argument("--models", type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    build_symbols(arguments.easyeda, arguments.kicad)
    build_footprints(arguments.easyeda, arguments.kicad, arguments.models)


if __name__ == "__main__":
    main()
