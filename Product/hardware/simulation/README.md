# Circuit simulations of the main board, revision B

LTspice netlists of the analogue blocks whose values decide whether the board works safely, and a runner
that checks the results against data-sheet limits and the design targets of
[design-notes.md](../design-notes.md).

## Run

```sh
python run_simulations.py                 # LTspice from C:\Program Files\ADI\LTspice; --ltspice <exe> for another path
python run_simulations.py --keep <folder> # keeps the netlists, parameter file, logs and waveforms
python run_simulations.py --vendor-models <folder>   # adds the converter simulation with TI's model
```

Python 3.10 or later with the standard library and LTspice 24 or later. The runner reads the component
values from the generator's design table [`kicad/generator/design.py`](../kicad/generator/design.py), writes
them with the data-sheet figures into `params.inc`, runs every netlist once in LTspice batch mode, one at a
time, and prints one table: block, quantity, minimum, median and maximum over the runs, the limit and its
source, and the result. The exit code is 1 if a limit fails. On its first start LTspice asks once whether to
send usage data; batch runs wait until that dialog is answered.

## Simulations

| Netlist | Block | What it shows |
|---|---|---|
| `cell_temperature_monte_carlo.net` | Charger TS input: RT2 (cell NTC, JP4 1-2) or RT1 (board NTC, JP4 2-3) in series with R40 | Cold cut-off, cold resume and the TS hot trip over the NTC temperature, 400 Monte Carlo runs per sensor over the TS current, VCOLD/VHOT thresholds, R40, NTC R25 and NTC B |
| `cell_temperature_corners.net` | same | Cold cut-off and resume at all 64 combinations of the tolerance limits |
| `cell_temperature_faults.net` | same | TS voltage with a shorted NTC: between the 90 mV button-press level and the 105 mV hot entry, so that a short reads as a fault and not as a button press |
| `cell_temperature_hot_switch.net` | TMP390 U14, Q4, R43 to R45, CE | Temperature at which CE rises above its input-high level and charging stops; CE below its input-low level under the trip |
| `converter_enable.net` | D6, R46, R47, R11, Q1 on EN of the TPS63802 | EN from USB alone and from the latch alone at 0, 25 and 85 °C; EN with both sources off and the drain leakage of Q1; VBUS and USB_POWER_SENSE lifted by the reverse current of D6 on the cell |
| `power_latch.net` | SW1, D3, R10, R27, Q1, Q2, R47, D6, R11, R39, C8, R48, TPS3420 U17 | Switch-on with the firmware asserting POWER_HOLD after a boot delay of 0.3 to 4 s at 3.0, 3.7 and 4.2 V; hold time after a 0.2 s press without firmware; switch-off by the firmware; forced switch-off with a hung firmware at the minimum, typical and maximum timer; slow cell insertion |
| `reverse_cell.net` | Q3, R17, C3, BAT of the BQ25185 | A cell plugged in reversed: VBAT, Q3 voltages and the current into the cell, without USB and with the charger sourcing its trickle current |
| `headphone_frequency_response.net` | C23 + C24, R56, R20, headphone | Low-frequency corner and level into 16, 32, 64 and 300 Ω at the coupling capacitance's tolerance limits |
| `headphone_turn_on.net` | same | Voltage across the headphone while the driver ramps to its common mode in 1 ms to 1 s |
| `converter_startup.net` | TPS63802 U5, L1, C5, C6 + C7, R8 / R9 | Start-up and a load step from 50 mA to 420 mA and back in forced PWM at 3.0, 3.7 and 4.2 V, with the nominal capacitance and with the data sheet's minimum effective capacitance; runs with `--vendor-models` only. Each scenario is a run of its own: 25 to 40 minutes with the nominal capacitance, more than 2 hours with the minimum capacitance in LTspice 26 |

`run_simulations.py` also checks by calculation: the 3.3 V output voltage from R8 and R9, the low-side
feedback resistor, the inductance of L1 against the converter's range, the effective capacitance the
converter needs at its input and output, the charge current set by R4 against the cell and the input
limit, the charge a reversed cell takes during the precharge timer, and the USB-C CC pull-downs.

## Models

