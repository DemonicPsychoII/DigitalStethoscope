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
R_1K = ("R", "R_0402", "1k", "C11702", "0402WGF1001TCE", "UNI-ROYAL")
R_18K = ("R", "R_0402", "18k", "C25762", "0402WGF1802TCE", "UNI-ROYAL")
R_15K = ("R", "R_0402", "15k", "C25756", "0402WGF1502TCE", "UNI-ROYAL")
R_22 = ("R", "R_0402", "22", "C25092", "0402WGF220JTCE", "UNI-ROYAL")
R_330 = ("R", "R_0402", "330", "C25104", "0402WGF3300TCE", "UNI-ROYAL")
R_100 = ("R", "R_0402", "100", "C25076", "0402WGF1000TCE", "UNI-ROYAL")
R_511K = ("R", "R_0402", "511k", "C64042", "0402WGF5113TCE", "UNI-ROYAL")
R_91K = ("R", "R_0402", "91k", "C4147", "0402WGF9102TCE", "UNI-ROYAL")
R_680 = ("R", "R_0402", "680", "C25130", "0402WGF6800TCE", "UNI-ROYAL")
R_2K4 = ("R", "R_0402", "2.4k", "C25882", "0402WGF2401TCE", "UNI-ROYAL")
R_1K87 = ("R", "R_0402", "1.87k", "C270633", "0402WGF1871TCE", "UNI-ROYAL")
R_90K9 = ("R", "R_0402", "90.9k", "C26989", "0402WGF9092TCE", "UNI-ROYAL")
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


def passive(reference, kind, net_1, net_2, sheet, place, description=""):
    symbol, footprint, value, lcsc, manufacturer_part, manufacturer = kind
    part(reference, symbol, footprint, value, {"1": net_1, "2": net_2}, sheet, lcsc, manufacturer_part,
         manufacturer, SMT, place, description=description)


def test_point(reference, net, place):
    part(reference, "TestPoint", "TestPoint_D1.0", net, {"1": net}, "test", assembly=NONE, place=place)


GND = "GND"

# ---------------------------------------------------------------- power
part("J2", "USB4105-GF-A", "USB4105-GF-A", "USB4105-GF-A",
     {"A1": GND, "A12": GND, "B1": GND, "B12": GND, "1": GND, "2": GND, "3": GND, "4": GND,
      "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS", "A5": "USB_CC1", "B5": "USB_CC2",
      "A6": "USB_DATA_PLUS", "B6": "USB_DATA_PLUS", "A7": "USB_DATA_MINUS", "B7": "USB_DATA_MINUS",
      "A8": None, "B8": None},
     "power", "C3020560", "USB4105-GF-A", "GCT", place=(5.12, 23.5, -90))
passive("R1", R_5K1, "USB_CC1", GND, "power", (9.0, 27.7, 0))
passive("R2", R_5K1, "USB_CC2", GND, "power", (9.0, 20.4, 0))
part("U2", "USBLC6-2SC6", "USBLC6_SOT-23-6", "USBLC6-2SC6",
     {"1": "USB_DATA_MINUS", "6": "USB_DATA_MINUS", "3": "USB_DATA_PLUS", "4": "USB_DATA_PLUS", "2": GND, "5": "VBUS"},
     "power", "C7519", "USBLC6-2SC6", "STMicroelectronics", place=(10.4, 23.5, -90))
part("D4", "SMF12A", "SMF12A_SOD-123F", "SMF12A", {"1": "VBUS", "2": GND},
     "power", "C123800", "SMF12A", "MDD", place=(10.3, 30.0, 0))
part("U3", "BQ25185", "BQ25185_WSON-10", "BQ25185DLHR",
     {"10": "VBUS", "1": "VSYS", "2": "VBAT", "3": "CHARGE_LED_CATHODE", "4": "CHARGE_ENABLE", "5": GND,
      "6": "BATTERY_TEMPERATURE", "7": "CHARGER_INPUT_LIMIT", "8": "CHARGER_CURRENT_SET", "9": "CHARGER_FAULT", "11": GND},
     "power", "C19725033", "BQ25185DLHR", "Texas Instruments", place=(16.5, 27.6, 0))
