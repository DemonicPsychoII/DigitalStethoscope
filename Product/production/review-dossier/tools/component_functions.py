"""What each component of the main board does, grouped by block.

Designators, parts and values come from design.py of the PCB checkout at build time; the
function and key-value texts below follow design.py and design-notes.md. A part that design.py
holds and no row names lands in the block "Other" with its design.py description.
"""

import html
import importlib.util
import sys

# (block, designators, function, key value); an empty key value shows the part value from design.py.
ROWS = [
    ("Connectors", ["J2"], "USB-C receptacle: charging input, firmware flashing and console", "USB 2.0, ≤ 500 mA in"),
    ("Connectors", ["J1"], "3.5 mm stereo jack for headphones or an aux input, with tip switch", "SJ-3524-SMT"),
    ("Connectors", ["J3"], "Cell connector on the bottom side; takes the PHR-2 plug of the Jauch pack", "JST PH, 2 mm pitch"),
    ("Connectors", ["J4"], "Tag-Connect TC2030 pads: 3V3, EN, GND, IO0, TX, RX for programming with the housing open", "copper only"),
    ("Charging", ["U3"], "Linear Li-ion charger with power path: VBUS charges the cell and feeds VSYS", "VBATREG 4.2 V"),
    ("Charging", ["R3"], "Sets the charger input current limit", "ILIM 500 mA"),
    ("Charging", ["R4"], "Sets the charge current: ICHG = 300 A·Ω / RISET", "300 mA"),
    ("Charging", ["C1", "C2", "C3"], "Charger input, VSYS and VBAT capacitors", ""),
    ("Charging", ["RT1"], "NTC on the charger TS input; measures the cell compartment", "10 kΩ, β 3435 K"),
    ("Charging", ["R5"], "Pull-up of the charger fault output STAT1 to GPIO13", "10 kΩ"),
    ("Charging", ["D2", "R6"], "Green side LED, lit while charging; runs from VBUS", "1 kΩ"),
    ("Charging", ["R1", "R2"], "Rd pull-downs on CC1 and CC2: the board is a USB-C sink, so the host supplies 5 V", "5.1 kΩ"),
    ("Fuel gauge", ["U4"], "State of charge of the cell over I2C (address 0x36)", "MAX17048, 0.5 µA in sleep"),
    ("Fuel gauge", ["C4"], "Gauge supply capacitor on VBAT", ""),
    ("Fuel gauge", ["R7"], "Pull-up of the gauge alert line to GPIO12", "10 kΩ"),
    ("Power", ["U5"], "Buck-boost converter: 3.3 V from VSYS down to the 3.0 V cell cut-off, forced PWM", "3.31 V"),
    ("Power", ["L1"], "Buck-boost inductor", "0.47 µH"),
    ("Power", ["R8", "R9"], "Output divider: VOUT = 0.5 V × (1 + 511 kΩ / 91 kΩ)", "3.31 V"),
    ("Power", ["C5", "C6", "C7"], "Converter input and output capacitors", "2 × 22 µF out"),
    ("Power", ["Q1", "R10", "R11"], "Power switch-on: Start/Stop pulls the gate of Q1 low and enables the converter", "EN on at 1.1 V"),
    ("Power", ["Q2", "R12"], "Power hold: GPIO46 keeps the gate of Q1 low while the firmware runs", "100 kΩ pull-down"),
    ("Power", ["D3"], "Separates the Start/Stop GPIO (3.3 V) from the power switch gate (VSYS)", "BAT54C"),
    ("Power", ["R39", "C8"], "EN hold capacitor and its charge current limit: EN stays high about 2.9 s after a press", "100 Ω, 22 µF"),
    ("Power", ["U6", "C9", "C10"], "1.8 V LDO for the DAC core supply DVDD", "1.8 V"),
    ("Power", ["FB1"], "Ferrite between 3V3 and the DAC analogue supply 3V3_AUDIO", "120 Ω at 100 MHz"),
    ("Power", ["FB2"], "Ferrite between 3V3 and the microphone supply 3V3_MICROPHONE", "120 Ω at 100 MHz"),
    ("MCU", ["U1"], "ESP32-S3 module: filters, heart rate, Wi-Fi to the FHIR server, USB Serial/JTAG", "16 MB flash, 8 MB PSRAM"),
    ("MCU", ["C11", "C12"], "Module supply decoupling at pin 2", "22 µF + 100 nF"),
    ("MCU", ["R13", "C13"], "EN reset RC; the converter's PG also holds EN low until 3V3 is up", "10 kΩ, 1 µF"),
    ("MCU", ["Y1", "C33", "C34"], "32.768 kHz crystal for the RTC slow clock on GPIO15/16", "CL 12.5 pF, 18 pF loads"),
    ("MCU", ["S3", "R14"], "BOOT button and GPIO0 pull-up: download mode while pressed at reset", "10 kΩ"),
    ("MCU", ["S4"], "RESET button on EN", ""),
    ("MCU", ["R15", "R16"], "USB D− and D+ series resistors at the module", "22 Ω"),
    ("MCU", ["R23", "R24"], "I2C pull-ups of the DAC and fuel-gauge bus", "4.7 kΩ"),
    ("Audio in", ["U10"], "I2S MEMS microphone over the Ø0.8 mm acoustic hole under the chestpiece adapter", "ICS-43434, left slot"),
    ("Audio in", ["C27", "C28"], "Microphone supply decoupling behind FB2", "100 nF + 1 µF"),
    ("Audio in", ["R25"], "Pull-down of the microphone data line", "100 kΩ"),
    ("Audio out", ["U7"], "Headphone DAC with amplifier, I2S1 audio, I2C control (0x18)", "TLV320DAC3100"),
    ("Audio out", ["C14", "C15", "C16", "C17", "C18", "C19", "C20", "C21", "C22"], "DAC supply decoupling: 100 nF + 10 µF per supply", ""),
    ("Audio out", ["C23", "C24", "C25", "C26"], "AC coupling of the headphone outputs, two per channel", "2 × 220 µF, fc 23 Hz into 32 Ω"),
    ("Audio out", ["R20", "R21"], "DC bleed of tip (left) and ring (right) to GND", "1 kΩ, 10 kΩ"),
    ("Audio out", ["R22", "R38"], "Jack detect: tip switch pull-up and series resistor to GPIO11", "10 kΩ, 15 kΩ"),
    ("Audio out", ["R19"], "Holds the DAC in reset until GPIO45 releases it", "100 kΩ"),
    ("UI", ["SW1"], "Start/Stop button with red ring light; also switches the device on", "TL1240RQ, hand-soldered"),
    ("UI", ["R26"], "Series resistor of the Start/Stop light on GPIO17", "330 Ω"),
    ("UI", ["R27"], "Pull-up of the Start/Stop line GPIO3", "10 kΩ"),
    ("UI", ["D1"], "RGB status light under the PLP2-375 light pipe, common anode on 3V3", "LTST-C19HE1WT"),
    ("UI", ["R28", "R29", "R30"], "Status light cathode resistors red, green, blue (LEDC PWM)", "330 Ω, 100 Ω, 100 Ω"),
    ("UI", ["SW2"], "Filter slide Raw / Murmur / BPM, both poles in parallel", "DP3T"),
    ("UI", ["R31", "R32", "R33"], "Pull-ups of the three filter lines", "10 kΩ"),
    ("UI", ["E1", "E2"], "Left and right volume wheels: 12-detent encoders read by PCNT units 0 and 1", "hand-soldered"),
    ("UI", ["R34", "R35", "R36", "R37", "C29", "C30", "C31", "C32"], "Encoder pull-ups and 0.1 ms debounce RC", "10 kΩ, 10 nF"),
    ("Protection", ["U2"], "ESD protection of the USB data pair and VBUS", "USBLC6-2SC6"),
    ("Protection", ["D4"], "VBUS surge clamp; 12 V stand-off leaves 5 V and 9 V chargers alone", "19.9 V clamp"),
    ("Protection", ["Q3", "R17"], "Reverse-polarity protection of the hand-crimped cell plug", "AO3401A"),
    ("Protection", ["U8", "U9"], "ESD protection of headphone tip and ring", "TPD1E10B06"),
    ("Protection", ["U13"], "Bidirectional ESD protection of the Start/Stop contact, which also reaches VSYS", "TPD1E10B06"),
    ("Protection", ["U11", "U12"], "ESD arrays on the encoder lines and on the filter and Start/Stop GPIOs", "SRV05-4"),
    ("Protection", ["D5"], "Clamps GPIO11 above −0.3 V while the headphone signal swings below ground", "BAT54C, one diode"),
]
BLOCK_ORDER = ["Power", "Charging", "Fuel gauge", "MCU", "Audio in", "Audio out", "UI", "Protection", "Connectors", "Test", "Other"]


