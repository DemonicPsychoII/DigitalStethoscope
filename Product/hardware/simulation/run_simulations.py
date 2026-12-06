"""Runs the circuit simulations of the rev-B board in LTspice and checks the results against their limits.

    python run_simulations.py [--ltspice <LTspice.exe>] [--keep <folder>] [--vendor-models <folder>]
                              [--netlists <name.net> ...]

Component values come from the generator's design table (kicad/generator/design.py) and are written into
params.inc together with the data-sheet figures below; the netlists only refer to them. Every netlist runs
once in LTspice batch mode, one at a time, in a temporary folder (or --keep). The .meas results of the logs
are compared with the limits in CHECKS, the calculations in calculated_checks() add the checks that need no
simulation, and one table is printed. The exit code is 1 if a check fails.

--vendor-models names a folder with Texas Instruments' TPS63802 PSpice transient model (TPS63802_TRANS.LIB,
README.md); its licence keeps it out of the repository. With it, converter_startup.net runs as well. The model
writes the XOR of its XNOR2 gate as "^", which LTspice reads as a power; the copy in the work folder states the
same gate as an inequality of the two comparisons. Its scenarios run as separate LTspice runs, because
LTspice writes the measurements of a stepped run only at its end and one scenario takes up to 40 minutes;
their waveform files are deleted after each run. --netlists runs only the named netlists.
"""

from __future__ import annotations

import argparse
import dataclasses
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kicad" / "generator"))
import design  # noqa: E402