| Part | Model | Built from |
|---|---|---|
| NTC RT2 (NXFT15XH103FEAB050) and RT1 (NCP15XH103F03RC) | behavioural resistor, ln(R/R25) = b1·x + c1·x², x = 1/T − 1/298.15 K, fitted through R(0 °C) of the table and R(50 °C) of B25/50 = 3380 K; R25 and B tolerance ±1 % | [7]; the fit reproduces the table's 22.165 kΩ at 5 °C for RT2 within 0.1 % |
| BQ25185 TS input | ideal current source of 36.5 to 39.5 µA; thresholds VCOLD entry 0.9575 to 1.0575 V, VCOLD exit 0.7775 to 0.86 V, VHOT entry 0.105 to 0.125 V, button press 90 mV | [1, §5.5] |
| BQ25185 charger output (reversed cell) | behavioural current source: 7 mA below VBATSC = 1.8 V, 20 % of ICHG below VLOWV = 3.0 V, ICHG = 300 A·Ω / R4 above, limited at 4.2 V | [1, §5.5, §6.1.1, Table 6-1] |
| BQ25185 BAT pin without USB | 1 MΩ and a 1N4148 diode to ground | an assumption: the data sheet gives no input structure of the pin |
| TMP390A2 U14 | switch on CHARGE_TEMPERATURE_OK, closed above the trip, open 5 °C lower; trip 38 °C ± 1.5 °C | [4, §1, Table 7-1] |
| TPS3420D U17 | timer that runs while PB1 is below 0.85 V and VCC is above 1.6 V, resets when PB1 goes high; RST open drain of 60 Ω after 10, 12.5 or 15 s | [3, §6.3, §6.5, §6.6, §7.4] |
| TPS63802 U5 in `power_latch.net` | EN comparator 1.10 V rising, 1.00 V falling; UVLO 1.7 V; 3.3 V behind 0.5 Ω into 66 µF with an 80 mA load | [2, §8.5]; the load and the output stage are simplifications that only set the rail's on and off times |
| TPS63802 U5 in `converter_startup.net` | Texas Instruments' *TPS63802 Unencrypted PSpice Transient Model Package*, SLVMCX1C, file `TPS63802_TRANS.LIB` [14] | Its licence keeps it out of the repository: download the package, unzip it and pass the folder that holds `TPS63802_TRANS.LIB` with `--vendor-models`. The model writes the XOR of its XNOR2 gate as `^`, which LTspice reads as a power; the runner's copy states the same gate as an inequality of the two comparisons |
| ESP32-S3 module | POWER_HOLD follows 3V3 a set boot delay after 3V3 passes 3.0 V and is released at a set time | swept, because the firmware sets it |
| AO3400A (Q2, Q4) | VDMOS, VGS(th) 0.65 / 1.05 / 1.45 V, Kp for RDS(on) = 32 mΩ at 4.5 V | [5] |
| AO3401A (Q1, Q3) | VDMOS, VGS(th) −0.5 / −0.9 / −1.3 V, Kp for RDS(on) = 60 mΩ at −4.5 V; drain leakage 1 µA at 25 °C, 5 µA at 55 °C | [6] |
| BAT54C (D3, D6) | LTspice standard library `BAT54` (Vishay parameters); reverse current of D6 additionally from the data sheet's typical curve: 0.35 µA at 25 °C, 25 µA at 85 °C at 3.3 V | LTspice `standard.dio`; [8, Fig. 2] |
| TLV320DAC3100 headphone driver | ideal voltage source; common mode 1.65 V | [9, §6.3.10.12.1]; the driver's output resistance and ramp settings are not modelled |
| Coupling capacitors C23, C24 | 220 µF each, −28 % at 1.65 V DC bias, ±20 % tolerance | [10] |

The behavioural models above are the TS input, the charger output, the TMP390, the TPS3420, the
TPS63802 and the module. Only `converter_startup.net` needs a vendor model file.

## Not simulated

| Block | Reason |
|---|---|
| Open or unplugged NTC | TS then rises to the charger's internal clamp, whose voltage [1] does not give; the network adds no path to ground, so the result rests on the clamp lying above VCOLD |
| Charger start-up and charge cycle | TI offers no simulation model of the BQ25185; the charge current and input limit are checked by calculation |
| Effective capacitance of C5, C6, C7 under DC bias | the DC-bias curves of the Samsung parts are not part of the design data; the runner prints the fraction of the nominal capacitance each must keep |
| 1.8 V microphone supply and translator sequencing | the TPS7A2018 and the SN74AXC4T774 are specified for this by their data sheets (isolation while a supply is below 100 mV); there is no analogue value on the board that decides it |
| Status light and button LED currents | the forward voltages of the LTST-C19HE1WT and the TL1240 LED are not part of the design data |
| Fuel gauge | the MAX17048 measures VBAT directly and has no sense resistor |