def load_design(pcb_product):
    path = pcb_product / "hardware/kicad/generator/design.py"
    specification = importlib.util.spec_from_file_location("pcb_design", path)
    module = importlib.util.module_from_spec(specification)
    sys.modules["pcb_design"] = module
    specification.loader.exec_module(module)
    return module


def build(pcb_product, table):
    design = load_design(pcb_product)
    parts = {item.reference: item for item in design.PARTS}
    named = set()
    rows = []
    for block, references, function, key_value in ROWS:
        present = [reference for reference in references if reference in parts]
        if not present:
            continue
        named.update(present)
        part_names = sorted({parts[reference].manufacturer_part or parts[reference].value for reference in present})
        values = sorted({parts[reference].value for reference in present})
        rows.append((block, present, " / ".join(part_names), function, key_value or ", ".join(values)))
    test_points = sorted((reference for reference in parts if reference.startswith("TP")), key=lambda name: int(name[2:]))
    if test_points:
        named.update(test_points)
        rows.append(("Test", test_points, "1.0 mm test pads", "Probe points of the rails, buses and UART: "
                     + ", ".join(sorted({parts[reference].value for reference in test_points})), "top side, copper only"))
    for reference in sorted(set(parts) - named):
        item = parts[reference]
        rows.append(("Other", [reference], item.manufacturer_part or item.value, item.description or "no description in design.py", item.value))
    rows.sort(key=lambda row: BLOCK_ORDER.index(row[0]))
    output = [[html.escape(block), html.escape(", ".join(references)), html.escape(part), html.escape(function), html.escape(key_value)]
              for block, references, part, function, key_value in rows]
    return table(["Block", "Designators", "Part", "Function", "Key value"], output, "compact stack components"), len(parts)