LTSPICE_CANDIDATES = [pathlib.Path(r"C:\Program Files\ADI\LTspice\LTspice.exe"),
                      pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ADI" / "LTspice" / "LTspice.exe"]
NETLISTS = ["cell_temperature_monte_carlo.net", "cell_temperature_corners.net", "cell_temperature_faults.net",
            "cell_temperature_hot_switch.net", "converter_enable.net", "power_latch.net", "reverse_cell.net",
            "headphone_frequency_response.net", "headphone_turn_on.net"]
VENDOR_NETLISTS = {"converter_startup.net": "TPS63802_TRANS.LIB"}
VENDOR_SCENARIO_STEP = ".step param scenario 1 6 1"
VENDOR_SCENARIOS = range(1, 7)
XNOR_IN_PSPICE = "{{IF(V(A) > {VTHRESH}  ^  \n+ V(B) > {VTHRESH},{VSS},{VDD})}}"
XNOR_IN_LTSPICE = "{{IF((V(A) > {VTHRESH}) != (V(B) > {VTHRESH}),{VSS},{VDD})}}"

# Sources, cited in README.md:
#   BQ25185   Texas Instruments, BQ25185 data sheet, SLUSF65B, revised August 2026
#   TPS63802  Texas Instruments, TPS63802 data sheet, SLVSEU9D, revised January 2021
#   TPS3420   Texas Instruments, TPS342x data sheet, SBVS211B, revised April 2015
#   TMP390    Texas Instruments, TMP390 data sheet, SBOS904A, revised August 2020
#   MURATA    Murata, NTC Thermistors, Cat. No. R44E-15 (resistance-temperature tables)
#   BAT54C    Nexperia, BAT54C data sheet, 2022-07-01
#   AO3400A   Alpha and Omega Semiconductor, AO3400A data sheet, Rev 3.1, July 2023
#   AO3401A   Alpha and Omega Semiconductor, AO3401A data sheet, Rev 3.1, December 2023
#   GRM31     Murata, GRM31CR60J227ME11 characteristic data, DC bias at 25 C
#   CELL      Jauch, LP103450JH+PCM data sheet, MATD 246520
#   USB2      USB Implementers Forum, Universal Serial Bus Specification Revision 2.0, VBUS at the receptacle
#   DESIGN    Product/hardware/design-notes.md (documented design targets and derivations)
DATASHEET_FIGURES = {
    "its_typical": (38e-6, "BQ25185 §5.5 ITSMR 36.5 / 38 / 39.5 uA"),
    "its_tolerance": (1.5 / 38, "BQ25185 §5.5 ITSMR"),
    "vcold_typical": (1.0075, "BQ25185 §5.5 VCOLD_ENTRY 0.9575 / 1.0075 / 1.0575 V"),
    "vcold_tolerance": (0.05 / 1.0075, "BQ25185 §5.5 VCOLD_ENTRY"),
    "vcold_exit_typical": (0.82, "BQ25185 §5.5 VCOLD_EXIT 0.7775 / 0.82 / 0.86 V"),
    "vcold_exit_tolerance": (0.0425 / 0.82, "BQ25185 §5.5 VCOLD_EXIT, the wider side"),
    "vhot_typical": (0.115, "BQ25185 §5.5 VHOT_ENTRY 0.105 / 0.115 / 0.125 V"),
    "vhot_tolerance": (0.01 / 0.115, "BQ25185 §5.5 VHOT_ENTRY"),
    "resistor_tolerance": (0.01, "1 % resistors of design.py (0402WGF...)"),
    "ntc_r25": (10e3, "MURATA R25 = 10 kohm"),
    "ntc_r25_tolerance": (0.01, "MURATA ...F (R25 +-1 %)"),
    "ntc_b_tolerance": (0.01, "MURATA B25/50 3380 K +-1 %"),
    "tmp390_trip_typical": (38.0, "TMP390 Table 7-1, R41 = 1.87 kohm"),
    "tmp390_trip_tolerance": (1.5, "TMP390 §1, +-1.5 C from 0 to 70 C"),
    "tmp390_hysteresis": (5.0, "TMP390 Table 7-1, R42 = 90.9 kohm"),
    "ce_input_high": (1.3, "BQ25185 §5.5 VIH of CE"),
    "vsys_regulation": (4.5, "BQ25185 §5.5 SYSREG 4.5 V with VIN present"),
    "vbus_minimum": (4.75, "USB2 VBUS 4.75 V minimum"),
    "vbus_maximum": (5.5, "DESIGN, VBUS 5.5 V upper bound of the enable analysis"),
    "n_channel_threshold_minimum": (0.65, "AO3400A VGS(th) minimum"),
    "n_channel_threshold_typical": (1.05, "AO3400A VGS(th) typical"),
    "n_channel_threshold_maximum": (1.45, "AO3400A VGS(th) maximum"),
    "p_channel_threshold_minimum": (-0.5, "AO3401A VGS(th) minimum magnitude"),
    "p_channel_threshold_typical": (-0.9, "AO3401A VGS(th) typical"),
    "p_channel_threshold_maximum": (-1.3, "AO3401A VGS(th) maximum magnitude"),
    "ao3401a_drain_leakage_25": (1e-6, "AO3401A IDSS 1 uA at 25 C"),
    "ao3401a_drain_leakage_55": (5e-6, "AO3401A IDSS 5 uA at TJ = 55 C"),
    "bat54_reverse_current_25": (0.35e-6, "BAT54C Fig. 2, typical IR at 3.3 V, 25 C"),
    "bat54_reverse_current_85": (25e-6, "BAT54C Fig. 2, typical IR at 3.3 V, 85 C"),
    "cell_full": (4.2, "CELL charge voltage 4.2 V"),
    "cell_cut_off": (3.0, "CELL discharge cut-off 3.0 V"),
    "enable_rising_typical": (1.10, "TPS63802 §8.5 VTHR;EN 1.07 / 1.10 / 1.13 V"),
    "enable_falling_typical": (1.00, "TPS63802 §8.5 VTHF;EN 0.97 / 1.00 / 1.03 V"),
    "converter_uvlo_rising": (1.7, "TPS63802 §8.5 UVLO rising 1.6 / 1.7 / 1.79 V"),
    "converter_output": (3.3, "TPS63802 §8.5 VFB 0.5 V with R8 / R9"),
    "module_load_current": (0.08, "model assumption: 80 mA module load while running"),
    "tps3420_timer_minimum": (10.0, "TPS3420 §6.6 tTIMER 10 s minimum with TS on VCC"),
    "tps3420_timer_typical": (12.5, "TPS3420 §6.6 tTIMER 12.5 s typical"),
    "tps3420_timer_maximum": (15.0, "TPS3420 §6.6 tTIMER 15 s maximum"),
    "tps3420_input_threshold": (0.85, "TPS3420 §6.5 PB input-high level 0.85 V"),
    "tps3420_vcc_minimum": (1.6, "TPS3420 §6.3 VCC 1.6 V minimum"),
    "vbatsc_typical": (1.8, "BQ25185 §5.5 VBATSC 1.6 / 1.8 / 2.0 V"),
    "ibatsc_typical": (7e-3, "BQ25185 §5.5 IBATSC 7 mA"),
    "vlowv_typical": (3.0, "BQ25185 Table 6-1, VLOWV 3.0 V with the 4.2 V setting"),
    "vbatreg": (4.2, "BQ25185 Table 6-1, VBATREG 4.2 V (R3)"),
    "common_mode": (1.65, "DESIGN, driver common mode AVDD / 2"),
    "coupling_retention": (0.72, "GRM31, -28 % at 1.65 V DC bias"),
    "coupling_tolerance": (0.2, "GRM31 ...M (+-20 %)"),
}

# Murata resistance-temperature table points (kohm) and B25/50, MURATA; R(50 C) follows from B25/50.
NTC_TABLES = {"cell": {"part": "NXFT15XH103FEAB050", "r0": 27.445e3, "r5": 22.165e3},
              "board": {"part": "NCP15XH103F03RC", "r0": 27.219e3, "r5": None}}
NTC_B25_50 = 3380.0

DESIGN_REFERENCES = ["R3", "R4", "R8", "R9", "R10", "R11", "R12", "R17", "R20", "R39", "R40", "R41", "R42",
                     "R43", "R44", "R45", "R46", "R47", "R48", "R50", "R51", "R56", "R27", "C3", "C5", "C6", "C7",
                     "C8", "C23", "C24", "L1", "R1", "R2"]


@dataclasses.dataclass
class Check:
    block: str
    quantity: str
    netlist: str
    measurement: str
    select: dict  # step parameters the values are taken from; empty: all steps
    low: float | None
    high: float | None
    unit: str
    source: str
    scale: float = 1.0
    nominal_only: bool = False


CHECKS = [
    Check("1 Cell temperature", "cold cut-off, cell NTC RT2, Monte Carlo 400 runs", "cell_temperature_monte_carlo.net",
          "cold_cutoff", {"sensor": 1}, 0.0, 6.04, "C", "low: CELL charge 0 C; high: DESIGN cold limit 0.39 to 6.04 C"),
    Check("1 Cell temperature", "cold cut-off, cell NTC RT2, 64 corners", "cell_temperature_corners.net",
          "cold_cutoff", {"sensor": 1}, 0.0, 6.04, "C", "low: CELL charge 0 C; high: DESIGN cold limit 0.39 to 6.04 C"),
    Check("1 Cell temperature", "cold cut-off, board NTC RT1, Monte Carlo", "cell_temperature_monte_carlo.net",
          "cold_cutoff", {"sensor": 2}, 0.0, 5.89, "C", "low: CELL charge 0 C; high: DESIGN 0.20 to 5.89 C"),
    Check("1 Cell temperature", "cold cut-off, board NTC RT1, 64 corners", "cell_temperature_corners.net",
          "cold_cutoff", {"sensor": 2}, 0.0, 5.89, "C", "low: CELL charge 0 C; high: DESIGN 0.20 to 5.89 C"),
    Check("1 Cell temperature", "charging resumes after cold, RT2, corners", "cell_temperature_corners.net",
          "cold_resume", {"sensor": 1}, 0.0, None, "C", "CELL charge 0 C (resume must not lie below)"),
    Check("1 Cell temperature", "TS hot trip by the NTC, RT2, Monte Carlo", "cell_temperature_monte_carlo.net",
          "hot_cutoff_ts", {"sensor": 1}, 45.0, None, "C", "CELL charge 45 C: the TMP390 sets the hot limit, TS must not cut in below"),
    Check("1 Cell temperature", "shorted NTC: TS voltage, 4 corners", "cell_temperature_faults.net",
          "shorted_ntc_ts", {}, 0.090, 0.105, "V", "BQ25185 §5.5: above VTSMR 90 mV (no button press), below VHOT_ENTRY min 0.105 V (fault)"),
    Check("1 Cell temperature", "hot cut-off by TMP390 U14 (CE crosses VIH), 8 corners", "cell_temperature_hot_switch.net",
          "hot_cutoff", {}, None, 45.0, "C", "CELL charge 45 C; the spread is the TMP390 trip 38 +-1.5 C (TMP390 §1)"),
    Check("1 Cell temperature", "CE crossing minus the TMP390 trip (offset added by Q4, R43 to R45)",
          "cell_temperature_hot_switch.net", "hot_cutoff_offset", {}, -0.01, 0.01, "C",
          "sweep resolution 0.005 C: the network adds no offset to the trip"),
    Check("1 Cell temperature", "CE below the trip (charging enabled)", "cell_temperature_hot_switch.net",
          "charge_enable_below_trip", {}, None, 0.4, "V", "BQ25185 §5.5 VIL of CE 0.4 V"),
    Check("1 Cell temperature", "CE above the trip (charging stopped)", "cell_temperature_hot_switch.net",
          "charge_enable_above_trip", {}, 1.3, 5.5, "V", "BQ25185 §5.5 VIH 1.3 V; §5.1 5.5 V absolute maximum"),
    Check("2 Converter enable", "EN from USB alone, VBUS 4.75 V, 0 / 25 / 85 C", "converter_enable.net",
          "enable", {"scenario": 1}, 1.13, 6.0, "V", "TPS63802 §8.5 rising threshold max 1.13 V; §8.1 EN 6 V absolute maximum"),
    Check("2 Converter enable", "EN from USB alone, VBUS 5.5 V", "converter_enable.net",
          "enable", {"scenario": 2}, 1.13, 6.0, "V", "TPS63802 §8.5, §8.1"),
    Check("2 Converter enable", "EN from the latch alone, cell 3.0 V", "converter_enable.net",
          "enable", {"scenario": 3}, 1.13, 6.0, "V", "TPS63802 §8.5 rising threshold max 1.13 V"),
    Check("2 Converter enable", "EN from the latch alone, cell 4.2 V", "converter_enable.net",
          "enable", {"scenario": 4}, 1.13, 6.0, "V", "TPS63802 §8.5, §8.1"),
    Check("2 Converter enable", "backfeed: USB_POWER_SENSE on the cell, D6 leakage of 85 C", "converter_enable.net",
          "usb_power_sense", {"scenario": 5, "temp": 85}, None, 0.99, "V", "TCA6416A §6.3 VIL 0.3 x 3.3 V (expander reads no USB)"),
    Check("2 Converter enable", "backfeed: VBUS node on the cell, D6 leakage of 85 C", "converter_enable.net",
          "vbus_node", {"scenario": 5, "temp": 85}, None, 2.7, "V", "BQ25185 §5.5 VIN_UVLO 2.7 V (charger stays in UVLO)"),
    Check("2 Converter enable", "backfeed: USB_POWER_SENSE on the cell, D6 leakage of 25 C", "converter_enable.net",
          "usb_power_sense", {"scenario": 6, "temp": 25}, None, 0.99, "V", "TCA6416A §6.3 VIL 0.3 x 3.3 V"),
    Check("2 Converter enable", "EN with both off, Q1 leakage of 55 C, at 85 C", "converter_enable.net",
          "enable", {"scenario": 7, "temp": 85}, None, 0.97, "V", "TPS63802 §8.5 falling threshold min 0.97 V"),
    Check("2 Converter enable", "EN with both off, Q1 leakage of 25 C", "converter_enable.net",
          "enable", {"scenario": 8, "temp": 25}, None, 0.97, "V", "TPS63802 §8.5 falling threshold min 0.97 V"),
    Check("3 Power latch", "on from off, boot delay 0.3 to 2.0 s, cell 3.0 to 4.2 V: rail at 14 s",
          "power_latch.net", "rail_at_14s", {"scenario": [1, 2, 3, 7, 8, 9]}, 3.0, 3.6,
          "V", "latched on: the rail stays at 3.3 V (ESP32-S3 module supply 3.0 to 3.6 V)"),
    Check("3 Power latch", "hold time without firmware after a 0.2 s press, cell 3.0 V", "power_latch.net",
          "rail_off_time", {"scenario": 10}, 0.7 + 2.2, None, "s", "DESIGN: EN held above 1.0 V for 2.2 s at 3.0 V (press ends at 0.7 s)"),
    Check("3 Power latch", "hold time without firmware, cell 3.7 V", "power_latch.net",
          "rail_off_time", {"scenario": 11}, 0.7 + 2.7, None, "s", "DESIGN: 2.7 s at 3.7 V"),
    Check("3 Power latch", "hold time without firmware, cell 4.2 V", "power_latch.net",
          "rail_off_time", {"scenario": 12}, 0.7 + 3.0, None, "s", "DESIGN: 3.0 s at 4.2 V"),
    Check("3 Power latch", "normal off: rail below 1 V after POWER_HOLD release at 6 s", "power_latch.net",
          "rail_off_time", {"scenario": 13}, 6.0, None, "s", "turns off after the release (DESIGN: (R11 + R39) x C8 x ln(EN / 1.0 V))"),
    Check("3 Power latch", "forced off, firmware hung, timer 10 / 12.5 / 15 s: rail off at", "power_latch.net",
          "rail_off_time", {"scenario": [14, 15, 16]}, 0.5 + 10.0, 0.5 + 15.0 + 0.5, "s",
          "TPS3420 §6.6 tTIMER 10 to 15 s after the press at 0.5 s (plus 0.5 s for the EN discharge)"),
    Check("3 Power latch", "forced off: rail after the release at 20.5 s (stays off)", "power_latch.net",
          "rail_at_end", {"scenario": [14, 15, 16]}, None, 0.3, "V", "off: below the 3V3 module's operation"),
    Check("3 Power latch", "slow cell insertion without press: rail peak", "power_latch.net",
          "rail_peak", {"scenario": 17}, None, 0.3, "V", "no self switch-on"),
    Check("4 Reversed cell", "charger inactive: VBAT", "reverse_cell.net", "vbat_minimum", {"scenario": [1, 2, 3]},
          -0.3, 5.5, "V", "BQ25185 §5.1 all other pins -0.3 to 5.5 V"),
    Check("4 Reversed cell", "charger active: VBAT", "reverse_cell.net", "vbat_end", {"scenario": [4, 5, 6]},
          -0.3, 5.5, "V", "BQ25185 §5.1 all other pins -0.3 to 5.5 V"),
    Check("4 Reversed cell", "charger active: current into the reversed cell", "reverse_cell.net", "q3_current",
          {"scenario": [4, 5, 6]}, None, 0.0, "mA", "CELL: a reversed cell must not take current (finding A4)", scale=-1e3),
    Check("4 Reversed cell", "charger active: Q3 VGS", "reverse_cell.net", "q3_gate_source", {"scenario": [4, 5, 6]},
          -12.0, 12.0, "V", "AO3401A VGS +-12 V absolute maximum"),
    Check("4 Reversed cell", "charger active: Q3 VDS", "reverse_cell.net", "q3_drain_source", {"scenario": [4, 5, 6]},
          -30.0, 30.0, "V", "AO3401A VDS -30 V absolute maximum"),
    Check("5 Headphone", "corner frequency into 32 ohm, capacitance -20 % / nominal / +20 %",
          "headphone_frequency_response.net", "corner", {"load": 32}, None, 20.0, "Hz",
          "DESIGN: heart sounds from 20 Hz; headphones of at least 32 ohm"),
    Check("5 Headphone", "corner frequency into 64 ohm", "headphone_frequency_response.net", "corner", {"load": 64},
          None, 20.0, "Hz", "DESIGN: 20 Hz"),
    Check("5 Headphone", "corner frequency into 300 ohm", "headphone_frequency_response.net", "corner", {"load": 300},
          None, 20.0, "Hz", "DESIGN: 20 Hz"),
    Check("5 Headphone", "corner frequency into 16 ohm (below the recommended 32 ohm)",
          "headphone_frequency_response.net", "corner", {"load": 16}, None, None, "Hz", "information: 16 ohm is not recommended"),
    Check("5 Headphone", "turn-on click peak into 32 ohm, ramp 1 ms to 1 s", "headphone_turn_on.net", "click_peak",
          {"load": 32}, None, None, "V", "information: no sourced limit; depends on the firmware's ramp"),
    Check("6 3.3 V converter", "start-up peak, cell 3.0 / 3.7 / 4.2 V, nominal and minimum capacitance",
          "converter_startup.net", "startup_peak", {}, None, 3.6, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 to 3.6 V"),
    Check("6 3.3 V converter", "output after start-up at 50 mA", "converter_startup.net", "settled", {}, 3.0, 3.6, "V",
          "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 to 3.6 V"),
    Check("6 3.3 V converter", "minimum during the step from 50 mA to 420 mA", "converter_startup.net",
          "load_step_minimum", {}, 3.0, None, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 V minimum"),
    Check("6 3.3 V converter", "maximum after the step back to 50 mA", "converter_startup.net", "load_release_maximum",
          {}, None, 3.6, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.6 V maximum"),
    Check("6 3.3 V converter", "ripple at 420 mA, peak to peak", "converter_startup.net", "ripple_at_420ma", {},
          None, None, "V", "information"),
]


def value_in_si(text: str) -> float:
    """Parses a design.py value such as 2.55k, 22uF 25V, 0.47uH or 100."""
    match = re.match(r"\s*([0-9.]+)\s*([pnumkMR]?)", text)
    if not match:
        raise ValueError(f"value without a number: {text}")
    number, prefix = float(match.group(1)), match.group(2)
    return number * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "R": 1.0, "": 1.0}[prefix]


def ntc_coefficients(r0: float) -> tuple[float, float]:
    """ln(R / R25) = b1 x + c1 x^2 with x = 1/T - 1/298.15 K through R(0 C) of the table and R(50 C) of B25/50."""
    x0 = 1 / 273.15 - 1 / 298.15
    x50 = 1 / 323.15 - 1 / 298.15
    y0 = math.log(r0 / 10e3)
    y50 = NTC_B25_50 * x50
    c1 = (y0 - y50 * x0 / x50) / (x0 * x0 - x50 * x0)
    b1 = (y50 - c1 * x50 * x50) / x50
    return b1, c1


def write_parameters(folder: pathlib.Path) -> dict[str, float]:
    parts = {part.reference: part for part in design.PARTS}
    values = {}
    lines = ["* Generated by run_simulations.py from kicad/generator/design.py and the data-sheet figures."]
    for reference in DESIGN_REFERENCES:
        part = parts[reference]
        values[f"value_{reference}"] = value_in_si(part.value)
        lines.append(f".param value_{reference}={values[f'value_{reference}']:.6g}  ; {reference} {part.value} {part.manufacturer_part}")
    for name, (value, source) in DATASHEET_FIGURES.items():
        values[name] = value
        lines.append(f".param {name}={value:.6g}  ; {source}")
    for name, table in NTC_TABLES.items():
        b1, c1 = ntc_coefficients(table["r0"])
        values[f"ntc_{name}_b1"], values[f"ntc_{name}_c1"] = b1, c1
        lines.append(f".param ntc_{name}_b1={b1:.6f} ntc_{name}_c1={c1:.3f}  ; {table['part']}, MURATA table and B25/50")
    charge_current = 300.0 / values["value_R4"]
    values["charge_current"] = charge_current
    lines.append(f".param charge_current={charge_current:.6g}  ; BQ25185 §6.1.1.4 ICHG = 300 A ohm / R4")
    (folder / "params.inc").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return values


def read_log(path: pathlib.Path) -> tuple[list[dict], dict[str, dict[int, float | None]], list[str]]:
    raw = path.read_bytes()
    text = raw.decode("utf-16-le") if raw[1:2] == b"\x00" else raw.decode("latin-1")
    steps = []
    for line in text.splitlines():
        if line.startswith(".step"):
            steps.append({key: float(value) for key, value in re.findall(r"(\w+)=([-+0-9.eE]+)", line)})
    measurements: dict[str, dict[int, float | None]] = {}
    current = None
    for line in text.splitlines():
        header = re.match(r"Measurement:\s*(\w+)", line)
        if header:
            current = header.group(1).lower()
            measurements[current] = {}
            continue
        if current and re.match(r"\s+\d+\s", line):
            fields = line.split()
            try:
                measurements[current][int(fields[0])] = float(fields[1])
            except (ValueError, IndexError):
                measurements[current][int(fields[0])] = None
        elif current and not line.strip():
            current = None if measurements[current] else current
    errors = [line for line in text.splitlines() if line.startswith("ERROR") or "singular" in line.lower()]
    return steps, measurements, errors


def run_ltspice(ltspice: pathlib.Path, work: pathlib.Path, netlist: str, time_limit: int):
    log = work / netlist.replace(".net", ".log")
    log.unlink(missing_ok=True)
    try:
        subprocess.run([str(ltspice), "-b", str(work / netlist)], cwd=work, timeout=time_limit, capture_output=True)
    except subprocess.TimeoutExpired:
        print(f"{netlist}: stopped after {time_limit} s")
    if not log.exists():
        print(f"{netlist}: LTspice wrote no log")
        return [], {}, ["no log"]
    return read_log(log)


def run_scenarios_separately(ltspice: pathlib.Path, work: pathlib.Path, netlist: str, time_limit: int):
    """Runs every scenario of a stepped netlist on its own and merges the results as steps of one run."""
    text = (work / netlist).read_text(encoding="utf-8")
    steps, measurements, errors = [], {}, []
    for scenario in VENDOR_SCENARIOS:
        name = netlist.replace(".net", f"_scenario_{scenario}.net")
        (work / name).write_text(text.replace(VENDOR_SCENARIO_STEP, f".param scenario={scenario}"), encoding="utf-8")
        _steps, found, messages = run_ltspice(ltspice, work, name, time_limit)
        (work / name.replace(".net", ".raw")).unlink(missing_ok=True)
        steps.append({"scenario": float(scenario)})
        for measurement, values in found.items():
            measurements.setdefault(measurement, {})[len(steps)] = values.get(1)
        errors += messages
        print(f"{name}: measurements {sorted(found)}")
    return steps, measurements, errors


def selected_values(check: Check, steps: list[dict], measurement: dict[int, float | None]) -> tuple[list[float], int]:
    values, missing = [], 0
    for index, step in enumerate(steps or [{}], start=1):
        if any((step.get(key) not in value if isinstance(value, list) else step.get(key) != value)
               for key, value in check.select.items()):
            continue
        result = measurement.get(index)
        if result is None:
            missing += 1
        else:
            values.append(result * check.scale)
    return values, missing


def calculated_checks(values: dict[str, float]) -> list[tuple]:
    """Checks by calculation: (block, quantity, minimum, typical, maximum, low, high, unit, source)."""
    rows = []
    feedback = 0.5
    r8, r9 = values["value_R8"], values["value_R9"]
    outputs = [feedback * (1 + f) * (1 + r8 * (1 + a) / (r9 * (1 + b))) for f in (-0.01, 0.01) for a in (-0.01, 0.01) for b in (-0.01, 0.01)]
    rows.append(("6 3.3 V converter", "output voltage from R8 / R9, VFB +-1 %, resistors +-1 %", min(outputs),
                 feedback * (1 + r8 / r9), max(outputs), 3.0, 3.6, "V",
                 "TPS63802 §8.5 VFB; ESP32-S3 module supply 3.0 to 3.6 V"))
    rows.append(("6 3.3 V converter", "low-side feedback resistor R9", r9 / 1e3, r9 / 1e3, r9 / 1e3, None, 100.0, "kohm",
                 "TPS63802 §10.2.2.3: R2 must not exceed 100 kohm"))
    inductance = values["value_L1"]
    rows.append(("6 3.3 V converter", "inductance of L1, +-20 % (DFE252012F-R47M)", inductance * 0.8e6, inductance * 1e6,
                 inductance * 1.2e6, 0.37, 0.57, "uH", "TPS63802 §8.3 effective inductance 0.37 to 0.57 uH"))
    output_capacitance = values["value_C6"] + values["value_C7"]
    rows.append(("6 3.3 V converter", "C6 + C7 retained fraction needed at 3.3 V for 7 uF effective", 7e-6 / output_capacitance * 100,
                 7e-6 / output_capacitance * 100, 7e-6 / output_capacitance * 100, None, None, "%",
                 "TPS63802 §8.3 7 uF minimum; DC-bias data of CL10A226MQ8NRNC not in the repository: open"))
    rows.append(("6 3.3 V converter", "C5 retained fraction needed at 4.5 V for 4 uF effective", 4e-6 / values["value_C5"] * 100,
                 4e-6 / values["value_C5"] * 100, 4e-6 / values["value_C5"] * 100, None, None, "%",
                 "TPS63802 §8.3 4 uF minimum; DC-bias data of CL10A106KP8NNNC not in the repository: open"))
    current = values["charge_current"] * 1e3
    rows.append(("6 Charger", "charge current ICHG from R4, accuracy +-10 %", current * 0.9, current, current * 1.1, None, 1920.0,
                 "mA", "BQ25185 §6.1.1.4, §5.5 ICHG_ACC; CELL 1.0 C of 1920 mAh"))
    rows.append(("6 Charger", "charge current ICHG against the input limit (minimum 450 mA)", current * 0.9, current, current * 1.1,
                 None, 450.0, "mA", "BQ25185 §5.5 ILIM 450 mA minimum at the 500 mA setting"))
    rows.append(("4 Reversed cell", "reverse charge into the cell until the precharge timer (25 % of 360 min) ends",
                 7.0 * 1.5, 7.0 * 1.5, 7.0 * 1.5, None, 0.0, "mAh", "BQ25185 §5.5 IBATSC 7 mA, tPRECHG 90 min; CELL"))
    for reference in ("R1", "R2"):
        resistance = values[f"value_{reference}"]
        rows.append(("7 USB-C", f"CC pull-down {reference}, +-1 %", resistance * 0.99e-3, resistance * 1e-3, resistance * 1.01e-3,
                     5.1 * 0.8, 5.1 * 1.2, "kohm", "USB Type-C specification: sink Rd 5.1 kohm +-20 %"))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ltspice", type=pathlib.Path)
    parser.add_argument("--keep", type=pathlib.Path)
    parser.add_argument("--vendor-models", type=pathlib.Path)
    parser.add_argument("--netlists", nargs="+")
    arguments = parser.parse_args()
    ltspice = arguments.ltspice or next((path for path in LTSPICE_CANDIDATES if path.exists()), None)
    if ltspice is None:
        raise SystemExit("LTspice.exe not found; pass --ltspice")
    work = arguments.keep.resolve() if arguments.keep else pathlib.Path(tempfile.mkdtemp(prefix="board-simulation-"))
    work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / "models", work / "models", dirs_exist_ok=True)
    values = write_parameters(work)
    results = {}
    netlists = [netlist for netlist in NETLISTS if not arguments.netlists or netlist in arguments.netlists]
    for netlist, model in VENDOR_NETLISTS.items():
        if arguments.netlists and netlist not in arguments.netlists:
            continue
        source = arguments.vendor_models / model if arguments.vendor_models else None
        if source is None or not source.exists():
            print(f"{netlist}: not run, {model} not given (--vendor-models)")
            continue
        text = source.read_text(encoding="latin-1")
        (work / model).write_text(text.replace(XNOR_IN_PSPICE, XNOR_IN_LTSPICE), encoding="latin-1")
        netlists.append(netlist)
    for netlist in netlists:
        shutil.copyfile(HERE / netlist, work / netlist)
        if netlist in VENDOR_NETLISTS:
            results[netlist] = run_scenarios_separately(ltspice, work, netlist, 2 * 3600)
        else:
            results[netlist] = run_ltspice(ltspice, work, netlist, 1800)
        steps, measurements, errors = results[netlist]
        print(f"{netlist}: {max(len(steps), 1)} steps, measurements {sorted(measurements)}" + (f", messages {errors[:3]}" if errors else ""))

    rows = []
    failed = False
    for check in CHECKS:
        if check.netlist not in results:
            rows.append((check.block, check.quantity, None, None, None, check.low, check.high, check.unit, check.source,
                         "not run", 0))
            continue
        steps, measurements, _errors = results.get(check.netlist, ([], {}, []))
        found, missing = selected_values(check, steps, measurements.get(check.measurement, {}))
        if not found:
            verdict = "NO RESULT"
            failed = True
            rows.append((check.block, check.quantity, None, None, None, check.low, check.high, check.unit, check.source, verdict, missing))
            continue
        low_ok = check.low is None or min(found) >= check.low
        high_ok = check.high is None or max(found) <= check.high
        if check.low is None and check.high is None:
            verdict = "info"
        else:
            verdict = "pass" if low_ok and high_ok and not missing else "FAIL"
        failed |= verdict == "FAIL"
        ordered = sorted(found)
        rows.append((check.block, check.quantity, ordered[0], ordered[len(ordered) // 2], ordered[-1], check.low, check.high,
                     check.unit, check.source, verdict, missing))
    for block, quantity, minimum, typical, maximum, low, high, unit, source in calculated_checks(values):
        if low is None and high is None:
            verdict = "open" if "open" in source else "info"
        else:
            verdict = "pass" if (low is None or minimum >= low) and (high is None or maximum <= high) else "FAIL"
        failed |= verdict == "FAIL"
        rows.append((block, quantity, minimum, typical, maximum, low, high, unit, source, verdict, 0))

    def number(value):
        return "-" if value is None else f"{value:.4g}"

    print()
    print("| Block | Quantity | Min | Median | Max | Limit | Unit | Source of the limit | Result |")
    print("|---|---|---|---|---|---|---|---|---|")
    for block, quantity, minimum, typical, maximum, low, high, unit, source, verdict, missing in rows:
        limit = f"{number(low)} … {number(high)}"
        note = f" ({missing} runs without a result)" if missing else ""
        print(f"| {block} | {quantity} | {number(minimum)} | {number(typical)} | {number(maximum)} | {limit} | {unit} | {source} | {verdict}{note} |")
    print(f"\nwork folder: {work}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