passive("C1", C_1U_25V, "VBUS", GND, "power", (12.9, 27.6, 90))
passive("C2", C_10U_25V, "VSYS", GND, "power", (16.5, 31.6, 0))
passive("C3", C_10U_25V, "VBAT", GND, "power", (20.6, 27.6, 90))
passive("R3", R_18K, "CHARGER_INPUT_LIMIT", GND, "power", (15.0, 23.4, 90))
passive("R4", R_680, "CHARGER_CURRENT_SET", GND, "power", (16.4, 23.4, 90))
passive("R5", R_10K, "CHARGER_FAULT", "3V3", "power", (17.8, 23.4, 90))
part("RT1", "Thermistor_NTC", "R_0402", "10k B3435",
     {"1": "BATTERY_TEMPERATURE_NTC", "2": GND}, "power", "C77131", "NCP15XH103F03RC", "Murata",
     place=(40.0, 16.0, 0), description="Board temperature over the cell bay for the charger TS input")
passive("R40", R_2K4, "BATTERY_TEMPERATURE", "BATTERY_TEMPERATURE_NTC", "power", (39.0, 13.6, 0),
        description="Raises the TS network so that the cold cutoff stays at or above 0 degrees C")
part("U14", "TMP390", "TMP390_SOT-563", "TMP390A2DRLR",
     {"1": "CHARGE_HOT_SET", "2": "CHARGE_COLD_SET", "3": GND, "4": None, "5": "3V3", "6": "CHARGE_TEMPERATURE_OK"},
     "power", "C5219772", "TMP390A2DRLR", "Texas Instruments", place=(57.6, 9.6, 180),
     description="Temperature switch over the cell bay: stops charging above 38 degrees C through CE")
passive("R41", R_1K87, "CHARGE_HOT_SET", GND, "power", (55.4, 10.1, 180),
        description="TMP390 channel A trip at 38 degrees C")
passive("R42", R_90K9, "CHARGE_COLD_SET", GND, "power", (55.4, 9.0, 180),
        description="TMP390 hysteresis 5 degrees C; channel B at -50 degrees C, unused")
passive("C35", C_100N, "3V3", GND, "power", (60.0, 9.6, 0))
passive("R43", R_10K, "3V3", "CHARGE_TEMPERATURE_OK", "power", (60.4, 8.4, 0))
passive("R44", R_100K, "CHARGE_TEMPERATURE_OK", GND, "power", (60.4, 7.0, 0),
        description="Holds Q4 off, and charging off, when R43 is open")
part("Q4", "AO3400A", "AO3400A_SOT-23", "AO3400A",
     {"3": "CHARGE_ENABLE", "2": GND, "1": "CHARGE_TEMPERATURE_OK"},
     "power", "C20917", "AO3400A", "Alpha & Omega", place=(57.7, 6.9, 0),
     description="Enables charging only while U14 reports the cell bay below its trip temperature")
passive("R45", R_100K, "VSYS", "CHARGE_ENABLE", "power", (55.0, 6.2, 0),
        description="Disables charging unless Q4 pulls CE low")
passive("R6", R_1K, "VBUS", "CHARGE_LED_ANODE", "power", (4.8, 17.2, 90))
part("D2", "LTST-S270KGKT", "LTST-S270KGKT", "LTST-S270KGKT", {"2": "CHARGE_LED_ANODE", "1": "CHARGE_LED_CATHODE"},
     "power", "C125113", "LTST-S270KGKT", "Lite-On", place=(2.12, 15.0, 90))
part("J3", "B2B-PH-SM4-TB", "B2B-PH-SM4-TB", "B2B-PH-SM4-TB",
     {"1": "CELL_POSITIVE", "2": GND, "3": GND, "4": GND}, "power", "C160352", "B2B-PH-SM4-TB(LF)(SN)", "JST",
     place=(3.5, 14.075, -90), bottom=True)
