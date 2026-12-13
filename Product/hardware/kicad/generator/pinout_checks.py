"""Checks the pin functions of every polarised part against its symbol, its footprint and the nets of design.py.

Run with any Python 3:  python pinout_checks.py

PINOUTS holds the pin functions of each polarised part as its data sheet names them (sources in the design
notes, section 7). For every part of design.py that uses one of these parts, the script checks:

- the footprint has a pad for every data-sheet pin and no other numbered pad;
- the symbol's pin names agree with the data sheet, where the symbol names its pins;
- ground pins (GROUND_FUNCTIONS) lie on GND, supply pins (SUPPLY_FUNCTIONS) on a supply net, NC pins on no net;
- the pins whose polarity matters lie on the net POLARITY gives: anode and cathode, gate, source and drain,
  base and emitter, the cell and supply pins of the connectors.

Exit code 1 if a check fails.
"""

from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import design  # noqa: E402
import schematic  # noqa: E402
import sexp  # noqa: E402

PRETTY = pathlib.Path(__file__).resolve().parent.parent / "DigitalStethoscope.pretty"

# Data-sheet pin functions per part: manufacturer part number, or the footprint for the board's own pads.
PINOUTS = {
    "BQ25185DLHR": {"1": "SYS", "2": "BAT", "3": "STAT2", "4": "CE", "5": "GND", "6": "TS/MR", "7": "ILIM/VSET",
                    "8": "ISET", "9": "STAT1", "10": "IN", "11": "EP"},
    "TMP390A2DRLR": {"1": "SETA", "2": "SETB", "3": "GND", "4": "OUTB", "5": "VDD", "6": "OUTA"},
    "MAX17048G+T10": {"1": "CTG", "2": "CELL", "3": "VDD", "4": "GND", "5": "ALRT", "6": "QSTRT", "7": "SCL",
                      "8": "SDA", "9": "EP"},
    "TPS63802DLAR": {"1": "EN", "2": "MODE", "3": "AGND", "4": "FB", "5": "PG", "6": "VOUT", "7": "L2", "8": "GND",
                     "9": "L1", "10": "VIN"},
    "TPS3420DDRYR": {"1": "RST", "2": "GND", "3": "PB1", "4": "VCC", "5": "TS", "6": "PB2"},
    "TLV75518PDBVR": {"1": "IN", "2": "GND", "3": "EN", "4": "NC", "5": "OUT"},
    "TPS7A2018PDBVR": {"1": "IN", "2": "GND", "3": "EN", "4": "NC", "5": "OUT"},
    "TLV320DAC3100IRHBR": {"1": "IOVSS", "2": "IOVDD", "3": "DVDD", "4": "NC", "5": "DIN", "6": "WCLK", "7": "BCLK",
                           "8": "MCLK", "9": "SDA", "10": "SCL", "11": "VOL/MICDET", "12": "MICBIAS", "13": "AIN1",
                           "14": "AIN2", "15": "NC", "16": "AVSS", "17": "AVDD", "18": "DVSS", "19": "SPKM",
                           "20": "SPKVSS", "21": "SPKVDD", "22": "SPKP", "23": "SPKM", "24": "SPKVDD", "25": "SPKVSS",
                           "26": "SPKP", "27": "HPL", "28": "HPVDD", "29": "HPVSS", "30": "HPR", "31": "RESET",
                           "32": "GPIO1", "33": "EP"},
    "TCA6416ARTWR": {**{str(index + 1): f"P0{index}" for index in range(8)}, "9": "GND",
                     **{str(index + 10): f"P1{index}" for index in range(8)}, "18": "ADDR", "19": "SCL", "20": "SDA",
                     "21": "VCCP", "22": "INT", "23": "VCCI", "24": "RESET", "25": "EP"},
    "SN74AXC4T774RSVR": {"1": "A1", "2": "A2", "3": "A3", "4": "A4", "5": "DIR3", "6": "DIR4", "7": "OE", "8": "GND",
                         "9": "B4", "10": "B3", "11": "B2", "12": "B1", "13": "VCCB", "14": "VCCA", "15": "DIR1",
                         "16": "DIR2"},
    "MMICT5848-00-012": {"1": "WS", "2": "LR", "3": "GND", "4": "WAKE", "5": "THSEL", "6": "SCK", "7": "VDD",
                         "8": "SD"},
    "ESP32-S3-WROOM-1-N16R8": {"1": "GND", "2": "3V3", "3": "EN", "4": "IO4", "5": "IO5", "6": "IO6", "7": "IO7",
                               "8": "IO15", "9": "IO16", "10": "IO17", "11": "IO18", "12": "IO8", "13": "IO19",
                               "14": "IO20", "15": "IO3", "16": "IO46", "17": "IO9", "18": "IO10", "19": "IO11",
                               "20": "IO12", "21": "IO13", "22": "IO14", "23": "IO21", "24": "IO47", "25": "IO48",
                               "26": "IO45", "27": "IO0", "28": "IO35", "29": "IO36", "30": "IO37", "31": "IO38",
                               "32": "IO39", "33": "IO40", "34": "IO41", "35": "IO42", "36": "RXD0", "37": "TXD0",
                               "38": "IO2", "39": "IO1", "40": "GND", "41": "GND"},
    "AO3400A": {"1": "G", "2": "S", "3": "D"},
    "AO3401A": {"1": "G", "2": "S", "3": "D"},
    "MMBT3904": {"1": "B", "2": "E", "3": "C"},
    "BAT54C,215": {"1": "A1", "2": "A2", "3": "K"},
    "SMF6.0A": {"1": "K", "2": "A"},
    "TPD1E10B06DPYR": {"1": "IO", "2": "GND"},
    "USBLC6-2SC6Y": {"1": "I/O1", "2": "GND", "3": "I/O2", "4": "I/O2", "5": "VBUS", "6": "I/O1"},
    "SRV05-4-P-T7": {"1": "I/O1", "2": "GND", "3": "I/O2", "4": "I/O3", "5": "VCC", "6": "I/O4"},
    "LTST-C19HE1WT": {"1": "R-", "2": "G-", "3": "B-", "4": "+"},
    "LTST-S270KGKT": {"1": "K", "2": "A"},
    "TL1240RQ": {"1": "S1", "2": "S1", "3": "S2", "4": "S2", "5": "A", "6": "K"},
    "USB4105-GF-A-120": {"A1": "GND", "A4": "VBUS", "A5": "CC1", "A6": "DP1", "A7": "DN1", "A8": "SBU1", "A9": "VBUS",
                         "A12": "GND", "B1": "GND", "B4": "VBUS", "B5": "CC2", "B6": "DP2", "B7": "DN2", "B8": "SBU2",
                         "B9": "VBUS", "B12": "GND", "1": "SHIELD", "2": "SHIELD", "3": "SHIELD", "4": "SHIELD"},
    "SJ-3524-SMT-TR": {"1": "SLEEVE", "2": "TIP", "3": "RING", "4": "TIP SWITCH"},
    "JS203011SCQN": {"1": "1", "2": "2", "3": "COMMON", "4": "4", "5": "5", "6": "6", "7": "COMMON", "8": "8"},
    "EC05E1220401": {"A": "A", "B": "B", "C": "C", "4": "MOUNTING", "5": "MOUNTING"},
    "TS-1187A-B-A-B": {"1": "A", "2": "B", "3": "C", "4": "D"},
    "B2B-PH-K-S(LF)(SN)": {"1": "1", "2": "2"},
    # Tag-Connect TC2030 programming pads in the pin order of the adapter cable.
    "TC2030-IDC-NL": {"1": "VCC", "2": "EN", "3": "GND", "4": "IO0", "5": "TXD", "6": "RXD"},
    # The display harness pads in the order of the display module's connector J1, pin 8 to pin 1.
    "Display_WirePads": {"1": "VCC", "2": "GND", "3": "DIN", "4": "CLK", "5": "CS", "6": "DC", "7": "RST", "8": "BL"},
}

