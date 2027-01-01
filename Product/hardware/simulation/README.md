# Circuit simulations of the main board, revision B

LTspice netlists of the analogue blocks whose values decide whether the board works safely, and a runner
that checks the results against data-sheet limits and the design targets of
[design-notes.md](../design-notes.md).

## Run

```sh
python run_simulations.py                 # LTspice from C:\Program Files\ADI\LTspice; --ltspice <exe> for another path
python run_simulations.py --keep <folder> # keeps all outputs and full waveforms in a new or empty folder
python run_simulations.py --full-waveforms # records every trace with automatic waveform retention
python run_simulations.py --vendor-models <folder>   # adds the converter simulation with TI's model
```

Python 3.10 or later with the standard library and LTspice 24 or later. The runner reads the component
values from the generator's design table [`kicad/generator/design.py`](../kicad/generator/design.py), writes
them with the data-sheet figures into `params.inc` and runs the selected netlists one at a time in LTspice
batch mode. One table shows the block, quantity, minimum, median and maximum over the runs, the limit
and its source, and the result. On its first start LTspice asks once whether to send usage data.
Batch runs wait until that dialog is answered.

The runner exits with code 1 if a check reports `FAIL` or `NO RESULT`, or if any LTspice run fails.
A nonzero exit, a timeout, a missing log or an error detected in the log counts as a failed run.
This applies to each converter startup scenario. The runner continues with the remaining runs and
reports the available readings, so the table can show passing measurements even when the batch fails.
Checks excluded by `--netlists` or skipped because the vendor model is absent appear as `not run` and
do not cause failure.

The runner prints the work folder. By default it keeps the inputs, LTspice logs, per-step measurement
plots (`.log.raw`) and operating-point output (`.op.raw`) in its temporary work folder. It discards
the main simulation waveform after reading the log and checking the measurements for that run. It keeps
the waveform on an execution or log error, a missing measurement for a check, or a failed check.
Non-finite readings count as missing. For waveform inspection or review, pass `--keep` to retain
every waveform, including those from individual vendor startup scenarios. Use a new or empty folder
for each `--keep` run so existing files are protected.

Automatic runs reduce peak disk use during `power_latch.net` by adding an LTspice `.save` directive to
the work-folder copy. It records time and `V(3v3)`, `V(power_hold)`, `V(buck_enable)` and `V(press)` for
the measurements and the normal and forced switch-off plots. Every step remains available in the log.
Other netlists record their usual waveforms. Use `--full-waveforms` to record every trace while keeping
automatic cleanup after successful checks. Use `--keep` for full diagnostic waveforms, or combine it
with `--compact-waveforms` to retain the compact power-latch waveform for review.

Run the runner's tests with `python -m unittest discover -s Product/hardware/simulation`
from the repository root. The tests use the standard library and exercise the runner without LTspice.

## Simulations