part("Q3", "AO3401A", "AO3401A_SOT-23", "AO3401A",
     {"3": "CELL_POSITIVE", "2": "VBAT", "1": "CELL_PROTECTION_GATE"},
     "power", "C15127", "AO3401A", "Alpha & Omega", place=(9.0, 15.6, 0),
     description="Reverse-polarity protection of the cell input")
passive("R17", R_100K, "CELL_PROTECTION_GATE", GND, "power", (9.0, 18.6, 0))
part("U4", "MAX17048", "MAX17048_TDFN-8", "MAX17048G+T10",
     {"2": "VBAT", "3": "VBAT", "1": GND, "4": GND, "6": GND, "9": GND, "5": "FUEL_GAUGE_ALERT",
      "7": "I2C_CLOCK", "8": "I2C_DATA"},
     "power", "C2682616", "MAX17048G+T10", "Analog Devices", place=(12.4, 18.6, 0))
passive("C4", C_100N, "VBAT", GND, "power", (12.4, 16.4, 0))
passive("R7", R_10K, "FUEL_GAUGE_ALERT", "3V3", "power", (14.9, 18.6, 90))
part("U5", "TPS63802", "TPS63802_VSON-10", "TPS63802DLAR",
     {"10": "VSYS", "2": "VSYS", "1": "BUCK_ENABLE", "3": GND, "8": GND, "9": "BUCK_SWITCH_INPUT",
      "7": "BUCK_SWITCH_OUTPUT", "6": "3V3", "4": "BUCK_FEEDBACK", "5": "MODULE_ENABLE"},
     "power", "C2845237", "TPS63802DLAR", "Texas Instruments", place=(30.0, 28.5, 0))
passive("C5", C_10U_0603, "VSYS", GND, "power", (26.6, 28.5, 90))
part("L1", "L", "L_1008", "0.47uH", {"1": "BUCK_SWITCH_INPUT", "2": "BUCK_SWITCH_OUTPUT"},
     "power", "C703140", "DFE252012F-R47M=P2", "Murata", place=(30.0, 32.3, 0))
passive("C6", C_22U_0603, "3V3", GND, "power", (33.6, 28.5, 90))
passive("C7", C_22U_0603, "3V3", GND, "power", (35.1, 28.5, 90))
passive("R8", R_511K, "3V3", "BUCK_FEEDBACK", "power", (32.9, 25.3, 0))
passive("R9", R_91K, "BUCK_FEEDBACK", GND, "power", (30.0, 25.3, 0))
part("Q1", "AO3401A", "AO3401A_SOT-23", "AO3401A",
     {"2": "VSYS", "3": "BUCK_ENABLE_LATCH", "1": "POWER_BUTTON_GATE"},
     "power", "C15127", "AO3401A", "Alpha & Omega", place=(41.0, 26.2, 0),
     description="Power switch-on: Start/Stop pulls the gate low and enables the buck-boost")
passive("R10", R_10K, "VSYS", "POWER_BUTTON_GATE", "power", (41.0, 28.8, 0),
        description="Holds the gate of Q1 at VSYS against the reverse current of D3")
passive("R11", R_100K, "BUCK_ENABLE", GND, "power", (44.0, 26.2, 90))
part("D6", "BAT54C", "BAT54C_SOT-23", "BAT54C", {"1": "BUCK_ENABLE_USB", "2": "BUCK_ENABLE_LATCH", "3": "BUCK_ENABLE"},
     "power", "C37704", "BAT54C,215", "Nexperia", place=(23.0, 32.0, 0),
     description="Diode-OR of USB power and the power latch onto the buck-boost enable")
passive("R46", R_10K, "VBUS", "BUCK_ENABLE_USB", "power", (26.0, 31.0, 180),
        description="Limits the current from VBUS into the enable node")
