"""Runs the circuit simulations of the rev-B board in LTspice and checks the results against their limits.

    python run_simulations.py [--ltspice <LTspice.exe>] [--keep <folder>] [--vendor-models <folder>]
                              [--netlists <name.net> ...] [--compact-waveforms | --full-waveforms]

The runner writes component values from the generator's design table (kicad/generator/design.py) and
the data-sheet figures below into params.inc. LTspice runs the selected netlists one at a time in batch
mode. The runner compares the .meas readings with the limits in CHECKS and prints them in one table
with the results of calculated_checks(). A failed check, LTspice execution error, missing log or
detected log error sets exit code 1 even if all available readings pass.

The temporary work folder keeps the inputs and logs. The runner discards waveforms only for successful
runs with complete checks. Use --keep with a new or empty folder to retain all waveforms.

--vendor-models names a folder with Texas Instruments' TPS63802 PSpice transient model (TPS63802_TRANS.LIB,
README.md); its licence keeps it out of the repository. With it, converter_startup.net runs as well. The model
writes the XOR of its XNOR2 gate as "^", which LTspice reads as a power; the copy in the work folder states the
same gate as an inequality of the two comparisons. Its scenarios run as separate LTspice runs, because
LTspice writes the measurements of a stepped run only at its end and one scenario takes up to 40 minutes.
--netlists runs only the named netlists.
Automatic runs save only the measurement and review traces for power_latch.net unless --full-waveforms
is set. --keep records the full waveform unless --compact-waveforms is set.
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
NETLISTS = ["cell_temperature_monte_carlo.net", "cell_temperature_corners.net", "cell_temperature_cutoff.net",
            "cell_temperature_faults.net",
            "cell_temperature_hot_switch.net", "converter_enable.net", "power_latch.net", "reverse_cell.net",
            "reverse_cell_hot_plug.net", "reverse_cell_corners.net", "microphone_lines.net",
            "headphone_frequency_response.net", "headphone_turn_on.net"]
VENDOR_NETLISTS = {"converter_startup.net": "TPS63802_TRANS.LIB", "converter_load_step.net": "TPS63802_TRANS.LIB"}
VENDOR_SCENARIO_STEP = ".step param scenario 1 6 1"
VENDOR_SCENARIOS = range(1, 7)
XNOR_IN_PSPICE = "{{IF(V(A) > {VTHRESH}  ^  \n+ V(B) > {VTHRESH},{VSS},{VDD})}}"
XNOR_IN_LTSPICE = "{{IF((V(A) > {VTHRESH}) != (V(B) > {VTHRESH}),{VSS},{VDD})}}"

# Sources, cited in README.md:
#   BQ25185   Texas Instruments, BQ25185 data sheet, SLUSF65B, revised August 2026
#   TPS63802  Texas Instruments, TPS63802 data sheet, SLVSEU9D, revised January 2021
#   TPS3420   Texas Instruments, TPS342x data sheet, SBVS211B, revised April 2015
#   TMP390    Texas Instruments, TMP390 data sheet, SBOS904A, revised August 2020
#   MURATA    Murata, NTC Thermistors, Cat. No. R44C-6 (resistance-temperature tables)
#   TDK       TDK, B57861S data sheet, March 2013 (R/T characteristic 8016)
#   BAT54C    Nexperia, BAT54C data sheet, 2022-07-01
#   AO3400A   Alpha and Omega Semiconductor, AO3400A data sheet, Rev 3.1, July 2023
#   AO3401A   Alpha and Omega Semiconductor, AO3401A data sheet, Rev 3.1, December 2023
#   GRM31     Murata, GRM31CR60J227ME11 characteristic data, DC bias at 25 C
#   CELL      Jauch, LP103450JH+PCM data sheet, MATD 246520
#   AIRPAX6700 Sensata, Airpax 6700 Series TO-220 subminiature bimetal disc thermostat data sheet, Rev. 05/14/2025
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
    "vhot_exit_typical": (0.135, "BQ25185 §5.5 VHOT_EXIT 0.125 / 0.135 / 0.145 V"),
    "vhot_exit_tolerance": (0.01 / 0.135, "BQ25185 §5.5 VHOT_EXIT"),
    "resistor_tolerance": (0.01, "1 % resistors of design.py (0402WGF...)"),
    "cutoff_closed_maximum": (0.2, "AIRPAX6700 contact resistance 50 mohm max plus 0.15 ohm for the added AWG 30 lead"),
    "ferrite_bead_resistance": (0.34, "BLM15AX601SN1D (FB3, FB4) DC resistance 0.34 ohm maximum"),
    "ntc_r25": (10e3, "MURATA R25 = 10 kohm"),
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
    "q3_cgd_max": (450e-12, "AO3401A gate-drain capacitance towards VDS = 0, upper estimate (Crss 55 pF at -15 V)"),
    "bat54_reverse_current_25": (0.35e-6, "BAT54C Fig. 2, typical IR at 3.3 V, 25 C"),
    "bat54_reverse_current_55": (2.96e-6, "BAT54C Fig. 2, typical IR at 3.3 V, 55 C, interpolated"),
    "bat54_reverse_current_85": (25e-6, "BAT54C Fig. 2, typical IR at 3.3 V, 85 C"),
    "bat54_maximum_forward_area": (0.088, "BAT54C Table 7 VF 240 mV maximum at 0.1 mA, 25 C: area of the LTspice BAT54 model (Is 0.1 uA) that gives it"),
    "bat54_leakage_bound_factor": (2.0, "BAT54C Table 7 IR 2 uA maximum against Fig. 2 1.6 uA typical at 25 V, 25 C, rounded up"),
    "tmp390_output_leakage": (0.1e-6, "TMP390 §6.5 ILKG +-0.1 uA"),
    "ao3400a_gate_leakage": (0.1e-6, "AO3400A IGSS +-100 nA"),
    "q4_subthreshold_current": (250e-6, "AO3400A VGS(th) at ID = 250 uA, taken at the model threshold"),
    "q4_subthreshold_slope": (0.125, "model assumption: 125 mV per decade below the threshold; the data sheet gives none"),
    "cell_full": (4.2, "CELL charge voltage 4.2 V"),
    "cell_cut_off": (3.0, "CELL discharge cut-off 3.0 V"),
    "pack_overcharge_detection": (4.28, "CELL overcharge detection 4.28 V"),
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
    "capacitor_tolerance_c8": (0.2, "CL21A226MAQNNNE ...M (+-20 %)"),
    "common_mode": (1.65, "DESIGN, driver common mode AVDD / 2"),
    "coupling_retention": (0.72, "GRM31, -28 % at 1.65 V DC bias"),
    "coupling_tolerance": (0.2, "GRM31 ...M (+-20 %)"),
}

# BQ25185 Table 6-1, 4.2 V settings only. Section 5.5 gives minimum, typical and maximum ILIM at VIN = 5 V.
INPUT_LIMITS_MILLIAMPERES = {
    24e3: (80.0, 90.0, 98.0),
    18e3: (450.0, 475.0, 498.0),
    13e3: (995.0, 1050.0, 1100.0),
}

# Resistance at 0 C from the resistance-temperature table, B25/50 from the table's R(50 C) and the tolerances of R25
# and B: RT2 from TDK's characteristic 8016 (TDK), RT1 from Murata's NCP15XV103 table (MURATA).
NTC_TABLES = {
    "cell": {"part": "B57861S0103F040", "r0": 32.65e3, "b25_50": 3934.0, "r25_tolerance": 0.01, "b_tolerance": 0.01},
    "board": {"part": "NCP15XV103J03RC", "r0": 32.330e3, "b25_50": 3900.0, "r25_tolerance": 0.05, "b_tolerance": 0.03},
}

# Samsung Electro-Mechanics component library, DC-bias data at 25 C (capacitance change in % against DC volts).
DC_BIAS = {
    "CL21A226MAQNNN": [(0, 0), (1, -1.08), (2, -13.50), (2.4636, -20.17), (3.0465, -28.79), (3.3368, -32.79), (3.5044, -35.02),
                       (4, -41.05), (4.4719, -46.23), (5, -51.30)],
    "CL10A226MQ8NRN": [(0, 0), (1, -10.42), (2, -33.52), (3.0465, -51.90), (3.3368, -56.10), (3.5044, -58.18), (4, -63.21),
                       (4.4719, -67.35), (5, -71.14)],
}


def interpolate(points, voltage):
    for (v0, c0), (v1, c1) in zip(points, points[1:]):
        if v0 <= voltage <= v1:
            return c0 + (c1 - c0) * (voltage - v0) / (v1 - v0)
    return points[-1][1]


def cubic_fit(points):
    """Least squares of c(v) / c(0) - 1 = k1 v + k2 v^2 + k3 v^3 through the DC-bias points."""
    rows = [[v, v * v, v ** 3] for v, _ in points]
    targets = [c / 100 for _, c in points]
    normal = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    right = [sum(r[i] * t for r, t in zip(rows, targets)) for i in range(3)]
    for column in range(3):
        pivot = normal[column][column]
        for row in range(3):
            if row != column:
                factor = normal[row][column] / pivot
                normal[row] = [a - factor * b for a, b in zip(normal[row], normal[column])]
                right[row] -= factor * right[column]
    return [right[i] / normal[i][i] for i in range(3)]

DESIGN_REFERENCES = ["R3", "R4", "R8", "R9", "R10", "R11", "R12", "R17", "R20", "R39", "R40", "R41", "R42",
                     "R43", "R44", "R45", "R46", "R47", "R48", "R50", "R51", "R27", "R22", "R73", "R74", "R75", "R76", "R77", "C11", "C3", "C5", "C6", "C7",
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
    # "lowest" or "highest": the simulated value moved by the 3.3 V setpoint's tolerance from its nominal value
    setpoint: str = ""


CHECKS = [
    Check("1 Cell temperature", "cold cut-off, cell NTC RT2, Monte Carlo 400 runs", "cell_temperature_monte_carlo.net",
          "cold_cutoff", {"sensor": 1}, 0.0, 6.4, "C", "low: CELL charge 0 C; high: DESIGN cold limit 1.9 to 6.3 C (TDK), 2.0 to 6.4 C (Murata second source)"),
    Check("1 Cell temperature", "cold cut-off, cell NTC RT2, 256 corners", "cell_temperature_corners.net",
          "cold_cutoff", {"sensor": 1}, 0.0, 6.4, "C", "low: CELL charge 0 C; high: DESIGN cold limit 1.9 to 6.3 C (TDK), 2.0 to 6.4 C (Murata second source)"),
    Check("1 Cell temperature", "cold cut-off, board NTC RT1, Monte Carlo", "cell_temperature_monte_carlo.net",
          "cold_cutoff", {"sensor": 2}, 0.0, 7.3, "C", "low: CELL charge 0 C; high: DESIGN 0.5 to 7.3 C"),
    Check("1 Cell temperature", "cold cut-off, board NTC RT1, 256 corners", "cell_temperature_corners.net",
          "cold_cutoff", {"sensor": 2}, 0.0, 7.3, "C", "low: CELL charge 0 C; high: DESIGN 0.5 to 7.3 C"),
    Check("1 Cell temperature", "charging resumes after cold, RT2, corners", "cell_temperature_corners.net",
          "cold_resume", {"sensor": 1}, 0.0, None, "C", "CELL charge 0 C (resume must not lie below)"),
    Check("1 Cell temperature", "TS hot trip by the cell NTC RT2, Monte Carlo", "cell_temperature_monte_carlo.net",
          "hot_cutoff_ts", {"sensor": 1}, 50.0, 60.0, "C",
          "DESIGN second hot limit 50 to 60 C, independent of U14; above the CELL charge limit of 45 C"),
    Check("1 Cell temperature", "TS hot trip by the cell NTC RT2, 256 corners", "cell_temperature_corners.net",
          "hot_cutoff_ts", {"sensor": 1}, 50.0, 60.0, "C", "DESIGN second hot limit 50 to 60 C"),
    Check("1 Cell temperature", "TS hot trip by the board NTC RT1, 256 corners", "cell_temperature_corners.net",
          "hot_cutoff_ts", {"sensor": 2}, None, None, "C", "information: RT1 measures the board, not the cell"),
    Check("1 Cell temperature", "charging resumes after hot, RT2, corners", "cell_temperature_corners.net",
          "hot_resume", {"sensor": 1}, 45.0, None, "C", "information: the TS hot exit lies above the CELL limit of 45 C; U14 sets the limit"),
    Check("1 Cell temperature", "TS reads a button press (90 mV), RT2, corners", "cell_temperature_corners.net",
          "button_ts", {"sensor": 1}, 50.0, None, "C",
          "BQ25185 §6.3.8: charging also stops while TS is below 90 mV; this lies above the hot trip"),
    Check("1 Cell temperature", "cold cut-off, RT2 with the closed cell cutoff, 512 corners", "cell_temperature_cutoff.net",
          "cold_cutoff", {}, 0.0, 6.4, "C", "low: CELL charge 0 C; high: DESIGN cold limit 1.9 to 6.3 C, unchanged by the cutoff"),
    Check("1 Cell temperature", "charging resumes after cold, RT2 with the closed cell cutoff", "cell_temperature_cutoff.net",
          "cold_resume", {}, 0.0, None, "C", "CELL charge 0 C (resume must not lie below)"),
    Check("1 Cell temperature", "TS hot trip, RT2 with the closed cell cutoff, 512 corners", "cell_temperature_cutoff.net",
          "hot_cutoff_ts", {}, 50.0, 60.0, "C", "DESIGN third hot limit 50 to 60 C, unchanged by the cutoff"),
    Check("1 Cell temperature", "TS reads a button press (90 mV), RT2 with the closed cell cutoff", "cell_temperature_cutoff.net",
          "button_ts", {}, 50.0, None, "C", "BQ25185 §6.3.8: lies above the hot trip; the open cutoff drives TS the other way"),
    Check("1 Cell temperature", "shorted NTC: TS voltage, 4 corners", "cell_temperature_faults.net",
          "shorted_ntc_ts", {}, None, 0.090, "V",
          "BQ25185 §6.3.8, §6.3.9: below VTSMR 90 mV, read as a button press: charging suspended"),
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
    Check("2 Converter enable", "backfeed: USB_POWER_SENSE on the cell, twice the D6 leakage of 85 C", "converter_enable.net",
          "usb_power_sense", {"scenario": 9, "temp": 85}, None, 0.99, "V", "TCA6416A §6.3 VIL 0.3 x 3.3 V with a factor 2 margin on the leakage"),
    Check("2 Converter enable", "backfeed: USB_POWER_SENSE on the cell, D6 leakage of 25 C", "converter_enable.net",
          "usb_power_sense", {"scenario": 6, "temp": 25}, None, 0.99, "V", "TCA6416A §6.3 VIL 0.3 x 3.3 V"),
    Check("2 Converter enable", "EN with both off, Q1 leakage of 55 C, at 85 C", "converter_enable.net",
          "enable", {"scenario": 7, "temp": 85}, None, 0.97, "V", "TPS63802 §8.5 falling threshold min 0.97 V"),
    Check("2 Converter enable", "EN with both off, Q1 leakage of 25 C", "converter_enable.net",
          "enable", {"scenario": 8, "temp": 25}, None, 0.97, "V", "TPS63802 §8.5 falling threshold min 0.97 V"),
    Check("3 Power latch", "button held 2.5 / 5.0 / 10 s, boot 0.3 to 2.0 s, cell 3.0 / 4.2 V: rail at 29.5 s", "power_latch.net",
          "rail_at_end", {"scenario": [i for i in range(1, 25) if (i - 1) % 4 != 0]}, 3.0, 3.6, "V",
          "stays on (ESP32-S3-WROOM-1 VDD33 3.0 to 3.6 V)"),
    Check("3 Power latch", "button released after 1.0 s: rail at 29.5 s", "power_latch.net", "rail_at_end",
          {"scenario": [i for i in range(1, 25) if (i - 1) % 4 == 0]}, None, 0.3, "V", "stays off afterwards"),
    Check("3 Power latch", "normal off: rail below 1 V after POWER_HOLD release at 8 s", "power_latch.net",
          "rail_off_time", {"scenario": 25}, 8.0, None, "s", "turns off after the release"),
    Check("3 Power latch", "forced off, firmware hung, timer 10 / 12.5 / 15 s: rail off at", "power_latch.net",
          "rail_off_time", {"scenario": [26, 27, 28]}, 0.5 + 10.0, 0.5 + 15.0 + 0.5, "s",
          "TPS3420 §6.6 tTIMER 10 to 15 s after the press at 0.5 s (plus 0.5 s for the EN discharge)"),
    Check("3 Power latch", "forced off: rail after the release at 20.5 s (stays off)", "power_latch.net",
          "rail_at_end", {"scenario": [26, 27, 28]}, None, 0.3, "V", "off"),
    Check("3 Power latch", "slow cell insertion without press: rail peak", "power_latch.net",
          "rail_peak", {"scenario": 29}, None, 0.3, "V", "no self switch-on"),
    Check("3 Power latch", "hold time of C8 after the firmware's release, cell 3.0 / 3.7 / 4.2 V, C8 -20 %: rail off at",
          "power_latch.net", "rail_off_time", {"scenario": [31, 25, 32]}, None, None, "s",
          "information: release at 8 s; the difference is the time a restarting firmware has to set POWER_HOLD again"),
    Check("3 Power latch", "button held 10 s with the timer at its 10 s minimum: rail at 29.5 s", "power_latch.net",
          "rail_at_end", {"scenario": 30}, None, None, "V", "information: 10 s of holding is the forced-off range"),
    Check("4 Cell input", "forward cell 2.5 / 3.0 / 4.2 V with USB: CE (charging enabled)", "reverse_cell.net",
          "charge_enable_end", {"scenario": [1, 2, 3], "usb": 1}, None, 0.4, "V", "BQ25185 §5.5 VIL of CE 0.4 V"),
    Check("4 Cell input", "forward cell 2.5 / 3.0 V with USB: charge current into the cell", "reverse_cell.net",
          "cell_charge_current", {"scenario": [1, 2], "usb": 1}, 5.0, None, "mA", "charging works with the detector fitted", scale=1e3),
    Check("4 Cell input", "dead pack (0 V, protection open) with USB: charge current into the pack", "reverse_cell.net",
          "cell_charge_current", {"scenario": 7, "usb": 1}, 5.0, None, "mA", "the charger wakes a deeply discharged pack", scale=1e3),
    Check("6 Charger", "nominal cell current with USB, forward cell or dead pack", "reverse_cell.net",
          "cell_charge_current", {"scenario": [1, 2, 3, 7], "usb": 1}, None, 450.0, "mA",
          "DESIGN nominal request fits minimum ILIM before SYS load (BQ25185 §5.5)", scale=1e3),
    Check("4 Cell input", "reversed cell -2.5 to -4.2 V with USB: charger current through Q3", "reverse_cell.net",
          "q3_current", {"scenario": [4, 5, 6], "usb": 1}, None, 0.01, "mA", "no charge current into a reversed cell (finding A4)", scale=1e3),
    Check("4 Cell input", "reversed cell with USB: CE (charging stopped)", "reverse_cell.net", "charge_enable_end",
          {"scenario": [4, 5, 6], "usb": 1}, 1.3, 5.5, "V", "BQ25185 §5.5 VIH 1.3 V; §5.1 5.5 V"),
    Check("4 Cell input", "every case: VBAT minimum", "reverse_cell.net", "vbat_minimum", {}, -0.3, 5.5, "V",
          "BQ25185 §5.1 all other pins -0.3 to 5.5 V"),
    Check("4 Cell input", "every case: gate of Q4 / OUTA of U14 minimum", "reverse_cell.net", "gate_minimum", {}, -0.3, None,
          "V", "TMP390 §6.1 OUTA -0.3 V; AO3400A VGS +-12 V"),
    Check("4 Cell input", "every case: emitter-base reverse voltage of Q7", "reverse_cell.net", "detector_emitter_base", {},
          None, 6.0, "V", "MMBT3904 VEBO 6.0 V"),
    Check("4 Cell input", "every case: Q3 VGS", "reverse_cell.net", "q3_gate_source", {}, -12.0, 12.0, "V",
          "AO3401A VGS +-12 V absolute maximum"),
    Check("4 Cell input", "every case: Q3 VDS", "reverse_cell.net", "q3_drain_source", {}, -30.0, 30.0, "V",
          "AO3401A VDS -30 V absolute maximum"),
    Check("4 Cell input", "U14 above its trip with the detector fitted: CE", "reverse_cell.net", "charge_enable_end",
          {"scenario": 8, "usb": 1}, 1.3, 5.5, "V", "the hot trip still stops charging (BQ25185 §5.5 VIH)"),
    Check("4 Cell input", "reversed pack plugged in hot, with and without USB, lead 40 / 150 / 500 nH, pack 0 to 100 mOhm, "
          "Q3 threshold and Cgd corners: VBAT minimum", "reverse_cell_hot_plug.net", "vbat_minimum", {}, -0.3, None, "V",
          "BQ25185 §5.1 BAT -0.3 V; MAX17048 CELL -0.3 V"),
    Check("4 Cell input", "reversed pack plugged in hot without USB: peak current through Q3", "reverse_cell_hot_plug.net",
          "q3_peak_current", {"usb": 0}, None, 27.0, "A", "AO3401A IDM 27 A pulsed"),
    Check("4 Cell input", "reversed pack plugged in hot without USB: Q3 VDS peak", "reverse_cell_hot_plug.net",
          "q3_drain_source_peak", {"usb": 0}, None, 30.0, "V", "AO3401A VDS -30 V absolute maximum"),
    Check("4 Cell input", "reversed pack plugged in hot with USB, lead 40 / 150 nH: peak current through Q3",
          "reverse_cell_hot_plug.net", "q3_peak_current", {"usb": 1, "lead_inductance": [40e-9, 150e-9]}, None, None, "A",
          "information: above the 27 A IDM; the release instructions connect the pack with USB unplugged"),
    Check("4 Cell input", "reversed pack plugged in hot with USB, lead 40 / 150 nH: Q3 VDS peak", "reverse_cell_hot_plug.net",
          "q3_drain_source_peak", {"usb": 1, "lead_inductance": [40e-9, 150e-9]}, None, None, "V",
          "information: AO3401A VDS 30 V absolute maximum"),
    Check("4 Cell input", "reversed pack plugged in hot with USB, lead 500 nH: Q3 VDS peak", "reverse_cell_hot_plug.net",
          "q3_drain_source_peak", {"usb": 1, "lead_inductance": 500e-9}, None, None, "V",
          "information: beyond the 70 mm leads of the pack"),
    Check("4 Cell input", "reversed pack plugged in hot: peak current in D8", "reverse_cell_hot_plug.net",
          "d8_peak_current", {}, None, 0.6, "A", "BAT54C IFSM 600 mA"),
    Check("4 Cell input", "reversed pack -4.28 to -2.0 V with USB 4.75 / 5.5 V, -20 to 55 C, Q4 threshold, Q7 gain 20 to 416, "
          "each resistor at either end, leakage and subthreshold bounds: CE", "reverse_cell_corners.net",
          "charge_enable_reversed_pack", {"vbus": [4.75, 5.5]}, 1.3, 5.5, "V",
          "charging stays off (BQ25185 §5.5 VIH 1.3 V); CELL: the pack's protection opens below 2.95 V"),
    Check("4 Cell input", "reversed cell -1.5 to -0.8 V with USB, the same corners: CE minimum", "reverse_cell_corners.net",
          "charge_enable_reversed_cell", {"vbus": [4.75, 5.5]}, None, None, "V",
          "information: outside the pack's range; a bare cell with a failed protection"),
    Check("4 Cell input", "reversed cell -0.6 V with USB, the same corners: CE", "reverse_cell_corners.net",
          "charge_enable_reversed_low", {"vbus": [4.75, 5.5]}, None, None, "V",
          "information: below 0.8 V the detector does not conduct"),
    Check("4 Cell input", "forward cell 3.0 to 4.28 V with USB, the same corners: CE", "reverse_cell_corners.net",
          "charge_enable_forward", {"vbus": [4.75, 5.5]}, None, 0.4, "V", "charging on (BQ25185 §5.5 VIL 0.4 V)"),
    Check("4 Cell input", "forward cell, the same corners: gate of Q4 above its threshold at that temperature",
          "reverse_cell_corners.net", "gate_margin_forward", {"vbus": [4.75, 5.5]}, 0.0, None, "V",
          "AO3400A VGS(th) 0.65 to 1.45 V at 25 C, moved by -3 mV/K"),
    Check("4 Cell input", "reversed cell -4.28 to -0.6 V, with and without USB, 0 to 55 C: OUTA of U14 minimum",
          "reverse_cell_corners.net", "outa_minimum", {"celsius": [0, 25, 55]}, -0.3, None, "V", "TMP390 §6.1 OUTA -0.3 V"),
    Check("4 Cell input", "the same at -20 C, D7 at its maximum forward voltage moved by the model's temperature law",
          "reverse_cell_corners.net", "outa_minimum", {"celsius": -20}, None, None, "V",
          "information: the data sheet gives no forward voltage below 25 C; R74 limits the current to 80 uA"),
    Check("5 Microphone", "clock and word select at U10, line 45 to 65 ohm, driver 15 to 56 ohm, 0.3 / 1 ns edges, R76 / R77 at +-5 %, receiver 2 to 5 pF: peak",
          "microphone_lines.net", "receiver_peak", {}, None, 1.98, "V", "T5848 Table 8: digital inputs min(VDD + 0.3 V, 1.98 V)"),
    Check("5 Microphone", "the same: undershoot", "microphone_lines.net", "receiver_undershoot", {}, -0.3, None, "V",
          "T5848 Table 8: digital inputs -0.3 V"),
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
    Check("6 3.3 V converter", "start-up peak, cell 3.0 / 3.7 / 4.2 V, smallest and largest effective capacitance",
          "converter_startup.net", "startup_peak", {}, None, 3.6, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 to 3.6 V"),
    Check("6 3.3 V converter", "start-up peak at the highest setpoint (VFB and R8 / R9 tolerance)",
          "converter_startup.net", "startup_peak", {}, None, 3.6, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 to 3.6 V",
          setpoint="highest"),
    Check("6 3.3 V converter", "output after start-up at 50 mA", "converter_startup.net", "settled", {}, 3.0, 3.6, "V",
          "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 to 3.6 V"),
    Check("6 3.3 V converter", "minimum during the step from 50 mA to 420 mA", "converter_load_step.net",
          "load_step_minimum", {}, 3.0, None, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 V minimum"),
    Check("6 3.3 V converter", "minimum during the step at the lowest setpoint (VFB and R8 / R9 tolerance)",
          "converter_load_step.net", "load_step_minimum", {}, 3.0, None, "V",
          "ESP32-S3-WROOM-1 data sheet: VDD33 3.0 V minimum", setpoint="lowest"),
    Check("6 3.3 V converter", "maximum after the step back to 50 mA", "converter_load_step.net", "load_release_maximum",
          {}, None, 3.6, "V", "ESP32-S3-WROOM-1 data sheet: VDD33 3.6 V maximum"),
    Check("6 3.3 V converter", "ripple at 420 mA, peak to peak", "converter_load_step.net", "ripple_at_420ma", {},
          None, None, "V", "information"),
]


def value_in_si(text: str) -> float:
    """Parses a design.py value such as 2.55k, 22uF 25V, 0.47uH or 100."""
    match = re.match(r"\s*([0-9.]+)\s*([pnumkMR]?)", text)
    if not match:
        raise ValueError(f"value without a number: {text}")
    number, prefix = float(match.group(1)), match.group(2)
    return number * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "R": 1.0, "": 1.0}[prefix]


def ntc_coefficients(r0: float, b25_50: float) -> tuple[float, float]:
    """ln(R / R25) = b1 x + c1 x^2 with x = 1/T - 1/298.15 K through R(0 C) of the table and R(50 C) of B25/50."""
    x0 = 1 / 273.15 - 1 / 298.15
    x50 = 1 / 323.15 - 1 / 298.15
    y0 = math.log(r0 / 10e3)
    y50 = b25_50 * x50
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
        b1, c1 = ntc_coefficients(table["r0"], table["b25_50"])
        values.update({f"ntc_{name}_b1": b1, f"ntc_{name}_c1": c1, f"ntc_{name}_r25_tolerance": table["r25_tolerance"],
                       f"ntc_{name}_b_tolerance": table["b_tolerance"]})
        lines.append(f".param ntc_{name}_b1={b1:.6f} ntc_{name}_c1={c1:.3f} ntc_{name}_r25_tolerance={table['r25_tolerance']:g}"
                     f" ntc_{name}_b_tolerance={table['b_tolerance']:g}  ; {table['part']}, MURATA table, B25/50 and tolerances")
    ceramic = DC_BIAS["CL10A226MQ8NRN"]
    effective = {
        "output_capacitance_minimum": (values["value_C6"] + values["value_C7"]) * 0.8 * (1 + interpolate(ceramic, 3.3) / 100),
        "output_capacitance_maximum": (values["value_C6"] + values["value_C7"] + values["value_C11"]) * 1.2
        * (1 + interpolate(ceramic, 3.3) / 100),
        "input_capacitance_minimum": values["value_C5"] * 0.8 * (1 + interpolate(ceramic, 4.5) / 100),
        "input_capacitance_maximum": values["value_C5"] * 1.2 * (1 + interpolate(ceramic, 3.0) / 100),
    }
    values.update(effective)
    for name, value in effective.items():
        lines.append(f".param {name}={value:.6g}  ; DC bias (Samsung CL10A226MQ8NRN) and +-20 % tolerance")
    k1, k2, k3 = cubic_fit(DC_BIAS["CL21A226MAQNNN"])
    values.update(c8_k1=k1, c8_k2=k2, c8_k3=k3)
    lines.append(f".param c8_k1={k1:.6g} c8_k2={k2:.6g} c8_k3={k3:.6g}  ; C8 DC bias, Samsung CL21A226MAQNNN")
    if values["value_R3"] not in INPUT_LIMITS_MILLIAMPERES:
        raise SystemExit(f"R3 = {values['value_R3']:g} ohm does not select a 4.2 V charging mode (BQ25185 Table 6-1)")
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
    if not steps:
        # A run without .step writes each measurement on one line: "name: expression=value ...".
        for line in text.splitlines():
            single = re.match(r"(\w+):\s.*?=\s*([-+0-9.eE]+)", line)
            if single and "coefficient" not in line and single.group(1).lower() not in measurements:
                measurements[single.group(1).lower()] = {1: float(single.group(2))}
    errors = [line for line in text.splitlines() if line.startswith("ERROR") or "singular" in line.lower()]
    return steps, measurements, errors


def run_ltspice(ltspice: pathlib.Path, work: pathlib.Path, netlist: str, time_limit: int):
    log = (work / netlist).with_suffix(".log")
    messages = []
    try:
        process = subprocess.run([str(ltspice), "-b", str(work / netlist)], cwd=work,
                                 timeout=time_limit, capture_output=True)
    except subprocess.TimeoutExpired as error:
        messages.append(f"stopped after {time_limit} s")
        process = error
    else:
        if process.returncode:
            messages.append(f"LTspice exited with status {process.returncode}")
    if messages:
        print(f"{netlist}: {messages[0]}", flush=True)
    has_log = log.is_file()
    if not has_log:
        print(f"{netlist}: LTspice wrote no log")
        messages.append("no log")
    if messages:
        for output in (process.stdout, process.stderr):
            if output:
                print(output.decode(errors="replace"), file=sys.stderr)
    if not has_log:
        return [], {}, messages
    steps, measurements, errors = read_log(log)
    return steps, measurements, messages + errors


def run_scenarios_separately(ltspice: pathlib.Path, work: pathlib.Path, netlist: str, time_limit: int,
                             *, keep_waveforms: bool, checks: list[Check], setpoint_shift: dict[str, float]):
    """Runs every scenario of a stepped netlist on its own and merges the results as steps of one run."""
    text = (work / netlist).read_text(encoding="utf-8")
    steps, measurements, errors = [], {}, []
    for scenario in VENDOR_SCENARIOS:
        name = netlist.replace(".net", f"_scenario_{scenario}.net")
        (work / name).write_text(text.replace(VENDOR_SCENARIO_STEP, f".param scenario={scenario}"), encoding="utf-8")
        _steps, found, messages = run_ltspice(ltspice, work, name, time_limit)
        step = {"scenario": float(scenario)}
        if not keep_waveforms:
            applicable = [check for check in checks if matches_step(check, step)]
            discard_waveform(work, name, ([step], found, messages), applicable, setpoint_shift)
        steps.append(step)
        for measurement, values in found.items():
            measurements.setdefault(measurement, {})[len(steps)] = values.get(1)
        errors += messages
        print(f"{name}: measurements {sorted(found)}")
    return steps, measurements, errors


def matches_step(check: Check, step: dict) -> bool:
    return all(step.get(key) in value if isinstance(value, list) else step.get(key) == value
               for key, value in check.select.items())


def selected_values(check: Check, steps: list[dict], measurement: dict[int, float | None]) -> tuple[list[float], int]:
    values, missing = [], 0
    for index, step in enumerate(steps or [{}], start=1):
        if not matches_step(check, step):
            continue
        result = measurement.get(index)
        value = result * check.scale if result is not None else None
        if value is None or not math.isfinite(value):
            missing += 1
        else:
            values.append(value)
    return values, missing


def measurement_result(check: Check, steps: list[dict], measurements: dict, setpoint_shift: dict[str, float]):
    found, missing = selected_values(check, steps, measurements.get(check.measurement, {}))
    found = [value + setpoint_shift[check.setpoint] for value in found]
    if not found:
        return found, "NO RESULT", missing
    if check.low is None and check.high is None:
        return found, "info", missing
    low_ok = check.low is None or min(found) >= check.low
    high_ok = check.high is None or max(found) <= check.high
    return found, "pass" if low_ok and high_ok and not missing else "FAIL", missing


def discard_waveform(work: pathlib.Path, netlist: str, result: tuple, checks: list[Check],
                     setpoint_shift: dict[str, float]) -> None:
    steps, measurements, errors = result
    if errors:
        return
    for check in checks:
        _, verdict, missing = measurement_result(check, steps, measurements, setpoint_shift)
        if verdict in {"FAIL", "NO RESULT"} or missing:
            return
    waveform = (work / netlist).with_suffix(".raw")
    try:
        waveform.unlink(missing_ok=True)
    except OSError as error:
        print(f"Could not remove waveform {waveform}: {error}", file=sys.stderr)


def output_voltages(values: dict[str, float]) -> tuple[float, float, float]:
    """Lowest, nominal and highest 3.3 V setpoint from R8 / R9 with VFB +-1 % (TPS63802 §8.5) and resistors +-1 %."""
    feedback = 0.5
    r8, r9 = values["value_R8"], values["value_R9"]
    outputs = [feedback * (1 + f) * (1 + r8 * (1 + a) / (r9 * (1 + b))) for f in (-0.01, 0.01) for a in (-0.01, 0.01) for b in (-0.01, 0.01)]
    return min(outputs), feedback * (1 + r8 / r9), max(outputs)


def charge_ceiling(request: float, input_limit: float, system_load: float) -> float:
    """Upper bound in mA. SYS has priority and the cell can supplement an overloaded input (BQ25185 §6.3.2–3)."""
    return min(request, max(0.0, input_limit - system_load))


def charger_checks(values: dict[str, float]) -> list[tuple]:
    input_limits = INPUT_LIMITS_MILLIAMPERES[values["value_R3"]]
    current = values["charge_current"] * 1e3
    tolerance = values["resistor_tolerance"]
    lowest_setpoint = current / (1 + tolerance)
    highest_setpoint = current / (1 - tolerance)
    lowest_request = lowest_setpoint * 0.9
    highest_request = highest_setpoint * 1.1
    rows = [
        ("6 Charger", "input limit at U3 from fitted R3, VIN = 5 V", *input_limits, 450.0, 500.0, "mA",
         "DESIGN ILIM500 at 4.2 V, BQ25185 Table 6-1 and §5.5"),
        ("6 Charger", "fast-charge setpoint before SYS load, typical KISET and R4 +-1 %",
         lowest_setpoint, current, highest_setpoint, None, 450.0, "mA",
         "DESIGN nominal request fits minimum ILIM (BQ25185 §5.5 and §6.1.1.4)"),
        ("6 Charger", "charge current ICHG from R4, accuracy +-10 %", current * 0.9, current, current * 1.1, None, 1920.0,
         "mA", "BQ25185 §6.1.1.4, §5.5 ICHG_ACC; CELL 1.0 C of 1920 mAh"),
        ("6 Charger", "unlimited request including R4 +-1 % and ICHG accuracy +-10 %",
         lowest_request, current, highest_request, None, 1920.0, "mA", "CELL 1.0 C of 1920 mAh"),
    ]
    # At minimum ILIM the input has to cover both SYS and the regulated charge current.
    for load in (0, 360):
        allocated = [load + charge_ceiling(request, input_limits[0], load)
                     for request in (lowest_request, current, highest_request)]
        rows.append(("6 Charger", f"SYS {load} mA plus charging at minimum ILIM, R4 and ICHG corners",
                     *allocated, None, 450.0, "mA", "BQ25185 §5.5 ILIM500 minimum and §6.3.2 SYS priority"))
    # Higher ILIM devices can deliver more than 450 mA to the cell.
    for request, setting, load in ((current * 1.1, "nominal R4", 0), (highest_request, "R4 -1 %", 0),
                                   (highest_request, "R4 -1 %", 360)):
        ceilings = [charge_ceiling(request, limit, load) for limit in input_limits]
        rows.append(("6 Charger", f"charge ceiling at ICHG +10 %, {setting}, SYS {load} mA", *ceilings, None, None,
                     "mA", "BQ25185 §6.3.2, ILIM minimum / typical / maximum, DESIGN USB budget"))
    lowest_charge_current = charge_ceiling(lowest_request, input_limits[0], 0)
    constant_current_time = 1920.0 / lowest_charge_current * 60
    rows.append(("6 Charger", "constant-current time for 1920 mAh, R4 +1 %, ICHG -10 %, minimum ILIM, SYS 0 mA",
                 constant_current_time, constant_current_time, constant_current_time, None, 360.0, "min",
                 "BQ25185 §5.5 tMAXCHG 360 min safety timer; CELL 1920 mAh typical"))
    return rows


def calculated_checks(values: dict[str, float]) -> list[tuple]:
    """Checks by calculation: (block, quantity, minimum, typical, maximum, low, high, unit, source)."""
    rows = []
    lowest, nominal, highest = output_voltages(values)
    rows.append(("6 3.3 V converter", "output voltage from R8 / R9, VFB +-1 %, resistors +-1 %", lowest,
                 nominal, highest, 3.0, 3.6, "V",
                 "TPS63802 §8.5 VFB; ESP32-S3 module supply 3.0 to 3.6 V"))
    r9 = values["value_R9"]
    rows.append(("6 3.3 V converter", "low-side feedback resistor R9", r9 / 1e3, r9 / 1e3, r9 / 1e3, None, 100.0, "kohm",
                 "TPS63802 §10.2.2.3: R2 must not exceed 100 kohm"))
    inductance = values["value_L1"]
    rows.append(("6 3.3 V converter", "inductance of L1, +-20 % (DFE252012F-R47M)", inductance * 0.8e6, inductance * 1e6,
                 inductance * 1.2e6, 0.37, 0.57, "uH", "TPS63802 §8.3 effective inductance 0.37 to 0.57 uH"))
    rows.append(("6 3.3 V converter", "effective output capacitance C6 + C7 at 3.3 V, DC bias and -20 % / +20 %",
                 values["output_capacitance_minimum"] * 1e6, (values["value_C6"] + values["value_C7"])
                 * (1 + interpolate(DC_BIAS["CL10A226MQ8NRN"], 3.3) / 100) * 1e6,
                 (values["value_C6"] + values["value_C7"]) * 1.2 * (1 + interpolate(DC_BIAS["CL10A226MQ8NRN"], 3.3) / 100) * 1e6,
                 7.0, None, "uF", "TPS63802 §8.3 7 uF effective minimum; Samsung DC-bias data of CL10A226MQ8NRN"))
    rows.append(("6 3.3 V converter", "effective input capacitance C5 at VSYS 4.5 V / 3.0 V, DC bias and -20 % / +20 %",
                 values["input_capacitance_minimum"] * 1e6, values["value_C5"] * (1 + interpolate(DC_BIAS["CL10A226MQ8NRN"], 4.5) / 100) * 1e6,
                 values["input_capacitance_maximum"] * 1e6, 4.0, None, "uF",
                 "TPS63802 §8.3 4 uF effective minimum; Samsung DC-bias data of CL10A226MQ8NRN"))
    rows.extend(charger_checks(values))
    for temperature, current in (("25 C", 0.35), ("55 C", 2.96), ("85 C", 25.0)):
        rows.append(("4 Cell input", f"off-state current added by D8 (reverse current at about 3.3 V), {temperature}",
                     current, current, current, None, None, "uA",
                     "BAT54C Fig. 2 typical curve, 55 C interpolated; Q7 adds only its emitter-base leakage"))
    ratio = values["value_R51"] / (values["value_R50"] + values["value_R51"])
    rows.append(("2 Converter enable", "USB_POWER_SENSE at VBUS 4.4 / 5.5 V, resistors +-1 %", 4.4 * ratio * 0.99, 5.0 * ratio,
                 5.5 * ratio * 1.01, 0.7 * 3.4, 5.5, "V", "TCA6416A §6.3 VIH 0.7 x VCCP at 3.4 V; 5.5 V tolerant ports"))
    detect = values["value_R20"] * 1.01 / (values["value_R20"] * 1.01 + values["value_R22"] * 0.99)
    rows.append(("5 Headphone", "jack detect without plug: switch node / VCCP (R20 to R22 divider)", detect, detect, detect,
                 None, 0.3, "ratio", "TCA6416A §6.3 VIL 0.3 x VCCP"))
    for name, resistance, forward_minimum, current_limit in (("status light green / blue (R29, R30 100 ohm)", 100, 2.0, 20.0),
                                                            ("status light red (R28 330 ohm)", 330, 1.4, 30.0),
                                                            ("charge light D2 from VBUS 5.5 V (R6 1 kohm)", 1000, 1.4, 30.0)):
        supply = 5.5 if "VBUS" in name else 3.4
        current = (supply - forward_minimum) / resistance * 1e3
        rows.append(("8 LEDs", f"{name}: upper bound of the current", current, current, current, None, current_limit, "mA",
                     "Lite-On data sheets: DC forward current; forward voltage above 2.0 V (InGaN) / 1.4 V (AlInGaP) at 0.1 mA"))
    for reference in ("R1", "R2"):
        resistance = values[f"value_{reference}"]
        rows.append(("7 USB-C", f"CC pull-down {reference}, +-1 %", resistance * 0.99e-3, resistance * 1e-3, resistance * 1.01e-3,
                     5.1 * 0.8, 5.1 * 1.2, "kohm", "USB Type-C specification: sink Rd 5.1 kohm +-20 %"))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ltspice", type=pathlib.Path)
    parser.add_argument("--keep", type=pathlib.Path, help="retain all outputs in a new or empty folder")
    waveform_options = parser.add_mutually_exclusive_group()
    waveform_options.add_argument("--compact-waveforms", action="store_true",
                                  help="record only measurement and review traces for power_latch.net, even with --keep")
    waveform_options.add_argument("--full-waveforms", action="store_true",
                                  help="record every trace in automatic work folders")
    parser.add_argument("--vendor-models", type=pathlib.Path)
    parser.add_argument("--netlists", nargs="+")
    arguments = parser.parse_args()
    ltspice = arguments.ltspice or next((path for path in LTSPICE_CANDIDATES if path.exists()), None)
    if ltspice is None:
        raise SystemExit("LTspice.exe not found; pass --ltspice")
    keep_waveforms = arguments.keep is not None
    compact_waveforms = arguments.compact_waveforms or not (keep_waveforms or arguments.full_waveforms)
    if keep_waveforms:
        work = arguments.keep.resolve()
        work.mkdir(parents=True, exist_ok=True)
        if any(work.iterdir()):
            parser.error(f"--keep requires a new or empty folder: {work}")
    else:
        work = pathlib.Path(tempfile.mkdtemp(prefix="board-simulation-"))
    # Creating the models directory reserves the work folder if two invocations choose it at once.
    shutil.copytree(HERE / "models", work / "models")
    print(f"work folder: {work}", file=sys.stderr, flush=True)
    values = write_parameters(work)
    lowest, nominal, highest = output_voltages(values)
    setpoint_shift = {"": 0.0, "lowest": lowest - nominal, "highest": highest - nominal}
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
    failed = False
    for netlist in netlists:
        source = HERE / netlist
        destination = work / netlist
        if compact_waveforms and netlist == "power_latch.net":
            title, newline, body = source.read_bytes().partition(b"\n")
            line_end = b"\r\n" if title.endswith(b"\r") else b"\n"
            # Keep the .meas operands and the traces used to plot the normal and forced switch-off.
            save = b".save V(3v3) V(power_hold) V(buck_enable) V(press)"
            destination.write_bytes(title + newline + save + line_end + body)
        else:
            shutil.copyfile(source, destination)
        checks = [check for check in CHECKS if check.netlist == netlist]
        if netlist in VENDOR_NETLISTS and VENDOR_SCENARIO_STEP in (HERE / netlist).read_text(encoding="utf-8"):
            results[netlist] = run_scenarios_separately(ltspice, work, netlist, 2 * 3600,
                                                       keep_waveforms=keep_waveforms, checks=checks,
                                                       setpoint_shift=setpoint_shift)
        else:
            results[netlist] = run_ltspice(ltspice, work, netlist, 2 * 3600 if netlist in VENDOR_NETLISTS else 1800)
            if not keep_waveforms:
                discard_waveform(work, netlist, results[netlist], checks, setpoint_shift)
        steps, measurements, errors = results[netlist]
        failed |= bool(errors)
        print(f"{netlist}: {max(len(steps), 1)} steps, measurements {sorted(measurements)}" + (f", messages {errors[:3]}" if errors else ""))

    rows = []
    for check in CHECKS:
        if check.netlist not in results:
            rows.append((check.block, check.quantity, None, None, None, check.low, check.high, check.unit, check.source,
                         "not run", 0))
            continue
        steps, measurements, _errors = results[check.netlist]
        found, verdict, missing = measurement_result(check, steps, measurements, setpoint_shift)
        failed |= verdict in {"FAIL", "NO RESULT"}
        ordered = sorted(found)
        minimum, median, maximum = (ordered[0], ordered[len(ordered) // 2], ordered[-1]) if ordered else (None, None, None)
        rows.append((check.block, check.quantity, minimum, median, maximum, check.low, check.high,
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
        if low is not None and minimum is not None and minimum < low and number(minimum) == number(low):
            note += f" ({minimum} < {low} {unit})"
        if high is not None and maximum is not None and maximum > high and number(maximum) == number(high):
            note += f" ({maximum} > {high} {unit})"
        print(f"| {block} | {quantity} | {number(minimum)} | {number(typical)} | {number(maximum)} | {limit} | {unit} | {source} | {verdict}{note} |")
    print(f"\nwork folder: {work}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