# Other names the symbols use for a data-sheet function: GCT names the shell tabs EH, the KiCad diode symbols
# name a cathode C and both anodes of a dual diode A.
SYMBOL_NAMES = {"SHIELD": {"EH"}, "K": {"C"}, "A1": {"A"}, "A2": {"A"}}

GROUND = "GND"
GROUND_FUNCTIONS = {"GND", "AGND", "EP", "IOVSS", "AVSS", "DVSS", "SPKVSS", "HPVSS", "SHIELD", "SLEEVE", "COMMON"}
SUPPLY_FUNCTIONS = {"IN", "VIN", "VDD", "VCC", "VBUS", "IOVDD", "DVDD", "AVDD", "HPVDD", "SPKVDD", "VCCA", "VCCB",
                    "VCCI", "VCCP", "3V3", "SYS", "BAT", "CELL", "OUT", "VOUT", "+"}
SUPPLY_NETS = {"VBUS", "VSYS", "VBAT", "VBAT_PROTECTED", "CELL_POSITIVE", "3V3", "3V3_CONVERTER", "3V3_AUDIO",
               "3V3_MICROPHONE", "1V8", "1V8_MICROPHONE", "DISPLAY_SUPPLY"}
# (reference, data-sheet function): the net that the function's polarity needs.
POLARITY = {
    ("D4", "K"): "VBUS", ("D4", "A"): GROUND,  # TVS: cathode on the protected supply
    ("D1", "+"): "3V3",  # common anode of the status light
    ("D2", "A"): "CHARGE_LED_ANODE", ("D2", "K"): "CHARGE_LED_CATHODE",
    ("D3", "K"): "START_STOP_SWITCH",  # both anodes on the switch's two loads
    ("D5", "A1"): GROUND, ("D5", "K"): "HEADPHONE_DETECT",
    ("D6", "K"): "BUCK_ENABLE",  # OR of VBUS and the latch onto EN
    ("D7", "A1"): GROUND, ("D7", "K"): "CHARGE_TEMPERATURE_OK",
    ("D8", "A1"): GROUND, ("D8", "K"): "VBAT",  # clamps a reversed cell's pull on VBAT
    ("Q1", "S"): "VSYS", ("Q1", "D"): "BUCK_ENABLE_SWITCH",  # P-channel high-side switch
    ("Q3", "S"): "VBAT_PROTECTED", ("Q3", "D"): "CELL_POSITIVE",  # body diode conducts from the cell to the board
    ("Q2", "S"): GROUND, ("Q4", "S"): GROUND,  # N-channel low-side switches
    ("Q6", "S"): "CHARGER_STATUS",  # N-channel switch of the charge light into STAT2
    ("Q7", "E"): "CELL_REVERSED_EMITTER", ("Q7", "B"): "CELL_REVERSED_BASE", ("Q7", "C"): "CELL_REVERSED",
    ("SW1", "A"): "START_STOP_LED_ANODE", ("SW1", "K"): GROUND,
    ("J3", "1"): "CELL_POSITIVE", ("J3", "2"): GROUND,  # the red lead of the pack on pin 1
    ("J4", "VCC"): "DISPLAY_SUPPLY", ("J4", "GND"): GROUND,
    ("J5", "VCC"): "3V3", ("J5", "GND"): GROUND,
}