passive("R39", R_100, "BUCK_ENABLE", "BUCK_ENABLE_HOLD", "power", (43.4, 28.4, 0),
        description="Limits the current that charges C8 from VSYS when Q1 switches on")
passive("C8", C_22U_25V, "BUCK_ENABLE_HOLD", GND, "power", (46.1, 28.4, 0))
part("Q2", "AO3400A", "AO3400A_SOT-23", "AO3400A",
     {"3": "POWER_BUTTON_GATE", "2": GND, "1": "POWER_HOLD"},
     "power", "C20917", "AO3400A", "Alpha & Omega", place=(41.0, 22.4, 0),
     description="Power hold: the firmware keeps the gate of Q1 low")
passive("R12", R_100K, "POWER_HOLD", GND, "power", (43.0, 22.4, 90))
part("D3", "BAT54C", "BAT54C_SOT-23", "BAT54C",
     {"3": "START_STOP_SWITCH", "1": "START_STOP_BUTTON", "2": "POWER_BUTTON_GATE"},
     "power", "C37704", "BAT54C,215", "Nexperia", place=(37.4, 22.4, 0),
     description="Separates the Start/Stop GPIO (3.3 V) from the power switch gate (VSYS)")
part("FB1", "FerriteBead", "L_0603", "120R@100MHz", {"1": "3V3", "2": "3V3_AUDIO"}, "power",
     "C14709", "BLM18PG121SN1D", "Murata", place=(36.6, 16.2, 0))
part("FB2", "FerriteBead", "L_0603", "120R@100MHz", {"1": "3V3", "2": "3V3_MICROPHONE"}, "power",
     "C14709", "BLM18PG121SN1D", "Murata", place=(59.0, 12.0, 0))
part("U6", "TLV75518", "TLV75518_SOT-23-5", "TLV75518PDBVR",
     {"1": "3V3", "3": "3V3", "2": GND, "5": "1V8", "4": None},
     "power", "C2877863", "TLV75518PDBVR", "Texas Instruments", place=(36.4, 10.2, 0))
passive("C9", C_1U_25V, "3V3", GND, "power", (36.2, 13.2, 0))
passive("C10", C_1U_25V, "1V8", GND, "power", (39.0, 10.2, 90))