| Netlist | Block | What it shows |
|---|---|---|
| `cell_temperature_monte_carlo.net` | Charger TS input: RT2 (cell NTC, JP4 1-2) or RT1 (board NTC, JP4 2-3) through the 0 Ω link R40 | Cold cut-off, cold resume and the TS hot trip over the NTC temperature, 400 Monte Carlo runs per sensor over the TS current, VCOLD/VHOT thresholds, R40, NTC R25 and NTC B |
| `cell_temperature_corners.net` | same | Cold cut-off and resume, hot trip and hot resume, and the temperature at which TS falls to the 90 mV button-press level, at all 256 combinations of the limits of the TS current, R40, NTC R25, NTC B and the four thresholds |
| `cell_temperature_cutoff.net` | Charger TS input: RT2 with the closed cell cutoff (thermostat in RT2's lead, contact and added lead up to 0.2 Ω) through R40 | Cold cut-off and resume, hot trip and hot resume and the 90 mV button-press level at the 256 corners of `cell_temperature_corners.net`, without and with the closed cutoff: the windows stay where RT2 alone puts them. The open cutoff leaves TS without a path to ground |
| `cell_temperature_faults.net` | same | TS voltage with a shorted NTC: below the 90 mV button-press level, so that charging stops while the short lasts |
| `cell_temperature_hot_switch.net` | TMP390 U14, Q4, R43 to R45, CE | Temperature at which CE rises above its input-high level and charging stops; CE below its input-low level under the trip |
| `converter_enable.net` | D6, R46, R47, R11, Q1 on EN of the TPS63802 | EN from USB alone and from the latch alone at 0, 25 and 85 °C; EN with both sources off and the drain leakage of Q1; VBUS and USB_POWER_SENSE lifted by the reverse current of D6 on the cell |
| `power_latch.net` | SW1, D3, R10, R27, Q1, Q2, R47, D6, R11, R39, C8, R48, TPS3420 U17 | The firmware sets POWER_HOLD once booted and the button has been held for 2 s since 3V3 came up. Button held 1.0, 2.5, 5 and 10 s with boot delays of 0.3, 1.0 and 2.0 s at 3.0 and 4.2 V; switch-off by the firmware and the hold time of C8 after it at 3.0, 3.7 and 4.2 V; forced switch-off with a hung firmware at the minimum, typical and maximum timer; slow cell insertion. C8 follows its DC-bias curve at its −20 % tolerance |
| `reverse_cell.net` | Q3, R17, C3, the reversed-cell detector Q7, R73, R74, R75, the clamps D7 and D8, the charge permission U14, R43, R44, Q4, R45, CE and BAT of the BQ25185 | Forward cells of 2.5, 3.0 and 4.2 V, reversed cells of −2.5, −3.0 and −4.2 V, a pack at 0 V with its protection open and a forward cell above the U14 trip, each with and without USB at 0, 25 and 55 °C: charging stays enabled for forward cells and a dead pack, stops for a reversed cell, and every pin stays inside its absolute maximum |
| `reverse_cell_hot_plug.net` | Q3 with its capacitances, R17, C3, C4, D8, the input clamps of U3 and U4, the detector and the charge permission | A reversed pack of 4.28 V plugged into the running board through its two 70 mm AWG24 leads, loop inductance 40 or 150 nH and 500 nH as a bound, pack resistance 0, 50 and 100 mΩ, with USB (VBAT held at 4.2 V, Q3 on) and without, Q3 threshold −0.5 / −1.3 V, gate-drain capacitance up to 170 / 450 pF: VBAT minimum, peak current and drain-source voltage of Q3, peak currents in D8 and the BAT pin |
| `reverse_cell_corners.net` | Q7, R73, R74, R75, D7, R43, R44, Q4, R45 | The cell swept from −4.3 to 4.3 V at VBUS 0, 4.75 and 5.5 V, −20 to 55 °C, Q7 at gain 20, 40 and typical, each 1 % resistor at either end on its own, and two bounds: the gate of Q4 held as high as the parts allow (D7 at its maximum forward voltage and least reverse current, OUTA and gate leakage into the gate, a subthreshold current of Q4, Q4 at its minimum threshold) and as low as they allow (D7 with twice its typical reverse current, the leakage out of the gate, Q4 at its maximum threshold): CE over the reversed pack range of −4.28 to −2.0 V and over −1.5 to −0.6 V, CE and the gate margin of Q4 with a forward cell, OUTA of U14 |
| `microphone_lines.net` | U15 A outputs, R76, R77, the routed clock and word-select copper, U10, TP43, TP44 | Lines of 45, 55 and 65 Ω at 6.5 ps/mm with the branch lengths of the board, driver output resistance 15 / 35 / 56 Ω, edges 0.3 / 1 ns, R76 (clock) and R77 (word select) each at either end of 5 %, U10 input 2 / 3 / 5 pF, VCCA 1.84 V: peak and undershoot at U10 |
| `headphone_frequency_response.net` | C23 + C24, FB3, R20, headphone | Low-frequency corner and level into 16, 32, 64 and 300 Ω at the coupling capacitance's tolerance limits |
| `headphone_turn_on.net` | same | Voltage across the headphone while the driver ramps to its common mode in 1 ms to 1 s |
| `converter_startup.net` | TPS63802 U5, L1, C5, C6 + C7 (+ C11), R8 / R9 | Start-up peak in forced PWM at 3.0, 3.7 and 4.2 V with the smallest and the largest effective capacitance (DC bias and tolerance); runs with `--vendor-models` only, each scenario as a run of its own |
| `converter_load_step.net` | same | Load step from 50 mA to 420 mA and back at 3.0 V with the smallest effective capacitance; runs with `--vendor-models` only |

`run_simulations.py` also checks by calculation: the 3.3 V output voltage from R8 and R9, the low-side
feedback resistor, the inductance of L1 against the converter's range, the effective input and output
capacitance from the DC-bias data [17], the charge current set by R4 against the cell and the input limit,
the off-state current of D8, USB_POWER_SENSE at VBUS 4.4 to 5.5 V, the jack-detect level without a plug,
upper bounds of the LED currents and the USB-C CC pull-downs.

### Charger current and input budget

The charging configuration has R3 fitted. At 18 kΩ it selects 4.2 V and ILIM500 on U3 pin 7.
At 5 V on IN, the input limit is 450 mA minimum, 475 mA typical and 498 mA maximum [1, §5.5,
Table 6-1]. The runner checks this setting against the [rev-B power tree](../design-notes.md#2-power-tree).
The other 4.2 V settings (24 kΩ and 13 kΩ) fail the input budget. Other voltage settings and an open
ILIM/VSET pin are outside the charging model. An open pin disables charging on the bench [1, §6.3.6].

R4 on pin 8 sets the requested fast-charge current [1, §6.1.1.4, equation 1]. At typical KISET,
300 A·Ω / 680 Ω gives 441.2 mA. With R4 (0402WGF6800TCE) at ±1 % [21, §§2.3–2.4] the target
spans 436.8 to 445.6 mA.
The runner checks this target and the nominal cell currents in `reverse_cell.net` against the
450 mA budget before SYS load. That netlist uses the nominal BAT source without input regulation.
The separate cell check uses the full request before any reduction. At nominal R4 the ±10 % charge
accuracy gives 397.1 to 485.3 mA [1, §5.5, ICHG_ACC]. Including R4 tolerance gives 393.1 to
490.2 mA, below the cell's 1.0 C limit [11]. The calculation uses ICHG_ACC as the total charger
error at a fixed resistance and counts the KISET spread only once.

SYS has priority. The steady-state charging ceiling is the smaller of the request and
`max(0, ILIM − SYS load)` [1, §§6.1, 6.3.2–3]. At minimum ILIM the runner checks the sum of SYS
load and regulated charging against 450 mA over the request range. The ceiling rows vary ILIM
from minimum through typical to maximum. At a 485.3 mA request and zero SYS load the ceilings are
450, 475 and 485.3 mA. The minimum corner requires 35.3 mA of reduction. At the 360 mA SYS load
in the USB budget, at most 90, 115 and 138 mA remain. The cell can supplement the input when
SYS needs more than ILIM. Zero charging then says nothing about discharge current.

The ceilings neglect quiescent current, thermal regulation and input voltage droop. They apply at U3.
The charge light and other loads connected directly to VBUS draw additional current at J2.
At zero SYS load, 1920 mAh / 393.1 mA gives about 293 minutes of constant current against the
360-minute safety timer [1, §§5.5, 6.3.7.7] [11]. Precharge, voltage taper, system load and
temperature can increase the elapsed time. The calculation establishes neither a complete charge
within the timer nor the total USB port current.

## Models

| Part | Model | Built from |
|---|---|---|
| NTC RT2 (TDK B57861S0103F040) and RT1 (Murata NCP15XV103J03RC) | behavioural resistor, ln(R/R25) = b1·x + c1·x², x = 1/T − 1/298.15 K, fitted through R(0 °C) of the table (32.65 kΩ and 32.330 kΩ) and R(50 °C) of B25/50 (3934 K from TDK's R(50 °C) / R25 = 0.3603, and 3900 K); R25 ±1 % and B ±1 % for RT2, R25 ±5 % and B ±3 % for RT1 | [20] [7]; the fit reproduces TDK's characteristic 8016 within 0.03 % at 5, 10, 30, 50 and 60 °C and Murata's table within 0.1 %. The second source of RT2, Murata NXFT15XV103FEAB050 (32.747 kΩ at 0 °C, B25/50 3936 K [7]), moves each trip by at most 0.1 °C |
| BQ25185 TS input | ideal current source of 36.5 to 39.5 µA; thresholds VCOLD entry 0.9575 to 1.0575 V, VCOLD exit 0.7775 to 0.86 V, VHOT entry 0.105 to 0.125 V, button press 90 mV | [1, §5.5] |
| BQ25185 charger output | behavioural current source while CE is below its 1.3 V input-high level: 7 mA below VBATSC = 1.8 V, 20 % of ICHG below VLOWV = 3.0 V, ICHG = 300 A·Ω / R4 above, limited at 4.2 V; with CE high the battery FET is off | [1, §5.5, §6.1.1, Table 6-1] |
| BQ25185 BAT pin without USB | quiescent current of 4 µA; no input structure | [1, §5.5 IQ_BAT]; the clamp D8 sets the negative voltage |
| MMBT3904 Q7 | LTspice standard library `2N3904`, the same die; emitter-base rating 6.0 V; in the corner run also with BF = 40, the data sheet's minimum hFE at 0.1 mA, and BF = 20 below it | LTspice `standard.bjt`; [18] |
| BAT54C D7 in the corner run | LTspice standard library `BAT54`; at 0.088 of its area it gives the data sheet's maximum forward voltage of 240 mV at 0.1 mA and 25 °C; its reverse current bound is twice the typical curve, the data sheet's 2 µA maximum against 1.6 µA typical at 25 V | LTspice `standard.dio`; [8, Table 7, Fig. 2] |
| AO3400A Q4 subthreshold current | 250 µA at the model threshold, falling by a decade per 125 mV; the data sheet gives VGS(th) at 250 µA and no subthreshold slope, so this is a bound, not a characteristic | [5] |
| OUTA of U14 and gate of Q4 | leakage of ±0.1 µA each | [4, §6.5 ILKG]; [5, IGSS] |
| Pack at 0 V with its protection open | 2.5 V cell behind a Schottky diode in the charge direction | the body diode of the pack's discharge switch, as a simplification |
| C8 | Q = C0 · (1 ± 0.2) · (v + k1·v²/2 + k2·v³/3 + k3·v⁴/4), k1 to k3 fitted by least squares to Samsung's DC-bias points of CL21A226MAQNNN | [17] |
| TMP390A2 U14 | switch on CHARGE_TEMPERATURE_OK, closed above the trip, open 5 °C lower; trip 38 °C ± 1.5 °C | [4, §1, Table 7-1] |
| TPS3420D U17 | timer that runs while PB1 is below 0.85 V and VCC is above 1.6 V, resets when PB1 goes high; RST open drain of 60 Ω after 10, 12.5 or 15 s | [3, §6.3, §6.5, §6.6, §7.4] |
| TPS63802 U5 in `power_latch.net` | EN comparator 1.10 V rising, 1.00 V falling; UVLO 1.7 V; 3.3 V behind 0.5 Ω into 66 µF with an 80 mA load | [2, §8.5]; the load and the output stage are simplifications that only set the rail's on and off times |
| TPS63802 U5 in `converter_startup.net` and `converter_load_step.net` | Texas Instruments' *TPS63802 Unencrypted PSpice Transient Model Package*, SLVMCX1C, file `TPS63802_TRANS.LIB` [14] | Its licence keeps it out of the repository: download the package, unzip it and pass the folder that holds `TPS63802_TRANS.LIB` with `--vendor-models`. The model writes the XOR of its XNOR2 gate as `^`, which LTspice reads as a power; the runner's copy states the same gate as an inequality of the two comparisons |
| ESP32-S3 module | the firmware sets POWER_HOLD, following 3V3, once a set boot delay has passed and the button has been held for 2 s since 3V3 came up, and releases it at a set time | swept, because the firmware sets it |
| AO3400A (Q2, Q4) | VDMOS, VGS(th) 0.65 / 1.05 / 1.45 V, Kp for RDS(on) = 32 mΩ at 4.5 V | [5] |
| AO3401A (Q1, Q3) | VDMOS, VGS(th) −0.5 / −0.9 / −1.3 V, Kp for RDS(on) = 60 mΩ at −4.5 V; drain leakage 1 µA at 25 °C, 5 µA at 55 °C | [6] |
| AO3401A Q3 in `reverse_cell_hot_plug.net` | VDMOS as above with Rg 7.8 Ω, Cgs 590 pF, Cgd from 55 pF (at −15 V) up to 170 or 450 pF near 0 V, Coss − Crss 25 pF; Ciss 645 pF, Coss 80 pF, Crss 55 pF at −15 V, Qgd 2.5 nC | [6] |
| SN74AXC4T774 A outputs | a step behind 15 to 56 Ω: VOH at least 1.2 V at −8 mA and VCCA 1.65 V gives at most 56 Ω | [19, §5.5] |
| BAT54C (D3, D6, D7, D8) | LTspice standard library `BAT54` (Vishay parameters); reverse current of D6 additionally from the data sheet's typical curve: 0.35 µA at 25 °C, 25 µA at 85 °C at 3.3 V | LTspice `standard.dio`; [8, Fig. 2] |
| TLV320DAC3100 headphone driver | ideal voltage source; common mode 1.65 V | [9, §6.3.10.12.1]; the driver's output resistance and ramp settings are not modelled |
| Coupling capacitors C23, C24 | 220 µF each, −28 % at 1.65 V DC bias, ±20 % tolerance | [10] |
| C5, C6, C7, C11 in the converter runs | effective capacitance from Samsung's DC-bias points of CL10A226MQ8NRN at 3.3 V (output) and 3.0 to 4.5 V (input), ±20 %; output ESR 3 mΩ, below the 10 mΩ that TI lists for 22 µF 0603 capacitors, so the damping is not overstated. Without the ESR and with LTspice's default tolerances the vendor model stalls in a time-step loop during the soft start; the converter netlists set reltol 0.003, abstol 1 nA and vntol 10 µV | [17]; [2, Table 10-3] |

The behavioural models above are the TS input, the charger output, the TMP390, the TPS3420, the
TPS63802 and the module. Only the two converter netlists need a vendor model file.

## Not simulated

| Block | Reason |
|---|---|
| Open or unplugged NTC | TS then rises to the charger's internal clamp, whose voltage [1] does not give. The clamp lies above the cold entry threshold, or the charger could not detect cold at all: the cold entry is TS rising past 0.9575 to 1.0575 V with a 26.5 kΩ network [1, §5.5], and only the clamp limits TS once the network is open. The network itself adds no path to ground |
| Charger start-up and charge cycle | TI offers no simulation model of the BQ25185; the charge current and input limit are checked by calculation |
| 1.8 V microphone supply and translator sequencing | the TPS7A2018 and the SN74AXC4T774 are specified for this by their data sheets (both translator ports high-impedance while a supply is below 100 mV); there is no analogue value on the board that decides it |
| Fuel gauge | the MAX17048 measures VBAT directly and has no sense resistor; D8 holds VBAT above −0.3 V with a reversed cell |

## Sources

1. Texas Instruments, *BQ25185 1-Cell, 1A Standalone Linear Battery Charger With Power Path, Factory Mode, and Battery Tracking VINDPM*, SLUSF65B, revised August 2026. https://www.ti.com/lit/ds/symlink/bq25185.pdf, accessed 2027-01-01.
2. Texas Instruments, *TPS63802 2-A, High-Efficient Buck-Boost Converter*, SLVSEU9D, rev. January 2021. https://www.ti.com/lit/ds/symlink/tps63802.pdf, accessed 2026-12-05.
3. Texas Instruments, *TPS342x Low-Power, Push-Button Controllers With Configurable Delay*, SBVS211B, revised April 2015. https://www.ti.com/lit/ds/symlink/tps3420.pdf, accessed 2026-12-05.
4. Texas Instruments, *TMP390 Ultra-Small, Dual-Channel (Hot and Cold Trip), 0.5-µA, Resistor-Programmable Temperature Switch*, SBOS904A, revised August 2020. https://www.ti.com/lit/ds/symlink/tmp390.pdf, accessed 2026-12-03.
5. Alpha and Omega Semiconductor, *AO3400A 30V N-Channel MOSFET*, Rev 3.1, July 2023. https://www.aosmd.com/res/datasheets/AO3400A.pdf, accessed 2026-12-05.
6. Alpha and Omega Semiconductor, *AO3401A 30V P-Channel MOSFET*, Rev 3.1, December 2023. https://www.aosmd.com/res/datasheets/AO3401A.pdf, accessed 2026-12-05.
7. Murata Manufacturing, *NTC Thermistors*, Cat. No. R44C-6, 2015-04-30, resistance-temperature tables of NCP□□XV103 and NXFT15XV103, B constants and tolerances of NCP15XV103 and NXFT15XV103. https://datasheet.lcsc.com/datasheet/pdf/b9c7b6519a004e1695126648bb954e45.pdf?productCode=C98099, accessed 2026-12-12. Cat. No. R44E-15 carries the same XV values in its NXRT15XV103 table, p. 30.
8. Nexperia, *BAT54C Schottky barrier diode*, product data sheet, 2022-07-01, Fig. 2. https://datasheet.lcsc.com/datasheet/pdf/753e903e66757b8dda70f97ac4e46c1b.pdf, accessed 2026-12-01.
9. Texas Instruments, *TLV320DAC3100 Low-Power Stereo Audio DAC With Audio Processing and Mono Class-D Speaker Amplifier*, SLAS671C, rev. January 2017. https://www.ti.com/lit/ds/symlink/tlv320dac3100.pdf, accessed 2026-12-01.
10. Murata Manufacturing, *GRM31CR60J227ME11#* characteristic data, C-DC bias at 25 °C and 0.5 Vrms. https://www.murata.com/en-global/products/productdetail?partno=GRM31CR60J227ME11%23, accessed 2026-12-03.
11. Jauch Quartz, *LP103450JH+PCM 2 wires 70 mm*, MATD 246520, Rev. 1.1, 08/2024 (overcharge detection 4.28 V, overdischarge detection 3.00 V, cable 70 ± 5 mm AWG24). https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2027-01-01.
12. USB Implementers Forum, *Universal Serial Bus Specification*, Revision 2.0, 2000-04-27 (VBUS at the receptacle). https://www.usb.org/document-library/usb-20-specification, accessed 2026-12-01.
13. Texas Instruments, *TCA6416A Low-Voltage 16-Bit I2C and SMBus I/O Expander With Voltage Translation, Interrupt Output, Reset Input, and Configuration Registers*, SCPS194F, revised January 2023, §6.3. https://www.ti.com/lit/ds/symlink/tca6416a.pdf, accessed 2026-12-03.
14. Texas Instruments, *TPS63802 Unencrypted PSpice Transient Model Package*, SLVMCX1C. https://www.ti.com/lit/zip/slvmcx1c, accessed 2026-12-05.
15. Espressif Systems, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, 2026-03-02, recommended operating conditions (VDD33 3.0 to 3.6 V). https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf, accessed 2026-12-01.
16. USB Implementers Forum, *Universal Serial Bus Type-C Cable and Connector Specification* (sink Rd 5.1 kΩ ± 20 %). https://www.usb.org/usb-type-cr-cable-and-connector-specification, accessed 2026-12-05.
17. Samsung Electro-Mechanics, *Component Library*, characteristic data "DC Bias" at 25 °C of CL10A226MQ8NRN and CL21A226MAQNNN (120 Hz, 0.5 Vrms). https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL10A226MQ8NRN, accessed 2026-12-06.
18. onsemi, *MMBT3904L, SMMBT3904L General Purpose Transistor NPN Silicon*, MMBT3904LT1/D Rev. 15, September 2026. https://www.onsemi.com/pdf/datasheet/mmbt3904lt1-d.pdf, accessed 2026-12-06.
19. Texas Instruments, *SN74AXC4T774 4-Bit Dual-Supply Bus Transceiver with Independent Direction Control, Configurable Voltage Translation, and Tri-State Outputs*, SCES898C, revised May 2022. https://www.ti.com/lit/ds/symlink/sn74axc4t774.pdf, accessed 2026-12-12.
20. TDK Electronics (EPCOS), *NTC thermistors for temperature measurement, miniature sensors with bendable wires, series B57861S*, data sheet, March 2013, R/T characteristic 8016 (B57861S0103+040). LCSC C209896, https://www.lcsc.com/product-detail/C209896.html, accessed 2026-12-12.
21. Uniroyal Electronics Global Co., Ltd., *Thick Film Chip Resistors*, data sheet, V.3, 2019-02-12, p. 2, §§2.3–2.4. https://datasheet.lcsc.com/datasheet/pdf/0a975aaa49b7c97f38a963127be4a823.pdf?productCode=C25130, accessed 2027-01-01.