def normalised(name: str) -> str:
    return re.sub(r"[^A-Z0-9+]", "", name.upper())


def footprint_pads(name: str) -> set[str]:
    tree = sexp.parse((PRETTY / f"{name}.kicad_mod").read_text(encoding="utf-8"))
    return {str(pad[1]) for pad in sexp.find_all(tree, "pad") if str(pad[1])}


def part_key(item) -> str | None:
    for key in (item.manufacturer_part, item.footprint):
        if key in PINOUTS:
            return key
    return None


def violations() -> list[str]:
    library = schematic.load_library()
    found = []
    checked = 0
    for item in design.PARTS:
        key = part_key(item)
        if key is None:
            continue
        checked += 1
        pinout = PINOUTS[key]
        reference = item.reference
        pads = footprint_pads(item.footprint)
        if pads != set(pinout):
            found.append(f"{reference} ({key}): footprint pads {sorted(pads - set(pinout))} without a data-sheet pin, "
                         f"data-sheet pins {sorted(set(pinout) - pads)} without a pad")
        symbol = {pin["number"]: pin["name"] for pin in schematic.symbol_pins(library[item.symbol])} if item.symbol in library else {}
        for number, function in pinout.items():
            name = symbol.get(number, "")
            if (name and name != number and not name.startswith("Pin_") and normalised(name) != normalised(function)
                    and name not in SYMBOL_NAMES.get(function, ())):
                found.append(f"{reference} pin {number}: symbol names it {name!r}, the data sheet {function!r}")
            net = item.pins.get(number)
            if function in GROUND_FUNCTIONS and net != GROUND:
                found.append(f"{reference} pin {number} ({function}) lies on {net}, not on {GROUND}")
            if function in SUPPLY_FUNCTIONS and net not in SUPPLY_NETS:
                found.append(f"{reference} pin {number} ({function}) lies on {net}, not on a supply net")
            if function == "NC" and net:
                found.append(f"{reference} pin {number} (NC) lies on {net}")
            expected = POLARITY.get((reference, function))
            if expected is not None and net != expected:
                found.append(f"{reference} pin {number} ({function}) lies on {net}, its polarity needs {expected}")
    references = {item.reference for item in design.PARTS}
    for reference, function in POLARITY:
        if reference not in references:
            found.append(f"POLARITY names {reference}, which design.py does not hold")
    print(f"{checked} polarised parts checked against {len(PINOUTS)} data-sheet pinouts")
    return found


def main():
    found = violations()
    for violation in found:
        print(violation)
    print(f"pinout checks: {len(found)} violations")
    if found:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