# ---------------------------------------------------------------- MCU
part("U1", "ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1-N16R8",
     {"1": GND, "40": GND, "41": GND, "2": "3V3", "3": "MODULE_ENABLE",
      "4": "MICROPHONE_CLOCK", "5": "MICROPHONE_WORD_SELECT", "6": "MICROPHONE_DATA",
      "7": "VOLUME_LEFT_A", "8": "XTAL_32K_P", "9": "XTAL_32K_N", "10": "START_STOP_LIGHT",
      "11": "FILTER_RAW", "12": "DAC_MASTER_CLOCK", "13": "USB_DATA_MINUS_MODULE", "14": "USB_DATA_PLUS_MODULE",
      "15": "START_STOP_BUTTON", "16": "POWER_HOLD", "17": "I2C_DATA", "18": "I2C_CLOCK", "19": "HEADPHONE_DETECT",
      "20": "FUEL_GAUGE_ALERT", "21": "CHARGER_FAULT", "22": "STATUS_BLUE", "23": "FILTER_MURMUR",
      "24": "STATUS_GREEN", "25": "STATUS_RED", "26": "DAC_RESET", "27": "BOOT",
      "28": None, "29": None, "30": None, "31": "FILTER_BPM", "32": "VOLUME_LEFT_B",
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
passive("C13", C_1U_25V, "MODULE_ENABLE", GND, "mcu", (110.2, 29.0, 90))
passive("R14", R_10K, "3V3", "BOOT", "mcu", (101.0, 7.0, 90))
part("S3", "TS-1187A", "TS-1187A", "TS-1187A-B-A-B", {"1": "BOOT", "2": "BOOT", "3": GND, "4": GND},
     "mcu", "C318884", "TS-1187A-B-A-B", "XKB Connection", place=(26.3, 5.0, 0))
part("S4", "TS-1187A", "TS-1187A", "TS-1187A-B-A-B", {"1": "MODULE_ENABLE", "2": "MODULE_ENABLE", "3": GND, "4": GND},
     "mcu", "C318884", "TS-1187A-B-A-B", "XKB Connection", place=(34.3, 5.0, 0))
passive("R15", R_22, "USB_DATA_MINUS", "USB_DATA_MINUS_MODULE", "mcu", (91.0, 27.6, 0))
passive("R16", R_22, "USB_DATA_PLUS", "USB_DATA_PLUS_MODULE", "mcu", (91.0, 26.2, 0))
passive("R19", R_100K, "DAC_RESET", GND, "mcu", (92.0, 11.0, 0))
part("J4", "Conn_02x03", "TC2030-IDC-NL", "TC2030-IDC-NL",
     {"1": "3V3", "2": "MODULE_ENABLE", "3": GND, "4": "BOOT", "5": "UART_TRANSMIT", "6": "UART_RECEIVE"},
     "mcu", assembly=NONE, place=(106.0, 4.0, 0),
     description="Tag-Connect TC2030-IDC-NL programming and console pads")

# ---------------------------------------------------------------- audio
part("U7", "TLV320DAC3100", "TLV320DAC3100_VQFN-32", "TLV320DAC3100IRHBR",
     {"1": GND, "2": "3V3", "3": "1V8", "4": None, "5": "DAC_DATA", "6": "DAC_WORD_CLOCK", "7": "DAC_BIT_CLOCK",
      "8": "DAC_MASTER_CLOCK", "9": "I2C_DATA", "10": "I2C_CLOCK", "11": GND, "12": None, "13": None, "14": None,
      "15": None, "16": GND, "17": "3V3_AUDIO", "18": GND, "19": None, "20": GND, "21": "3V3_AUDIO", "22": None,
      "23": None, "24": "3V3_AUDIO", "25": GND, "26": None, "27": "HEADPHONE_LEFT_DRIVER", "28": "3V3_AUDIO",
      "29": GND, "30": "HEADPHONE_RIGHT_DRIVER", "31": "DAC_RESET", "32": None, "33": GND},
     "audio", "C179677", "TLV320DAC3100IRHBR", "Texas Instruments", place=(27.0, 13.6, 0))
passive("C14", C_100N, "3V3", GND, "audio", (21.6, 13.6, 90))
passive("C15", C_10U_0603, "3V3", GND, "audio", (22.8, 19.6, 0))
passive("C16", C_100N, "1V8", GND, "audio", (21.6, 11.2, 90))
passive("C17", C_10U_0603, "1V8", GND, "audio", (31.6, 19.6, 0))
passive("C18", C_100N, "3V3_AUDIO", GND, "audio", (32.4, 14.6, 90))
passive("C19", C_10U_0603, "3V3_AUDIO", GND, "audio", (32.8, 11.4, 90))
passive("C20", C_100N, "3V3_AUDIO", GND, "audio", (25.6, 19.6, 0))
passive("C21", C_10U_0603, "3V3_AUDIO", GND, "audio", (28.4, 19.6, 0))
passive("C22", C_100N, "3V3_AUDIO", GND, "audio", (33.6, 14.6, 90))
passive("C23", C_220U, "HEADPHONE_LEFT_DRIVER", "HEADPHONE_LEFT", "audio", (18.6, 2.0, 0))
passive("C24", C_220U, "HEADPHONE_LEFT_DRIVER", "HEADPHONE_LEFT", "audio", (18.6, 4.5, 0))
passive("C25", C_220U, "HEADPHONE_RIGHT_DRIVER", "HEADPHONE_RIGHT", "audio", (19.3, 14.8, 90))
passive("C26", C_220U, "HEADPHONE_RIGHT_DRIVER", "HEADPHONE_RIGHT", "audio", (16.9, 14.8, 90))
passive("R20", R_1K, "HEADPHONE_LEFT", GND, "audio", (21.6, 3.3, 90))
passive("R21", R_10K, "HEADPHONE_RIGHT", GND, "audio", (10.0, 12.8, 0))
part("U8", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "HEADPHONE_LEFT", "2": GND},
     "audio", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(14.8, 2.0, 90))
part("U9", "TPD1E10B06", "TPD1E10B06_X1SON-2", "TPD1E10B06DPYR", {"1": "HEADPHONE_RIGHT", "2": GND},
     "audio", "C48260", "TPD1E10B06DPYR", "Texas Instruments", place=(7.6, 12.8, 0))
part("J1", "SJ-3524-SMT", "SJ-3524-SMT", "SJ-3524-SMT-TR",
     {"1": GND, "2": "HEADPHONE_LEFT", "3": "HEADPHONE_RIGHT", "4": "HEADPHONE_SWITCH"},
     "audio", "C20182907", "SJ-3524-SMT-TR", "Same Sky", place=(10.1, 7.0, 0))
passive("R22", R_10K, "3V3", "HEADPHONE_SWITCH", "audio", (17.4, 10.6, 0))
passive("R38", R_15K, "HEADPHONE_SWITCH", "HEADPHONE_DETECT", "audio", (19.8, 10.9, 0),
        description="Limits the current of the headphone signal into GPIO11 while no plug is in")
part("D5", "BAT54C", "BAT54C_SOT-23", "BAT54C", {"1": GND, "2": None, "3": "HEADPHONE_DETECT"},
     "audio", "C37704", "BAT54C,215", "Nexperia", place=(20.8, 8.5, 0),
     description="Clamps GPIO11 above -0.3 V while the headphone signal swings below ground; diode 2 is not connected")
passive("R23", R_4K7, "3V3", "I2C_DATA", "audio", (36.6, 18.2, 0))
passive("R24", R_4K7, "3V3", "I2C_CLOCK", "audio", (36.6, 19.4, 0))
part("U10", "ICS-43434", "ICS-43434", "ICS-43434",
     {"1": "MICROPHONE_WORD_SELECT", "2": GND, "3": GND, "4": "MICROPHONE_CLOCK", "5": "3V3_MICROPHONE", "6": "MICROPHONE_DATA"},
     "audio", "C5656610", "ICS-43434", "TDK InvenSense", place=(66.51, 18.0, 0))
passive("C27", C_100N, "3V3_MICROPHONE", GND, "audio", (64.6, 15.6, 0))
passive("C28", C_1U_25V, "3V3_MICROPHONE", GND, "audio", (62.0, 12.0, 90))
passive("R25", R_100K, "MICROPHONE_DATA", GND, "audio", (60.4, 23.0, 90))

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
     "interface", "C458749", "LTST-C19HE1WT", "Lite-On", place=(62.3, 18.0, 0))
