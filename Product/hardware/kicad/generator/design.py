"""Single source of the DigitalStethoscope main board: parts, nets and placement.

Board coordinates (u, v) follow Product/mechanical/electromechanical-interface.md: origin at the lower
left corner of the outline seen from the top, u = x − 1.7, v = y + 18.0. Rotations are KiCad footprint
orientations in degrees.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BOARD_LENGTH = 114.3
BOARD_WIDTH = 36.0
REVISION = "B"
BOARD_NAME = "DigitalStethoscope main board"

# Assembly classes for the JLCPCB order
SMT = "smt"                # JLCPCB places and reflows
THROUGH_HOLE = "tht"       # JLCPCB through-hole assembly
HAND = "hand"              # not in the JLCPCB library: soldered by hand after assembly
CONSIGNED = "consigned"    # no LCSC stock: owner supplies the part (JLCPCB consignment or hand soldering)
NONE = "none"              # test points and other copper-only parts
DNP = "dnp"                # footprint for rework, not placed


@dataclass
class Part:
    reference: str
    symbol: str
    footprint: str
    value: str
    pins: dict[str, str | None]
    sheet: str
    lcsc: str = ""
    manufacturer_part: str = ""
    manufacturer: str = ""
    assembly: str = SMT
    place: tuple[float, float, float] = (0.0, 0.0, 0.0)
    bottom: bool = False
    description: str = ""
    fields: dict[str, str] = field(default_factory=dict)


PARTS: list[Part] = []


def part(reference, symbol, footprint, value, pins, sheet, lcsc="", manufacturer_part="", manufacturer="",
         assembly=SMT, place=(0.0, 0.0, 0.0), bottom=False, description=""):
    PARTS.append(Part(reference, symbol, footprint, value, dict(pins), sheet, lcsc, manufacturer_part,
                      manufacturer, assembly, place, bottom, description))


# Common passives: (symbol, footprint, value, lcsc, manufacturer part, manufacturer)
R_10K = ("R", "R_0402", "10k", "C25744", "0402WGF1002TCE", "UNI-ROYAL")
R_100K = ("R", "R_0402", "100k", "C25741", "0402WGF1003TCE", "UNI-ROYAL")
R_5K1 = ("R", "R_0402", "5.1k", "C25905", "0402WGF5101TCE", "UNI-ROYAL")
R_4K7 = ("R", "R_0402", "4.7k", "C25900", "0402WGF4701TCE", "UNI-ROYAL")
R_2K2 = ("R", "R_0402", "2.2k", "C25879", "0402WGF2201TCE", "UNI-ROYAL")
R_1K = ("R", "R_0402", "1k", "C11702", "0402WGF1001TCE", "UNI-ROYAL")
R_18K = ("R", "R_0402", "18k", "C25762", "0402WGF1802TCE", "UNI-ROYAL")
R_15K = ("R", "R_0402", "15k", "C25756", "0402WGF1502TCE", "UNI-ROYAL")
R_22 = ("R", "R_0402", "22", "C25092", "0402WGF220JTCE", "UNI-ROYAL")
R_330 = ("R", "R_0402", "330", "C25104", "0402WGF3300TCE", "UNI-ROYAL")
R_100 = ("R", "R_0402", "100", "C25076", "0402WGF1000TCE", "UNI-ROYAL")
R_33 = ("R", "R_0402", "33", "C25105", "0402WGF330JTCE", "UNI-ROYAL")
R_511K = ("R", "R_0402", "511k", "C64042", "0402WGF5113TCE", "UNI-ROYAL")
R_91K = ("R", "R_0402", "91k", "C4147", "0402WGF9102TCE", "UNI-ROYAL")
R_680 = ("R", "R_0402", "680", "C25130", "0402WGF6800TCE", "UNI-ROYAL")
R_0 = ("R", "R_0402", "0", "C17168", "0402WGF0000TCE", "UNI-ROYAL")
R_1K87 = ("R", "R_0402", "1.87k", "C270633", "0402WGF1871TCE", "UNI-ROYAL")
R_90K9 = ("R", "R_0402", "90.9k", "C26989", "0402WGF9092TCE", "UNI-ROYAL")
R_47K = ("R", "R_0402", "47k", "C25792", "0402WGF4702TCE", "UNI-ROYAL")
R_3K3 = ("R", "R_0402", "3.3k", "C25890", "0402WGF3301TCE", "UNI-ROYAL")
R_200K = ("R", "R_0402", "200k", "C25764", "0402WGF2003TCE", "UNI-ROYAL")
R_51K = ("R", "R_0402", "51k", "C25794", "0402WGF5102TCE", "UNI-ROYAL")
R_47 = ("R", "R_0402", "47", "C25118", "0402WGF470JTCE", "UNI-ROYAL")
C_100N = ("C", "C_0402", "100nF", "C1525", "CL05B104KO5NNNC", "Samsung")
C_10N = ("C", "C_0402", "10nF", "C15195", "CL05B103KB5NNNC", "Samsung")
C_1U_25V = ("C", "C_0402", "1uF 25V", "C52923", "CL05A105KA5NQNC", "Samsung")
C_10U_0603 = ("C", "C_0603", "10uF 10V", "C19702", "CL10A106KP8NNNC", "Samsung")
C_22U_0603 = ("C", "C_0603", "22uF 6.3V", "C59461", "CL10A226MQ8NRNC", "Samsung")
C_22U_25V = ("C", "C_0805", "22uF 25V", "C45783", "CL21A226MAQNNNE", "Samsung")
C_18P = ("C", "C_0402", "18pF C0G", "C1549", "0402CG180J500NT", "FH")
C_10U_25V = ("C", "C_0805", "10uF 25V", "C15850", "CL21A106KAYNNNE", "Samsung")
C_220U = ("C", "C_1206", "220uF 6.3V", "C412252", "GRM31CR60J227ME11L", "Murata")
FERRITE = ("FerriteBead", "L_0603", "120R@100MHz", "C14709", "BLM18PG121SN1D", "Murata")
# A 1005 (0402) bead takes the same land as an 0402 resistor; JLCPCB's Basic library holds no 0402 bead.
FERRITE_0402 = ("FerriteBead", "R_0402", "600R@100MHz", "C76886", "BLM15AX601SN1D", "Murata")


def passive(reference, kind, net_1, net_2, sheet, place, description="", assembly=SMT):
    symbol, footprint, value, lcsc, manufacturer_part, manufacturer = kind
    part(reference, symbol, footprint, value, {"1": net_1, "2": net_2}, sheet, lcsc, manufacturer_part,
         manufacturer, assembly, place, description=description)


def test_point(reference, net, place, bottom=False):
    part(reference, "TestPoint", "TestPoint_D1.0", net, {"1": net}, "test", assembly=NONE, place=place, bottom=bottom)


GND = "GND"

# ---------------------------------------------------------------- power
part("J2", "USB4105-GF-A", "USB4105-GF-A", "USB4105-GF-A",
     {"A1": GND, "A12": GND, "B1": GND, "B12": GND, "1": GND, "2": GND, "3": GND, "4": GND,
      "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS", "A5": "USB_CC1", "B5": "USB_CC2",
      "A6": "USB_DATA_PLUS", "B6": "USB_DATA_PLUS", "A7": "USB_DATA_MINUS", "B7": "USB_DATA_MINUS",
      "A8": None, "B8": None},
     "power", "C5184243", "USB4105-GF-A-120", "GCT", place=(5.12, 23.5, -90))
passive("R1", R_5K1, "USB_CC1", GND, "power", (9.0, 27.7, 0))
passive("R2", R_5K1, "USB_CC2", GND, "power", (9.0, 20.4, 0))
part("U18", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "USB_CC1", "2": GND},
     "power", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(7.47, 29.53, 90),
     description="ESD clamp on CC1")
part("U19", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "USB_CC2", "2": GND},
     "power", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(10.51, 20.48, 90),
     description="ESD clamp on CC2")
part("U2", "USBLC6-2SC6", "USBLC6_SOT-23-6", "USBLC6-2SC6",
     {"1": "USB_DATA_MINUS", "6": "USB_DATA_MINUS", "3": "USB_DATA_PLUS", "4": "USB_DATA_PLUS", "2": GND, "5": "VBUS"},
     "power", "C2969755", "USBLC6-2SC6Y", "STMicroelectronics", place=(10.4, 23.5, -90),
     description="USBLC6-2SC6Y, the AEC-Q101 grade of the USBLC6-2SC6 in the same SOT-23-6L package and pinout")
part("D4", "TVS_SMF", "SOD-123F", "SMF6.0A", {"1": "VBUS", "2": GND},
     "power", "C123790", "SMF6.0A", "MDD", place=(10.3, 30.0, 0),
     description="VBUS surge clamp: 6.0 V stand-off, 10.3 V at 19.4 A; carries the surge current next to U2's VBUS clamp")
part("U3", "BQ25185", "BQ25185_WSON-10", "BQ25185DLHR",
     {"10": "VBUS", "1": "VSYS", "2": "VBAT", "3": "CHARGER_STATUS", "4": "CHARGE_ENABLE", "5": GND,
      "6": "BATTERY_TEMPERATURE", "7": "CHARGER_INPUT_LIMIT", "8": "CHARGER_CURRENT_SET", "9": "CHARGER_FAULT", "11": GND},
     "power", "C19725033", "BQ25185DLHR", "Texas Instruments", place=(16.5, 27.6, 0))
passive("C1", C_1U_25V, "VBUS", GND, "power", (14.25, 29.09, 90))
passive("C2", C_10U_25V, "VSYS", GND, "power", (14.25, 26.29, 90))
passive("C3", C_10U_25V, "VBAT", GND, "power", (20.6, 27.6, 90))
passive("R3", R_18K, "CHARGER_INPUT_LIMIT", GND, "power", (15.0, 23.4, -90), assembly=HAND,
        description="ILIM/VSET: 500 mA and 4.2 V when fitted; left open, the charger disables charging")
passive("R4", R_680, "CHARGER_CURRENT_SET", GND, "power", (16.4, 23.4, -90))
passive("R5", R_100K, "CHARGER_FAULT", "VSYS", "power", (17.8, 23.4, 90),
        description="Pull-up of STAT1 from VSYS, so that Q6 and the charge light work without 3V3")
part("RT1", "Thermistor_NTC", "R_0402", "10k B3900",
     {"1": "BATTERY_TEMPERATURE_BOARD", "2": GND}, "power", "C98099", "NCP15XV103J03RC", "Murata",
     place=(42.3, 17.1, 90), description="Board NTC, fallback for the charger TS input when JP4 is bridged 2-3")
part("JP4", "SolderJumper_3_Bridged12", "SolderJumper_3", "Jumper",
     {"1": "BATTERY_TEMPERATURE_CELL", "2": "BATTERY_TEMPERATURE_NTC", "3": "BATTERY_TEMPERATURE_BOARD"},
     "power", assembly=NONE, place=(39.0, 16.0, 90),
     description="TS sensor select: bridged 1-2 for the NTC on the cell (RT2), cut and bridge 2-3 for RT1")
part("RT2", "Thermistor_NTC", "NTC_WirePads", "10k B3988 leaded", {"1": "BATTERY_TEMPERATURE_CELL", "2": GND},
     "power", "C209896", "B57861S0103F040", "TDK", assembly=HAND, place=(4.55, 23.5, 90), bottom=True,
     description="Leaded NTC taped to the rear face of the cell, its leads soldered to these pads")
passive("R40", R_0, "BATTERY_TEMPERATURE", "BATTERY_TEMPERATURE_NTC", "power", (40.81, 12.13, 90),
        description="Connects the selected NTC to TS; the footprint takes a series resistor that shifts both TS limits")
part("U14", "TMP390", "TMP390_SOT-563", "TMP390A2DRLR",
     {"1": "CHARGE_HOT_SET", "2": "CHARGE_COLD_SET", "3": GND, "4": None, "5": "VSYS", "6": "CHARGE_TEMPERATURE_OK"},
     "power", "C5219772", "TMP390A2DRLR", "Texas Instruments", assembly=HAND, place=(51.5, 6.5, 0), bottom=True,
     description="Temperature switch under the cell, away from the charger and the converter: stops charging above 38 degrees C through CE")
passive("R41", R_1K87, "CHARGE_HOT_SET", GND, "power", (55.4, 8.33, 90),
        description="TMP390 channel A trip at 38 degrees C")
passive("R42", R_90K9, "CHARGE_COLD_SET", GND, "power", (56.4, 12.2, 0),
        description="TMP390 hysteresis 5 degrees C; channel B at -50 degrees C, unused")
passive("C35", C_100N, "VSYS", GND, "power", (50.7, 8.3, 90))
passive("R43", R_200K, "VBUS", "CHARGE_TEMPERATURE_OK", "power", (60.4, 8.4, 0),
        description="Pull-up of the TMP390 output from VBUS: no current from the cell without USB")
passive("R44", R_200K, "CHARGE_TEMPERATURE_OK", GND, "power", (60.99, 7.27, 0),
        description="Keeps the TMP390 output at or below 2.75 V and holds Q4 off when R43 is open")
part("Q4", "AO3400A", "AO3400A_SOT-23", "AO3400A",
     {"3": "CHARGE_ENABLE", "2": GND, "1": "CHARGE_TEMPERATURE_OK"},
     "power", "C20917", "AO3400A", "Alpha & Omega", place=(53.7, 13.28, 0),
     description="Enables charging only while U14 reports the cell bay below its trip temperature")
passive("R45", R_100K, "VSYS", "CHARGE_ENABLE", "power", (55.0, 6.2, 0),
        description="Disables charging unless Q4 pulls CE low")
passive("R6", R_1K, "VBUS", "CHARGE_LED_ANODE", "power", (4.8, 17.2, -90))
part("Q6", "AO3400A", "AO3400A_SOT-23", "AO3400A",
     {"3": "CHARGE_LED_CATHODE", "2": "CHARGER_STATUS", "1": "CHARGER_FAULT"},
     "power", "C20917", "AO3400A", "Alpha & Omega", place=(20.06, 24.02, 90),
     description="Switches the charge light off while STAT1 reports a fault")
passive("R49", R_100K, "VBUS", "CHARGER_STATUS", "power", (13.4, 21.9, 0),
        description="Pull-up of STAT2 for the expander input")
passive("R50", R_10K, "VBUS", "USB_POWER_SENSE", "power", (13.2, 20.6, 0))
passive("R51", R_15K, "USB_POWER_SENSE", GND, "power", (14.83, 20.7, 90),
        description="Divides VBUS to 3.0 V at 5.0 V for the expander input; low enough that the reverse current of D6 "
                    "on the cell does not lift the sense input")
part("D2", "LTST-S270KGKT", "LTST-S270KGKT", "LTST-S270KGKT", {"2": "CHARGE_LED_ANODE", "1": "CHARGE_LED_CATHODE"},
     "power", "C125113", "LTST-S270KGKT", "Lite-On", place=(2.12, 15.0, 90))
part("J3", "Conn_01x02", "B2B-PH-K-S", "B2B-PH-K-S",
     {"1": "CELL_POSITIVE", "2": GND}, "power", "C131337", "B2B-PH-K-S(LF)(SN)", "JST", assembly=HAND,
     place=(4.85, 14.07, 90), bottom=True,
     description="Cell plug from below, through hole, hand-soldered after assembly")
part("Q3", "AO3401A", "AO3401A_SOT-23", "AO3401A",
     {"3": "CELL_POSITIVE", "2": "VBAT_PROTECTED", "1": "CELL_PROTECTION_GATE"},
     "power", "C15127", "AO3401A", "Alpha & Omega", place=(8.68, 14.98, 0),
     description="Reverse-polarity protection of the cell input")
passive("R17", R_0, "CELL_PROTECTION_GATE", GND, "power", (8.83, 18.24, 90),
        description="Ties the gate of Q3 to GND, so that a reversed cell plugged in cannot pull the gate below GND")
part("Q7", "MMBT3904", "MMBT3904_SOT-23", "MMBT3904",
     {"1": "CELL_REVERSED_BASE", "2": "CELL_REVERSED_EMITTER", "3": "CELL_REVERSED"},
     "power", "C20526", "MMBT3904", "Jiangsu Changjing", place=(36.95, 10.45, 270),
     description="Conducts while the cell is plugged in reversed and then holds Q4, and with it charging, off")
passive("R75", R_4K7, "CELL_POSITIVE", "CELL_REVERSED_EMITTER", "power", (10.1, 11.7, 0),
        description="Connects the emitter of Q7 to the cell input; limits the current a reversed cell drives into the detector")
passive("R73", R_47K, "CELL_REVERSED_BASE", GND, "power", (38.65, 7.7, 0),
        description="Base current of Q7 from a reversed cell")
passive("R74", R_51K, "CHARGE_TEMPERATURE_OK", "CELL_REVERSED", "power", (56.95, 8.3, 180),
        description="Pulls the gate of Q4 below its threshold while Q7 conducts")
part("D7", "BAT54C", "BAT54C_SOT-23", "BAT54C", {"1": GND, "2": None, "3": "CHARGE_TEMPERATURE_OK"},
     "power", "C37704", "BAT54C,215", "Nexperia", place=(53.05, 8.6, 90),
     description="Holds the gate of Q4 and OUTA of U14 above -0.3 V while R74 pulls towards a reversed cell")
part("D8", "BAT54C", "BAT54C_SOT-23", "BAT54C", {"1": GND, "2": None, "3": "VBAT"},
     "power", "C37704", "BAT54C,215", "Nexperia", place=(17.1, 32.3, 0),
     description="Holds VBAT above -0.3 V against the drain leakage of Q3 from a reversed cell")
part("JP1", "SolderJumper_2_Bridged", "SolderJumper_2", "Jumper", {"1": "VBAT_PROTECTED", "2": "VBAT"},
     "power", assembly=NONE, place=(12.86, 11.59, 0),
     description="Cell-line link: cut to measure the cell current or to isolate the cell")
part("U4", "MAX17048", "MAX17048_TDFN-8", "MAX17048G+T10",
     {"2": "VBAT", "3": "VBAT", "1": GND, "4": GND, "6": GND, "9": GND, "5": "FUEL_GAUGE_ALERT",
      "7": "I2C_CLOCK", "8": "I2C_DATA"},
     "power", "C2682616", "MAX17048G+T10", "Analog Devices", place=(12.4, 18.6, 0))
passive("C4", C_100N, "VBAT", GND, "power", (12.4, 16.4, 0))
passive("R7", R_10K, "FUEL_GAUGE_ALERT", "3V3", "power", (14.9, 18.6, -90))
part("U5", "TPS63802", "TPS63802_VSON-10", "TPS63802DLAR",
     {"10": "VSYS", "2": "CONVERTER_MODE", "1": "BUCK_ENABLE", "3": GND, "8": GND, "9": "BUCK_SWITCH_INPUT",
      "7": "BUCK_SWITCH_OUTPUT", "6": "3V3_CONVERTER", "4": "BUCK_FEEDBACK", "5": "MODULE_ENABLE"},
     "power", "C2845237", "TPS63802DLAR", "Texas Instruments", place=(30.0, 28.5, 0))
passive("C5", C_22U_0603, "VSYS", GND, "power", (30.04, 31.2, 180),
        description="Converter input: keeps 5.75 uF at 4.5 V (DC bias and -20 %), above the 4 uF minimum")
part("L1", "L", "L_1008", "0.47uH", {"1": "BUCK_SWITCH_INPUT", "2": "BUCK_SWITCH_OUTPUT"},
     "power", "C703140", "DFE252012F-R47M=P2", "Murata", place=(32.95, 28.25, -90))
passive("C6", C_22U_0603, "3V3_CONVERTER", GND, "power", (30.04, 25.8, 180))
passive("C7", C_22U_0603, "3V3_CONVERTER", GND, "power", (26.84, 26.38, 0))
passive("R8", R_511K, "3V3_CONVERTER", "BUCK_FEEDBACK", "power", (24.6, 26.6, 90))
part("JP2", "SolderJumper_2_Bridged", "SolderJumper_2", "Jumper", {"1": "3V3_CONVERTER", "2": "3V3"},
     "power", assembly=NONE, place=(32.08, 33.4, 0),
     description="3.3 V rail link: cut to isolate the loads or to measure their current")
part("JP3", "SolderJumper_3_Bridged12", "SolderJumper_3", "Jumper", {"1": "VSYS", "2": "CONVERTER_MODE", "3": GND},
     "power", assembly=NONE, place=(25.56, 29.07, 0),
     description="TPS63802 MODE: bridged 1-2 for forced PWM; cut and bridge 2-3 for power-save mode")
passive("R9", R_91K, "BUCK_FEEDBACK", GND, "power", (27.0, 24.0, 90))
part("Q1", "AO3401A", "AO3401A_SOT-23", "AO3401A",
     {"2": "VSYS", "3": "BUCK_ENABLE_SWITCH", "1": "POWER_BUTTON_GATE"},
     "power", "C15127", "AO3401A", "Alpha & Omega", place=(41.87, 26.01, 90),
     description="Power switch-on: Start/Stop pulls the gate low and enables the buck-boost")
passive("R10", R_10K, "VSYS", "POWER_BUTTON_GATE", "power", (43.08, 30.05, -90),
        description="Holds the gate of Q1 at VSYS against the reverse current of D3")
passive("R11", R_100K, "BUCK_ENABLE", GND, "power", (44.0, 26.2, 90))
part("D6", "BAT54C", "BAT54C_SOT-23", "BAT54C", {"1": "BUCK_ENABLE_USB", "2": "BUCK_ENABLE_LATCH", "3": "BUCK_ENABLE"},
     "power", "C37704", "BAT54C,215", "Nexperia", place=(23.0, 32.0, 0),
     description="Diode-OR of USB power and the power latch onto the buck-boost enable")
passive("R46", R_10K, "VBUS", "BUCK_ENABLE_USB", "power", (26.0, 31.0, 180),
        description="Limits the current from VBUS into the enable node")
passive("R47", R_10K, "BUCK_ENABLE_SWITCH", "BUCK_ENABLE_LATCH", "power", (37.27, 29.0, 180),
        description="Limits the latch current into the enable node, so that U17 can pull EN low")
part("U17", "TPS3420", "TPS3420_SON-6", "TPS3420DDRYR",
     {"1": "POWER_KILL", "2": GND, "3": "START_STOP_SWITCH", "4": "VSYS", "5": "VSYS", "6": GND},
     "power", "C1848416", "TPS3420DDRYR", "Texas Instruments", place=(40.98, 23.31, 0),
     description="Forced switch-off: Start/Stop held for 12.5 s (10 to 15 s) pulls EN low until released")
passive("R48", R_1K, "POWER_KILL", "BUCK_ENABLE", "power", (44.13, 24.11, 90),
        description="Limits the sink current of U17 into the enable node and C8")
passive("C36", C_100N, "VSYS", GND, "power", (39.7, 25.9, 90))
passive("R39", R_100, "BUCK_ENABLE", "BUCK_ENABLE_HOLD", "power", (43.4, 28.4, 0),
        description="Limits the current that charges C8 from VSYS when Q1 switches on")
passive("C8", C_22U_25V, "BUCK_ENABLE_HOLD", GND, "power", (46.1, 28.4, 0))
part("Q2", "AO3400A", "AO3400A_SOT-23", "AO3400A",
     {"3": "POWER_BUTTON_GATE", "2": GND, "1": "POWER_HOLD"},
     "power", "C20917", "AO3400A", "Alpha & Omega", place=(24.68, 23.95, 0),
     description="Power hold: the firmware keeps the gate of Q1 low")
passive("R12", R_100K, "POWER_HOLD", GND, "power", (43.0, 22.4, 90))
part("D3", "BAT54C", "BAT54C_SOT-23", "BAT54C",
     {"3": "START_STOP_SWITCH", "1": "START_STOP_BUTTON", "2": "POWER_BUTTON_GATE"},
     "power", "C37704", "BAT54C,215", "Nexperia", place=(37.17, 26.7, 0),
     description="Separates the Start/Stop GPIO (3.3 V) from the power switch gate (VSYS)")
part("FB1", "FerriteBead", "L_0603", "120R@100MHz", {"1": "3V3", "2": "3V3_AUDIO"}, "power",
     "C14709", "BLM18PG121SN1D", "Murata", place=(41.88, 20.29, 0))
part("FB2", "FerriteBead", "L_0603", "120R@100MHz", {"1": "3V3", "2": "3V3_MICROPHONE"}, "power",
     "C14709", "BLM18PG121SN1D", "Murata", place=(59.0, 12.0, 0))
part("U6", "TLV75518", "TLV75518_SOT-23-5", "TLV75518PDBVR",
     {"1": "3V3", "3": "3V3", "2": GND, "5": "1V8", "4": None},
     "power", "C2877863", "TLV75518PDBVR", "Texas Instruments", place=(46.25, 3.71, 0))
passive("C9", C_1U_25V, "3V3", GND, "power", (49.1, 3.2, 0))
passive("C10", C_1U_25V, "1V8", GND, "power", (43.45, 3.51, 180))

# ---------------------------------------------------------------- MCU
part("U1", "ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1-N16R8",
     {"1": GND, "40": GND, "41": GND, "2": "3V3", "3": "MODULE_ENABLE",
      "4": "MICROPHONE_CLOCK", "5": "MICROPHONE_WORD_SELECT", "6": "MICROPHONE_DATA",
      "7": "VOLUME_LEFT_A", "8": "XTAL_32K_P", "9": "XTAL_32K_N", "10": "START_STOP_LIGHT",
      "11": "FILTER_RAW", "12": "DAC_MASTER_CLOCK_MCU", "13": "USB_DATA_MINUS_MODULE", "14": "USB_DATA_PLUS_MODULE",
      "15": "START_STOP_BUTTON", "16": "POWER_HOLD", "17": "I2C_DATA", "18": "I2C_CLOCK", "19": "DISPLAY_DATA_MCU",
      "20": "DISPLAY_CLOCK_MCU", "21": "DISPLAY_DATA_COMMAND", "22": "STATUS_BLUE", "23": "FILTER_MURMUR",
      "24": "STATUS_GREEN", "25": "STATUS_RED", "26": "DAC_RESET", "27": "BOOT",
      "28": None, "29": None, "30": None, "31": "DISPLAY_BACKLIGHT_MCU", "32": "VOLUME_LEFT_B",
      "33": "DAC_BIT_CLOCK", "34": "DAC_WORD_CLOCK", "35": "DAC_DATA", "36": "UART_RECEIVE",
      "37": "UART_TRANSMIT", "38": "VOLUME_RIGHT_B", "39": "VOLUME_RIGHT_A"},
     "mcu", "C2913202", "ESP32-S3-WROOM-1-N16R8", "Espressif", place=(103.91, 18.0, -90))
passive("C11", C_22U_0603, "3V3", GND, "mcu", (111.6, 29.4, 90))
passive("C12", C_100N, "3V3", GND, "mcu", (112.9, 29.0, 90))
passive("R13", R_10K, "3V3", "MODULE_ENABLE", "mcu", (108.9, 29.0, 90))
part("Y1", "Crystal", "FC-135_3215", "32.768kHz 12.5pF", {"1": "XTAL_32K_N", "2": "XTAL_32K_P"},
     "mcu", "C32346", "Q13FC13500004", "Seiko Epson", place=(103.3, 30.2, 0),
     description="RTC crystal 32.768 kHz, CL 12.5 pF, ESR at most 70 kOhm")
passive("C33", C_18P, "XTAL_32K_N", GND, "mcu", (102.05, 32.4, 90))
passive("C34", C_18P, "XTAL_32K_P", GND, "mcu", (104.55, 32.4, 90))
passive("R78", R_1K, "MODULE_ENABLE", "MODULE_ENABLE_DELAY", "mcu", (110.2, 29.0, 90),
        description="Limits the current of C13 into the power-good output of U5 and into S4")
passive("C13", C_1U_25V, "MODULE_ENABLE_DELAY", GND, "mcu", (110.2, 30.9, 90))
passive("R14", R_10K, "3V3", "BOOT", "mcu", (101.0, 7.0, 90))
part("S3", "TS-1187A", "TS-1187A", "TS-1187A-B-A-B", {"1": "BOOT", "2": "BOOT", "3": GND, "4": GND},
     "mcu", "C318884", "TS-1187A-B-A-B", "XKB Connection", place=(26.3, 5.0, 0))
part("S4", "TS-1187A", "TS-1187A", "TS-1187A-B-A-B", {"1": "MODULE_ENABLE", "2": "MODULE_ENABLE", "3": GND, "4": GND},
     "mcu", "C318884", "TS-1187A-B-A-B", "XKB Connection", place=(34.9, 4.8, 90))
passive("R15", R_22, "USB_DATA_MINUS", "USB_DATA_MINUS_MODULE", "mcu", (91.0, 27.6, 0))
passive("R16", R_22, "USB_DATA_PLUS", "USB_DATA_PLUS_MODULE", "mcu", (91.0, 26.2, 0))
passive("R19", R_100K, "DAC_RESET", GND, "mcu", (92.0, 11.0, 0))
passive("R72", R_33, "DAC_MASTER_CLOCK_MCU", "DAC_MASTER_CLOCK", "mcu", (99.9, 28.31, 0),
        description="Series termination of MCLK at the module; rework point for its edge rate")
part("J5", "Conn_02x03", "TC2030-IDC-NL", "TC2030-IDC-NL",
     {"1": "3V3", "2": "MODULE_ENABLE", "3": GND, "4": "BOOT", "5": "DEBUG_UART_TRANSMIT", "6": "DEBUG_UART_RECEIVE"},
     "mcu", assembly=NONE, place=(106.0, 4.0, 0),
     description="Tag-Connect TC2030-IDC-NL programming and console pads")
passive("R79", R_1K, "DEBUG_UART_RECEIVE", "UART_RECEIVE", "mcu", (107.27, 7.0, 90),
        description="Limits the current between J5 and GPIO44 while either side is unpowered")
passive("R80", R_1K, "DEBUG_UART_TRANSMIT", "UART_TRANSMIT", "mcu", (108.6, 7.0, 90),
        description="Limits the current between GPIO43 and J5 while either side is unpowered")

# ---------------------------------------------------------------- audio
part("U7", "TLV320DAC3100", "TLV320DAC3100_VQFN-32", "TLV320DAC3100IRHBR",
     {"1": GND, "2": "3V3", "3": "1V8", "4": None, "5": "DAC_DATA", "6": "DAC_WORD_CLOCK", "7": "DAC_BIT_CLOCK",
      "8": "DAC_MASTER_CLOCK", "9": "I2C_DATA", "10": "I2C_CLOCK", "11": GND, "12": None, "13": None, "14": None,
      "15": None, "16": GND, "17": "3V3_AUDIO", "18": GND, "19": None, "20": GND, "21": "3V3_AUDIO", "22": None,
      "23": None, "24": "3V3_AUDIO", "25": GND, "26": None, "27": "HEADPHONE_LEFT_DRIVER", "28": "3V3_AUDIO",
      "29": GND, "30": "HEADPHONE_RIGHT_DRIVER", "31": "DAC_RESET", "32": None, "33": GND},
     "audio", "C179677", "TLV320DAC3100IRHBR", "Texas Instruments", place=(48.05, 16.93, 0))
passive("C14", C_100N, "3V3", GND, "audio", (46.55, 12.7, -90))
passive("C15", C_10U_0603, "3V3", GND, "audio", (40.52, 9.52, 90))
passive("C16", C_100N, "1V8", GND, "audio", (47.7, 12.7, -90))
passive("C17", C_10U_0603, "1V8", GND, "audio", (52.72, 15.72, 0))
passive("C18", C_100N, "3V3_AUDIO", GND, "audio", (46.15, 21.09, 90))
passive("C19", C_10U_0603, "3V3_AUDIO", GND, "audio", (45.73, 25.18, 90))
passive("C20", C_100N, "3V3_AUDIO", GND, "audio", (47.65, 21.09, 90))
passive("C21", C_10U_0603, "3V3_AUDIO", GND, "audio", (49.72, 21.58, 90))
passive("C22", C_100N, "3V3_AUDIO", GND, "audio", (44.1, 17.6, 90))
passive("C23", C_220U, "HEADPHONE_LEFT_DRIVER", "HEADPHONE_LEFT_COUPLED", "audio", (21.37, 8.74, -90))
passive("C24", C_220U, "HEADPHONE_LEFT_DRIVER", "HEADPHONE_LEFT_COUPLED", "audio", (20.78, 12.4, 180))
passive("C25", C_220U, "HEADPHONE_RIGHT_DRIVER", "HEADPHONE_RIGHT_COUPLED", "audio", (25.57, 11.9, 180))
passive("C26", C_220U, "HEADPHONE_RIGHT_DRIVER", "HEADPHONE_RIGHT_COUPLED", "audio", (27.12, 9.29, 180))
passive("FB3", FERRITE_0402, "HEADPHONE_LEFT_COUPLED", "HEADPHONE_LEFT", "audio", (15.03, 1.08, 180),
        description="Ferrite bead in the left output: keeps clock harmonics on the output off the headphone cable")
passive("FB4", FERRITE_0402, "HEADPHONE_RIGHT_COUPLED", "HEADPHONE_RIGHT", "audio", (13.4, 14.0, 90),
        description="Ferrite bead in the right output: keeps clock harmonics on the output off the headphone cable")
passive("R20", R_3K3, "HEADPHONE_LEFT", GND, "audio", (19.52, 7.43, -90))
passive("R21", R_10K, "HEADPHONE_RIGHT", GND, "audio", (10.0, 12.8, 0))
part("U8", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "HEADPHONE_LEFT", "2": GND},
     "audio", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(12.95, 1.21, 180))
part("U9", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "HEADPHONE_RIGHT", "2": GND},
     "audio", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(7.6, 12.8, 0))
part("J1", "SJ-3524-SMT", "SJ-3524-SMT", "SJ-3524-SMT-TR",
     {"1": GND, "2": "HEADPHONE_LEFT", "3": "HEADPHONE_RIGHT", "4": "HEADPHONE_SWITCH"},
     "audio", "C20182907", "SJ-3524-SMT-TR", "Same Sky", place=(10.1, 7.0, 0))
passive("R22", R_10K, "3V3", "HEADPHONE_SWITCH", "audio", (15.66, 13.05, 180))
passive("R38", R_15K, "HEADPHONE_SWITCH", "HEADPHONE_DETECT", "audio", (23.67, 9.22, 0),
        description="Limits the current of the headphone signal into GPIO11 while no plug is in")
part("D5", "BAT54C", "BAT54C_SOT-23", "BAT54C", {"1": GND, "2": None, "3": "HEADPHONE_DETECT"},
     "audio", "C37704", "BAT54C,215", "Nexperia", place=(20.25, 4.74, 180),
     description="Clamps GPIO11 above -0.3 V while the headphone signal swings below ground; diode 2 is not connected")
passive("R23", R_2K2, "3V3", "I2C_DATA", "audio", (32.6, 10.0, 0))
passive("R24", R_2K2, "3V3", "I2C_CLOCK", "audio", (34.15, 25.6, 0))
# Microphone block: T5848 on its own 1.8 V regulator, behind a fixed-direction translator
part("U10", "T5848", "T5848", "MMICT5848-00-012",
     {"1": "MICROPHONE_WORD_SELECT_1V8", "2": "MICROPHONE_CHANNEL_SELECT", "3": GND, "4": None, "5": None,
      "6": "MICROPHONE_CLOCK_1V8", "7": "1V8_MICROPHONE", "8": "MICROPHONE_DATA_1V8"},
     "audio", "C20344623", "MMICT5848-00-012", "TDK InvenSense", place=(66.63, 18.0, 0),
     description="I2S microphone; WAKE and THSEL open, acoustic activity detection unused")
passive("R71", R_0, "MICROPHONE_CHANNEL_SELECT", GND, "audio", (66.05, 15.5, -90),
        description="LR strap: left slot; moved to 1V8_MICROPHONE for the right slot")
passive("C27", C_100N, "1V8_MICROPHONE", GND, "audio", (63.42, 19.2, 180),
        description="X7R decoupling at microphone pin 7")
part("U20", "TPS7A20", "TPS7A2018_SOT-23-5", "TPS7A2018PDBVR",
     {"1": "3V3_MICROPHONE", "2": GND, "3": "3V3_MICROPHONE", "4": None, "5": "1V8_MICROPHONE"},
     "audio", "C963430", "TPS7A2018PDBVR", "Texas Instruments", place=(62.0, 14.0, 180),
     description="Low-noise 1.8 V supply of the microphone and the A side of U15")
passive("C28", C_1U_25V, "3V3_MICROPHONE", GND, "audio", (62.5, 16.4, 180))
passive("C41", C_1U_25V, "1V8_MICROPHONE", GND, "audio", (64.3, 12.4, 90))
passive("R25", R_10K, "MICROPHONE_DATA_1V8", GND, "audio", (60.4, 23.0, 90),
        description="Discharges SD while the microphone tristates it")
part("U15", "SN74AXC4T774", "SN74AXC4T774_UQFN-16", "SN74AXC4T774RSVR",
     {"14": "1V8_MICROPHONE", "13": "3V3", "8": GND, "7": GND,
      "12": "MICROPHONE_CLOCK_TRANSLATOR", "1": "MICROPHONE_CLOCK_1V8_DRIVER", "15": GND,
      "11": "MICROPHONE_WORD_SELECT_TRANSLATOR", "2": "MICROPHONE_WORD_SELECT_1V8_DRIVER", "16": GND,
      "3": "MICROPHONE_DATA_1V8", "10": "MICROPHONE_DATA_TRANSLATOR", "5": "1V8_MICROPHONE",
      "9": GND, "4": None, "6": GND},
     "audio", "C1849454", "SN74AXC4T774RSVR", "Texas Instruments", place=(70.5, 23.5, 0),
     description="SCK and WS from 3.3 V down to 1.8 V, SD up; channel 4 input B4 tied low")
passive("C37", C_100N, "1V8_MICROPHONE", GND, "audio", (67.95, 23.5, -90))
passive("C38", C_100N, "3V3", GND, "audio", (67.26, 25.45, 90))
passive("R76", R_47, "MICROPHONE_CLOCK_1V8", "MICROPHONE_CLOCK_1V8_DRIVER", "audio", (68.95, 21.75, 0),
        description="Series termination of the 1.8 V microphone clock at U15: keeps the overshoot at U10 inside its 1.98 V rating")
passive("R77", R_47, "MICROPHONE_WORD_SELECT_1V8_DRIVER", "MICROPHONE_WORD_SELECT_1V8", "audio", (70.5, 21.0, 270),
        description="Series termination of the 1.8 V word select at U15: keeps the overshoot at U10 inside its 1.98 V rating")
passive("R68", R_33, "MICROPHONE_CLOCK", "MICROPHONE_CLOCK_TRANSLATOR", "audio", (75.8, 25.12, 180),
        description="Series link of SCK on the 3.3 V side")
passive("R69", R_33, "MICROPHONE_WORD_SELECT", "MICROPHONE_WORD_SELECT_TRANSLATOR", "audio", (75.65, 23.99, 180),
        description="Series link of WS on the 3.3 V side")
passive("R70", R_33, "MICROPHONE_DATA_TRANSLATOR", "MICROPHONE_DATA", "audio", (75.84, 22.85, 0),
        description="Series link of SD on the 3.3 V side")

# ---------------------------------------------------------------- user interface
part("SW1", "TL1240", "TL1240", "TL1240RQ",
     {"1": "START_STOP_SWITCH", "2": "START_STOP_SWITCH", "3": GND, "4": GND, "5": "START_STOP_LED_ANODE", "6": GND},
     "interface", "", "TL1240RQ", "E-Switch", assembly=HAND, place=(78.3, 18.0, 0),
     description="Illuminated Start/Stop, hand-soldered after assembly")
passive("R26", R_330, "START_STOP_LIGHT", "START_STOP_LED_ANODE", "interface", (84.2, 18.0, 90))
passive("R27", R_10K, "3V3", "START_STOP_BUTTON", "interface", (74.0, 22.6, 90))
part("U13", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "START_STOP_SWITCH", "2": GND},
     "interface", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(83.0, 21.6, 0))
part("D1", "LTST-C19HE1WT", "LTST-C19HE1WT", "LTST-C19HE1WT",
     {"4": "3V3", "1": "STATUS_RED_CATHODE", "2": "STATUS_GREEN_CATHODE", "3": "STATUS_BLUE_CATHODE"},
     "interface", "C458749", "LTST-C19HE1WT", "Lite-On", place=(10.3, 18.0, 0))
passive("R28", R_330, "STATUS_RED", "STATUS_RED_CATHODE", "interface", (13.99, 16.2, -90))
passive("R29", R_100, "STATUS_GREEN", "STATUS_GREEN_CATHODE", "interface", (7.22, 17.12, 180))
passive("R30", R_100, "STATUS_BLUE", "STATUS_BLUE_CATHODE", "interface", (6.2, 15.45, -90))
part("SW2", "JS203011SCQN", "JS203011SCQN", "JS203011SCQN",
     {"3": GND, "7": GND, "1": "FILTER_RAW", "5": "FILTER_RAW", "2": "FILTER_MURMUR", "6": "FILTER_MURMUR",
      "4": "FILTER_BPM", "8": "FILTER_BPM"},
     "interface", "C2799350", "JS203011SCQN", "C&K", place=(22.3, 18.0, 0),
     description="Filter slide, DP3T with both poles in parallel; terminal 1 towards the rear")
passive("R31", R_10K, "3V3", "FILTER_RAW", "interface", (46.3, 23.0, 0))
passive("R32", R_10K, "3V3", "FILTER_MURMUR", "interface", (52.3, 23.0, 0))
passive("R33", R_10K, "3V3", "FILTER_BPM", "interface", (54.3, 23.0, 0))
part("U12", "SRV05-4", "SRV05-4_SOT-23-6", "SRV05-4",
     {"1": "FILTER_RAW", "3": "FILTER_MURMUR", "4": "FILTER_BPM", "6": "START_STOP_BUTTON", "2": GND, "5": "3V3"},
     "interface", "C85364", "SRV05-4-P-T7", "ProTek Devices", place=(49.37, 25.14, 0))
part("E1", "EC05E1220401", "EC05E1220401", "EC05E1220401",
     {"A": "VOLUME_LEFT_A", "B": "VOLUME_LEFT_B", "C": GND, "4": GND, "5": GND},
     "interface", "C116648", "EC05E1220401", "Alps Alpine", place=(82.3, 31.43, 0))
part("E2", "EC05E1220401", "EC05E1220401", "EC05E1220401",
     {"A": "VOLUME_RIGHT_A", "B": "VOLUME_RIGHT_B", "C": GND, "4": GND, "5": GND},
     "interface", "C116648", "EC05E1220401", "Alps Alpine", place=(82.3, 4.57, 180))
passive("R34", R_10K, "3V3", "VOLUME_LEFT_A", "interface", (79.0, 25.4, 90))
passive("R35", R_10K, "3V3", "VOLUME_LEFT_B", "interface", (85.6, 25.4, 90))
passive("C29", C_10N, "VOLUME_LEFT_A", GND, "interface", (80.2, 25.4, 90), assembly=DNP)
passive("C30", C_10N, "VOLUME_LEFT_B", GND, "interface", (84.4, 25.4, 90), assembly=DNP)
passive("R36", R_10K, "3V3", "VOLUME_RIGHT_A", "interface", (85.6, 10.6, 90))
passive("R37", R_10K, "3V3", "VOLUME_RIGHT_B", "interface", (79.0, 10.6, 90))
passive("C31", C_10N, "VOLUME_RIGHT_A", GND, "interface", (84.4, 10.6, 90), assembly=DNP)
passive("C32", C_10N, "VOLUME_RIGHT_B", GND, "interface", (80.2, 10.6, 90), assembly=DNP)
part("U16", "TCA6416A", "TCA6416A_WQFN-24", "TCA6416ARTWR",
     {"1": "FILTER_BPM", "2": "HEADPHONE_DETECT", "3": "FUEL_GAUGE_ALERT", "4": "CHARGER_FAULT", "5": "CHARGER_STATUS",
      "6": "USB_POWER_SENSE", "7": "DISPLAY_RESET", "8": "DISPLAY_CHIP_SELECT", "9": GND, "10": None,
      "11": None, "12": None, "13": None, "14": None, "15": None, "16": None, "17": None,
      "18": GND, "19": "I2C_CLOCK", "20": "I2C_DATA", "21": "3V3", "22": "EXPANDER_INTERRUPT", "23": "3V3",
      "24": "EXPANDER_RESET", "25": GND},
     "interface", "C182336", "TCA6416ARTWR", "Texas Instruments", place=(56.96, 18.55, 0),
     description="I2C expander at 0x20: charger and USB status, jack, gauge alert, BPM contact, display reset and select")
passive("C39", C_100N, "3V3", GND, "interface", (56.75, 22.9, 90))
passive("R58", R_10K, "3V3", "EXPANDER_INTERRUPT", "interface", (57.37, 24.55, 0))
passive("R59", R_10K, "3V3", "EXPANDER_RESET", "interface", (58.13, 28.31, 0))
part("J4", "Conn_01x08", "Display_WirePads", "Display cable",
     {"1": "DISPLAY_SUPPLY", "2": GND, "3": "DISPLAY_DATA", "4": "DISPLAY_CLOCK", "5": "DISPLAY_CHIP_SELECT",
      "6": "DISPLAY_DATA_COMMAND", "7": "DISPLAY_RESET", "8": "DISPLAY_BACKLIGHT"},
     "interface", assembly=NONE, place=(29.75, 17.45, 0),
     description="Solder pads for the eight wires of the display cable: VCC, GND, DIN, CLK, CS, DC, RST, BL")
passive("R60", R_33, "DISPLAY_DATA_MCU", "DISPLAY_DATA", "interface", (93.4, 19.9, 90),
        description="Damps the edges of the display SPI data line")
passive("R61", R_33, "DISPLAY_CLOCK_MCU", "DISPLAY_CLOCK", "interface", (93.02, 18.27, 180),
        description="Damps the edges of the display SPI clock")
passive("R63", R_0, "3V3", "DISPLAY_SUPPLY", "interface", (44.4, 5.83, 180),
        description="Display supply link: removed to isolate a faulty display")
passive("C40", C_10U_0603, "DISPLAY_SUPPLY", GND, "interface", (48.7, 6.2, 0))
passive("R64", R_0, "DISPLAY_BACKLIGHT_MCU", "DISPLAY_BACKLIGHT", "interface", (100.8, 5.41, 180),
        description="Backlight control link: removed to isolate a faulty backlight")
passive("R65", R_100K, "DISPLAY_BACKLIGHT", GND, "interface", (50.9, 6.0, 90),
        description="Keeps the backlight off until the firmware drives it")
passive("R66", R_100K, "3V3", "DISPLAY_RESET", "interface", (52.49, 5.9, 0),
        description="Keeps the display out of reset while the expander pin is an input; 100 kOhm for the module's TXB0108")
passive("R67", R_100K, "3V3", "DISPLAY_CHIP_SELECT", "interface", (53.92, 4.77, 0),
        description="Keeps the display deselected while the expander pin is an input; 100 kOhm for the module's TXB0108")
passive("C42", C_100N, "3V3", GND, "interface", (88.5, 15.0, 0))
passive("C43", C_100N, "3V3", GND, "interface", (48.46, 27.75, 90))
part("U11", "SRV05-4", "SRV05-4_SOT-23-6", "SRV05-4",
     {"1": "VOLUME_LEFT_A", "3": "VOLUME_LEFT_B", "4": "VOLUME_RIGHT_A", "6": "VOLUME_RIGHT_B", "2": GND, "5": "3V3"},
     "interface", "C85364", "SRV05-4-P-T7", "ProTek Devices", place=(88.5, 18.0, 90))

# ---------------------------------------------------------------- test points (top side, outside the cell keep-out on the bottom)
# Test points: power rails, enable, boot and the console stay on the top side, where the bring-up reaches
# them with the board in the bottom shell; the others sit on the bottom outside the cell bay and the seal land.
for reference, net, place, *bottom in [
    ("TP1", "VBUS", (10.4, 33.0)), ("TP2", "VSYS", (20.0, 33.6)), ("TP3", "VBAT", (13.0, 33.6)),
    ("TP4", "CELL_POSITIVE", (11.72, 14.59)), ("TP5", "3V3", (37.26, 34.28)), ("TP6", "1V8", (42.5, 10.5)),
    ("TP7", GND, (29.23, 34.65)), ("TP8", GND, (46.0, 7.5)), ("TP9", "3V3_AUDIO", (48.2, 8.29)),
    ("TP10", "1V8_MICROPHONE", (57.24, 10.06)), ("TP11", "I2C_DATA", (89.5, 7.5), True), ("TP12", "I2C_CLOCK", (92.0, 8.5), True),
    ("TP13", "MICROPHONE_CLOCK", (80.0, 7.0), True), ("TP14", "MICROPHONE_WORD_SELECT", (83.0, 7.0), True),
    ("TP15", "MICROPHONE_DATA", (86.0, 7.0), True), ("TP16", "DAC_BIT_CLOCK", (89.55, 12.2), True),
    ("TP17", "DAC_WORD_CLOCK", (92.0, 11.5), True), ("TP18", "DAC_DATA", (89.5, 14.4), True),
    ("TP19", "DAC_MASTER_CLOCK", (92.0, 14.5), True), ("TP22", "MODULE_ENABLE", (47.5, 31.0)),
    ("TP23", "BOOT", (50.0, 31.0)), ("TP24", "UART_TRANSMIT", (45.19, 31.24)), ("TP25", "UART_RECEIVE", (52.25, 31.24)),
    ("TP27", "HEADPHONE_LEFT_COUPLED", (83.0, 10.0), True),
    ("TP28", "HEADPHONE_RIGHT_COUPLED", (86.0, 10.0), True), ("TP29", GND, (101.0, 2.0)),
    ("TP30", "BUCK_ENABLE", (45.0, 10.5)), ("TP31", "POWER_BUTTON_GATE", (89.0, 10.0), True),
    ("TP32", "POWER_HOLD", (74.0, 26.0), True), ("TP33", "CHARGER_FAULT", (77.0, 26.0), True),
    ("TP34", "CHARGER_STATUS", (80.0, 26.0), True), ("TP35", "CHARGE_HOT_SET", (57.28, 13.95)),
    ("TP36", "BATTERY_TEMPERATURE", (83.0, 26.0), True), ("TP37", "CHARGE_ENABLE", (86.0, 26.0), True),
    ("TP38", "POWER_KILL", (89.0, 26.0), True), ("TP39", "USB_POWER_SENSE", (74.0, 29.0), True),
    ("TP40", "EXPANDER_INTERRUPT", (77.0, 29.0), True), ("TP41", "3V3_CONVERTER", (35.0, 32.6)),
    ("TP42", "START_STOP_SWITCH", (80.0, 29.0), True), ("TP43", "MICROPHONE_CLOCK_1V8", (83.0, 29.0), True),
    ("TP44", "MICROPHONE_WORD_SELECT_1V8", (86.0, 29.0), True), ("TP45", "MICROPHONE_DATA_1V8", (89.0, 29.0), True),
]:
    test_point(reference, net, place, bool(bottom and bottom[0]))

# Board-only items: mounting holes from the interface contract (section 4), fiducials for assembly
MOUNTING_HOLES = {"H1": (3.8, 32.5), "H2": (68.3, 31.5), "H3": (68.3, 4.5), "H4": (95.8, 31.5), "H5": (95.8, 4.5)}
BATTERY_COVER_BOSS = (3.8, 6.0)
BOSS_KEEPOUT_DIAMETER = 7.4
INSULATED_HOLES = ("H2", "H3", "H4", "H5")  # screws in the insulation path from the chestpiece
INSULATION_KEEPOUT_DIAMETER = 8.0  # no copper on any layer within this diameter around an insulated hole
FIDUCIALS = {"FID1": (8.2, 1.4), "FID2": (111.5, 2.0), "FID3": (43.4, 1.4)}
FIDUCIAL_CLEAR_DIAMETER = 2.6  # the 2 mm mask opening of the fiducial and 0.3 mm around it, free of other copper
ACOUSTIC_HOLE = (67.3, 18.0)
SEAL_LAND_DIAMETER = 10.0
LIGHT_PIPE_NOTCH = (0.0, 1.3, 13.1, 16.9)
CELL_BAY = (7.8, 60.8)  # u range of the cell swelling keep-out on the bottom side
CELL_BAY_RULE_START = 10.0  # the J3 contact tails reach u 9.9, see design-notes.md
WHEEL_CENTRES = [(82.3, 33.5), (82.3, 2.5)]
DISPLAY_FOOT_PADS = [(40.0, 4.65), (40.0, 31.35), (58.6, 4.65), (58.6, 31.35)]  # M2 screw holes of the display module
# Part-free rectangles on the top side (u0, v0, u1, v1): the drop of the display harness beside J4.
DISPLAY_PART_FREE = [(30.5, 12.0, 34.5, 24.0)]
# Height limits on the top side under the display harness and the guide cross bar: (u0, v0, u1, v1, height).
DISPLAY_HEIGHT_LIMITS = [(30.55, 8.0, 43.3, 28.0, 2.2), (38.8, 4.65, 40.3, 31.35, 1.0)]
# Long signals that cross the board; long_signal_copper.py lays them on In2 (L3) before the autorouter.
# In routing order: the DAC lines leave the densest cluster and go first, the slow status lines last.
LONG_SIGNALS = ("DAC_MASTER_CLOCK", "DAC_BIT_CLOCK", "DAC_WORD_CLOCK", "DAC_DATA", "DISPLAY_CLOCK", "DISPLAY_DATA",
                "DISPLAY_DATA_COMMAND", "UART_RECEIVE", "UART_TRANSMIT", "BOOT", "STATUS_RED", "STATUS_GREEN",
                "STATUS_BLUE")
# In2 (L3) carries no track under the converter's switch node and inductor, the microphone and the DAC's
# headphone outputs (u0, v0, u1, v1).
INNER_SIGNAL_KEEPOUTS = [(28.5, 26.5, 34.6, 30.2), (64.5, 16.3, 69.0, 19.7), (44.5, 14.0, 47.0, 20.0)]
DISPLAY_FOOT_PAD_DIAMETER = 5.0  # part-free circles on the top side under the display spacers
DISPLAY_SCREW_HOLE = 2.2  # plain NPTH for M2 ultra-low-head screws from the bottom
DISPLAY_SCREW_COPPER_KEEPOUT = 4.9  # on every layer; the screws touch the module standoffs
CELL_BAY_SENSOR_WINDOW = (49.9, 4.9, 53.1, 8.1)  # (u0, v0, u1, v1) under the cell where U14 sits on the bottom
VSYS_PLANE = [(14.5, 20.5), (33.4, 20.5), (33.4, 37.0), (14.5, 37.0)]  # In2 region of VSYS; 3V3 fills the rest
WHEEL_KEEPOUT_RADIUS = 9.5

# Board-level silkscreen texts: (text, u, v, height in mm, bold, parts it labels, side). silkscreen.py moves
# a text to the free place nearest to the parts it labels, or to its anchor (u, v); texts read from the
# bottom edge or from the right edge.
TOP_SIDE, BOTTOM_SIDE = "top", "bottom"
SILKSCREEN_LABELS = [
    (f"DigitalStethoscope rev {REVISION}", 34.0, 18.0, 1.0, False, (), BOTTOM_SIDE),
    ("S/N", 44.0, 1.9, 1.0, False, (), TOP_SIDE),
    ("USB-C", 3.0, 29.5, 1.0, False, ("J2",), TOP_SIDE),
    ("USB-C", 19.0, 32.2, 1.0, False, ("J2",), BOTTOM_SIDE),
    ("BOOT", 26.3, 1.4, 1.0, False, ("S3",), TOP_SIDE),
    ("RESET", 34.3, 1.4, 1.0, False, ("S4",), TOP_SIDE),
    ("UART0", 104.1, 1.3, 1.0, False, ("J5",), TOP_SIDE),
    ("EN", 47.5, 29.5, 1.0, False, ("TP22",), TOP_SIDE),
    ("IO0", 50.0, 29.5, 1.0, False, ("TP23",), TOP_SIDE),
    ("TX", 52.5, 29.5, 1.0, False, ("TP24",), TOP_SIDE),
    ("RX", 55.0, 29.5, 1.0, False, ("TP25",), TOP_SIDE),
]
# Short labels level with the pads of a part, per reference and pad number: the display cable's wire pads.
PIN_LABELS = {"J4": {"1": "VCC", "2": "GND", "3": "DIN", "4": "CLK", "5": "CS", "6": "DC", "7": "RST", "8": "BL"}}

# 0402 parts whose ground pad lies in the top GND pour while the other pad sits on a 0.15 to 0.25 mm track:
# their ground pad joins the pour through thermal-relief spokes (thermal_relief.py), so that both pads
# reach the solder's melting point together in reflow. Supply decoupling and bulk capacitors, the ESD
# diodes, the board thermistor RT1 and parts that are not placed keep the solid connection.
THERMAL_RELIEF = ("R1", "R2", "R3", "R4", "R9", "R11", "R12", "R17", "R19", "R20", "R21", "R25", "R41", "R42",
                  "R44", "R51", "R65", "R71", "R73", "C13", "C33", "C34")
THERMAL_SPOKE_WIDTH = 0.2  # at least the 0.15 mm signal track on the part's other pad, at the zones' 0.2 mm minimum width
THERMAL_GAP = 0.25

# Parts whose designator must stand on the silkscreen: every part that the hand work after assembly and the
# bring-up in the release README name. board_checks.py fails if one of them has no visible designator.
SILKSCREEN_REQUIRED = ("C3", "C6", "C7", "J1", "J2", "J3", "J4", "J5", "JP1", "JP2", "JP3", "JP4", "Q3", "Q4",
                       "R3", "R5", "R8", "R9", "R25", "R40", "R45", "R79", "R80", "RT2", "SW1", "U10", "U14", "U15",
                       "U17", "TP1", "TP2", "TP5", "TP15", "TP33", "TP34", "TP35", "TP36", "TP37", "TP38", "TP41",
                       "TP43", "TP44", "TP45")
# Designators placed ahead of the other passives: parts that a measurement or a rework at the USB input, the
# converter and the headphone outputs looks for.
SILKSCREEN_PREFERRED = ("C1", "L1", "FB3", "C24")
SERIAL_NUMBER_BOX = (48.8, 1.0, 58.0, 2.0)  # (u0, v0, u1, v1) of the field the serial number is written into

SHEETS = {
    "power": "Power: USB-C, charger, cell, fuel gauge, 3.3 V and 1.8 V",
    "mcu": "ESP32-S3 module, boot and reset, USB, programming pads",
    "audio": "Microphone, headphone DAC and jack",
    "interface": "Start/Stop, status light, filter switch, volume wheels",
    "test": "Test points",
}


def nets() -> dict[str, list[tuple[str, str]]]:
    result: dict[str, list[tuple[str, str]]] = {}
    for item in PARTS:
        for pin, net in item.pins.items():
            if net:
                result.setdefault(net, []).append((item.reference, pin))
    return result


if __name__ == "__main__":
    for name, nodes in sorted(nets().items()):
        flag = "  <-- single" if len(nodes) < 2 else ""
        print(f"{name:28} {len(nodes):3} {flag}")
    print(len(PARTS), "parts")