## Sources

1. Texas Instruments, *BQ25185 1-Cell, 1A Standalone Linear Battery Charger With Power Path*, SLUSF65B, rev. August 2026. https://www.ti.com/lit/ds/symlink/bq25185.pdf, accessed 2026-12-05.
2. Texas Instruments, *TPS63802 2-A, High-Efficient Buck-Boost Converter*, SLVSEU9D, rev. January 2021. https://www.ti.com/lit/ds/symlink/tps63802.pdf, accessed 2026-12-05.
3. Texas Instruments, *TPS342x Low-Power, Push-Button Controllers With Configurable Delay*, SBVS211B, revised April 2015. https://www.ti.com/lit/ds/symlink/tps3420.pdf, accessed 2026-12-05.
4. Texas Instruments, *TMP390 Ultra-Small, Dual-Channel (Hot and Cold Trip), 0.5-µA, Resistor-Programmable Temperature Switch*, SBOS904A, revised August 2020. https://www.ti.com/lit/ds/symlink/tmp390.pdf, accessed 2026-12-03.
5. Alpha and Omega Semiconductor, *AO3400A 30V N-Channel MOSFET*, Rev 3.1, July 2023. https://www.aosmd.com/res/datasheets/AO3400A.pdf, accessed 2026-12-05.
6. Alpha and Omega Semiconductor, *AO3401A 30V P-Channel MOSFET*, Rev 3.1, December 2023. https://www.aosmd.com/res/datasheets/AO3401A.pdf, accessed 2026-12-05.
7. Murata Manufacturing, *NTC Thermistors*, Cat. No. R44E-15, resistance-temperature tables of NCP□□XH103 and NXFT15XH103. https://datasheet.octopart.com/NCP15XH103F03RC-Murata-datasheet-20747757.pdf, accessed 2026-12-03.
8. Nexperia, *BAT54C Schottky barrier diode*, product data sheet, 2022-07-01, Fig. 2. https://datasheet.lcsc.com/datasheet/pdf/753e903e66757b8dda70f97ac4e46c1b.pdf, accessed 2026-12-01.
9. Texas Instruments, *TLV320DAC3100 Low-Power Stereo Audio DAC With Audio Processing and Mono Class-D Speaker Amplifier*, SLAS671C, rev. January 2017. https://www.ti.com/lit/ds/symlink/tlv320dac3100.pdf, accessed 2026-12-01.
10. Murata Manufacturing, *GRM31CR60J227ME11#* characteristic data, C-DC bias at 25 °C and 0.5 Vrms. https://www.murata.com/en-global/products/productdetail?partno=GRM31CR60J227ME11%23, accessed 2026-12-03.
11. Jauch Quartz, *LP103450JH+PCM 2 wires 70 mm*, MATD 246520. https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2026-11-30.
12. USB Implementers Forum, *Universal Serial Bus Specification*, Revision 2.0, 2000-04-27 (VBUS at the receptacle). https://www.usb.org/document-library/usb-20-specification, accessed 2026-12-01.
13. Texas Instruments, *TCA6416A Low-Voltage 16-Bit I2C and SMBus I/O Expander With Voltage Translation, Interrupt Output, Reset Input, and Configuration Registers*, SCPS194F, revised January 2023, §6.3. https://www.ti.com/lit/ds/symlink/tca6416a.pdf, accessed 2026-12-03.
14. Texas Instruments, *TPS63802 Unencrypted PSpice Transient Model Package*, SLVMCX1C. https://www.ti.com/lit/zip/slvmcx1c, accessed 2026-12-05.
15. Espressif Systems, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, 2026-03-02, recommended operating conditions (VDD33 3.0 to 3.6 V). https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf, accessed 2026-12-01.
16. USB Implementers Forum, *Universal Serial Bus Type-C Cable and Connector Specification* (sink Rd 5.1 kΩ ± 20 %). https://www.usb.org/usb-type-cr-cable-and-connector-specification, accessed 2026-12-05.