passive("R28", R_330, "STATUS_RED", "STATUS_RED_CATHODE", "interface", (59.0, 18.6, 90))
passive("R29", R_100, "STATUS_GREEN", "STATUS_GREEN_CATHODE", "interface", (59.0, 21.2, 90))
passive("R30", R_100, "STATUS_BLUE", "STATUS_BLUE_CATHODE", "interface", (59.0, 15.6, 90))
part("SW2", "JS203011SCQN", "JS203011SCQN", "JS203011SCQN",
     {"3": GND, "7": GND, "1": "FILTER_RAW", "5": "FILTER_RAW", "2": "FILTER_MURMUR", "6": "FILTER_MURMUR",
      "4": "FILTER_BPM", "8": "FILTER_BPM"},
     "interface", "C2799350", "JS203011SCQN", "C&K", place=(50.3, 18.0, 0),
     description="Filter slide, DP3T with both poles in parallel; terminal 1 towards the rear")
passive("R31", R_10K, "3V3", "FILTER_RAW", "interface", (46.3, 23.0, 0))
passive("R32", R_10K, "3V3", "FILTER_MURMUR", "interface", (52.3, 23.0, 0))
passive("R33", R_10K, "3V3", "FILTER_BPM", "interface", (54.3, 23.0, 0))
part("U12", "SRV05-4", "SRV05-4_SOT-23-6", "SRV05-4",
     {"1": "FILTER_RAW", "3": "FILTER_MURMUR", "4": "FILTER_BPM", "6": "START_STOP_BUTTON", "2": GND, "5": "3V3"},
     "interface", "C85364", "SRV05-4-P-T7", "ProTek Devices", place=(49.0, 25.0, 0))
part("E1", "EC05E1220401", "EC05E1220401", "EC05E1220401",
     {"A": "VOLUME_LEFT_A", "B": "VOLUME_LEFT_B", "C": GND, "4": GND, "5": GND},
     "interface", "C116648", "EC05E1220401", "Alps Alpine", assembly=CONSIGNED, place=(82.3, 30.43, 0))
part("E2", "EC05E1220401", "EC05E1220401", "EC05E1220401",
     {"A": "VOLUME_RIGHT_A", "B": "VOLUME_RIGHT_B", "C": GND, "4": GND, "5": GND},
     "interface", "C116648", "EC05E1220401", "Alps Alpine", assembly=CONSIGNED, place=(82.3, 5.57, 180))
passive("R34", R_10K, "3V3", "VOLUME_LEFT_A", "interface", (79.0, 25.4, 90))
passive("R35", R_10K, "3V3", "VOLUME_LEFT_B", "interface", (85.6, 25.4, 90))
passive("C29", C_10N, "VOLUME_LEFT_A", GND, "interface", (80.2, 25.4, 90))
passive("C30", C_10N, "VOLUME_LEFT_B", GND, "interface", (84.4, 25.4, 90))
passive("R36", R_10K, "3V3", "VOLUME_RIGHT_A", "interface", (85.6, 10.6, 90))
passive("R37", R_10K, "3V3", "VOLUME_RIGHT_B", "interface", (79.0, 10.6, 90))
passive("C31", C_10N, "VOLUME_RIGHT_A", GND, "interface", (84.4, 10.6, 90))
passive("C32", C_10N, "VOLUME_RIGHT_B", GND, "interface", (80.2, 10.6, 90))
part("U11", "SRV05-4", "SRV05-4_SOT-23-6", "SRV05-4",
     {"1": "VOLUME_LEFT_A", "3": "VOLUME_LEFT_B", "4": "VOLUME_RIGHT_A", "6": "VOLUME_RIGHT_B", "2": GND, "5": "3V3"},
     "interface", "C85364", "SRV05-4-P-T7", "ProTek Devices", place=(88.5, 18.0, 90))

# ---------------------------------------------------------------- test points (top side, outside the cell keep-out on the bottom)
for reference, net, place in [
    ("TP1", "VBUS", (10.4, 33.0)), ("TP2", "VSYS", (20.0, 33.6)), ("TP3", "VBAT", (13.0, 33.6)),
    ("TP4", "CELL_POSITIVE", (12.4, 13.6)), ("TP5", "3V3", (37.0, 32.6)), ("TP6", "1V8", (42.5, 10.5)),
    ("TP7", GND, (39.5, 32.6)), ("TP8", GND, (46.0, 7.5)), ("TP9", "3V3_AUDIO", (42.5, 13.0)),
    ("TP10", "3V3_MICROPHONE", (56.0, 12.0)), ("TP11", "I2C_DATA", (42.5, 33.5)), ("TP12", "I2C_CLOCK", (45.0, 33.5)),
    ("TP13", "MICROPHONE_CLOCK", (47.5, 33.5)), ("TP14", "MICROPHONE_WORD_SELECT", (50.0, 33.5)),
    ("TP15", "MICROPHONE_DATA", (52.5, 33.5)), ("TP16", "DAC_BIT_CLOCK", (55.0, 33.5)),
    ("TP17", "DAC_WORD_CLOCK", (57.5, 33.5)), ("TP18", "DAC_DATA", (60.0, 33.5)),
    ("TP19", "DAC_MASTER_CLOCK", (62.5, 33.5)), ("TP22", "MODULE_ENABLE", (47.5, 31.0)),
    ("TP23", "BOOT", (50.0, 31.0)), ("TP24", "UART_TRANSMIT", (52.5, 31.0)), ("TP25", "UART_RECEIVE", (55.0, 31.0)),
    ("TP27", "HEADPHONE_LEFT", (41.0, 7.5)),
    ("TP28", "HEADPHONE_RIGHT", (43.5, 7.5)), ("TP29", GND, (100.5, 2.0)),
    ("TP30", "BUCK_ENABLE", (45.0, 10.5)), ("TP31", "POWER_BUTTON_GATE", (47.5, 10.5)),
    ("TP32", "POWER_HOLD", (50.0, 10.5)), ("TP33", "CHARGER_FAULT", (52.5, 10.5)),
    ("TP34", "CHARGE_LED_CATHODE", (52.6, 7.6)), ("TP35", "CHARGE_HOT_SET", (62.6, 9.4)),
]:
    test_point(reference, net, place)

# Board-only items: mounting holes from the interface contract (section 4), fiducials for assembly
MOUNTING_HOLES = {"H1": (3.8, 32.5), "H2": (68.3, 31.5), "H3": (68.3, 4.5), "H4": (95.8, 31.5), "H5": (95.8, 4.5)}
BATTERY_COVER_BOSS = (3.8, 6.0)
BOSS_KEEPOUT_DIAMETER = 7.4
FIDUCIALS = {"FID1": (8.2, 1.4), "FID2": (111.5, 2.0), "FID3": (40.0, 2.0)}
ACOUSTIC_HOLE = (67.3, 18.0)
SEAL_LAND_DIAMETER = 10.0
LIGHT_PIPE_NOTCH = (0.0, 1.3, 13.1, 16.9)
CELL_BAY = (7.8, 60.8)  # u range of the cell swelling keep-out on the bottom side
CELL_BAY_RULE_START = 10.0  # the J3 contact tails reach u 9.9, see design-notes.md
WHEEL_CENTRES = [(82.3, 32.5), (82.3, 3.5)]
WHEEL_KEEPOUT_RADIUS = 9.5

# Board-level silkscreen texts: (text, u, v, height in mm, bold, parts it labels, side). silkscreen.py moves
# a text to the free place nearest to the parts it labels, or to its anchor (u, v); texts read from the
# bottom edge or from the right edge.
TOP_SIDE, BOTTOM_SIDE = "top", "bottom"
SILKSCREEN_LABELS = [
    (f"DigitalStethoscope rev {REVISION}", 34.0, 18.0, 1.0, False, (), BOTTOM_SIDE),
    ("S/N", 44.0, 1.9, 1.0, False, (), TOP_SIDE),
    ("USB-C", 3.0, 29.5, 1.0, False, ("J2",), TOP_SIDE),
    ("USB-C: charge, flash, debug", 19.0, 32.2, 1.0, False, ("J2",), BOTTOM_SIDE),
    ("BOOT", 26.3, 1.4, 1.0, False, ("S3",), TOP_SIDE),
    ("RESET", 34.3, 1.4, 1.0, False, ("S4",), TOP_SIDE),
    ("UART0", 104.1, 1.3, 1.0, False, ("J4",), TOP_SIDE),
    ("EN", 47.5, 29.5, 1.0, False, ("TP22",), TOP_SIDE),
    ("IO0", 50.0, 29.5, 1.0, False, ("TP23",), TOP_SIDE),
    ("TX", 52.5, 29.5, 1.0, False, ("TP24",), TOP_SIDE),
    ("RX", 55.0, 29.5, 1.0, False, ("TP25",), TOP_SIDE),
]
SERIAL_NUMBER_BOX = (45.5, 1.0, 58.0, 2.8)  # (u0, v0, u1, v1) of the field the serial number is written into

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
