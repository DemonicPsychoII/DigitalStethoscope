# Main board, revision B: design notes

The main board carries the whole electronics of the device on one rigid 6-layer PCB of
114.3 × 36.0 × 1.6 mm. Its outline, holes and every part the housing touches follow the
[electromechanical interface](../mechanical/electromechanical-interface.md); section 10 lists the
places where the board differs from it. Bracketed numbers point to the sources at the end.

| File | Content |
|---|---|
| [altium/](altium/) | Altium Designer project: `DigitalStethoscope.PrjPcb`, five schematic sheets, PCB, libraries with 3D models, output job |
| [kicad/](kicad/) | Source design in KiCad 9 and the generator scripts that build it ([kicad/generator](kicad/generator/)) |
| [releases/rev-B/](releases/rev-B/README.md) | JLCPCB order files: Gerber and drill, ODB++, BOM, placement, schematic, assembly drawings, board STEP |
| [../firmware/boards/digital_stethoscope_rev_b.overlay](../firmware/boards/digital_stethoscope_rev_b.overlay) | Zephyr devicetree overlay with the pin map below |

## 1. Block diagram

```mermaid
flowchart LR
  USB[USB-C J2] -->|VBUS| ESD1[USBLC6 + SMF12A]
  ESD1 --> CHG[BQ25185 charger<br/>power path]
  CELL[Cell J3<br/>Jauch LP103450] --> RPP[AO3401A<br/>reverse polarity] -->|VBAT| CHG
  RPP --> FG[MAX17048<br/>fuel gauge]
  CHG -->|VSYS 3.0-4.6 V| BB[TPS63802<br/>buck-boost 3.3 V]
  BTN[Start/Stop SW1] --> LATCH[Power latch<br/>Q1, Q2, D3]
  LATCH -->|EN| BB
  TIMER[TPS3420<br/>10-15 s timer] -->|pulls EN low| BB
  BTN --> TIMER
  ESD1 -->|VBUS through R46 and D6| LATCH
  BB -->|3V3| MCU[ESP32-S3-WROOM-1<br/>N16R8]
  BB --> LDO[TLV75518 1.8 V]
  BB -->|ferrite| DAC[TLV320DAC3100]
  LDO -->|DVDD| DAC
  BB -->|ferrite| MLDO[TPS7A2018 1.8 V]
  MLDO --> MIC[T5848]
  MIC <-->|1.8 V| TR[SN74AXC4T774]
  TR <-->|I2S0, 3.3 V| MCU
  MCU <-->|I2C 0x20| EXP[TCA6416A<br/>expander]
  MCU -->|SPI, BL PWM| DISP[Display J5]
  EXP -->|RST, CS| DISP
  MCU -->|I2S1 + MCLK| DAC
  MCU <-->|I2C| DAC
  MCU <-->|I2C| FG
  DAC -->|2 × 220 µF per channel| JACK[3.5 mm jack J1]
  MCU <-->|USB Serial/JTAG| ESD1
  UI[Encoders E1/E2, slide SW2,<br/>RGB D1, button LED] <--> MCU
```

## 2. Power tree

| Rail | Source | Loads | Current | Derivation |
|---|---|---|---|---|
| VBUS 5 V | USB-C, 5.1 kΩ Rd on CC1 and CC2 | BQ25185 input, charge LED | ≤ 500 mA | input limit of the BQ25185 set by R3 = 18 kΩ (ILIM500, VBATREG 4.2 V) [6, Table 6-1] |
| VBAT | cell through Q3 | BQ25185 BAT, MAX17048 | charge 441 mA | ICHG = KISET / RISET = 300 A·Ω / 680 Ω [6, §6.1.1.4] |
| VSYS | BQ25185 SYS | TPS63802, power latch | ≤ 0.6 A peak | 3.3 V × (0.355 A + 0.05 A) / (0.85 × 3.0 V) at the lowest cell voltage; 355 mA Wi-Fi TX peak [1, Table 5-4], 85 % efficiency [15, Fig. 10-5] |
| 3V3 | TPS63802, 511 kΩ / 91 kΩ divider | ESP32-S3 module, LEDs, pull-ups, LDO | 0.42 A peak | 355 mA module peak [1] + 30 mA headphone driver + 2 × 4.5 mA button and status LEDs + 20 mA rest |
| 3V3_AUDIO | 3V3 through FB1 | DAC3100 AVDD, HPVDD, SPKVDD | ≤ 30 mA | 2 × 30 mW into 16 Ω at 3.3 V [26, §6.3.10.12.1] |
| 3V3_MICROPHONE | 3V3 through FB2 | TPS7A2018 U20 input | ≤ 0.4 mA | 1V8_MICROPHONE load plus the 6.5 µA quiescent current of U20 [41] |
| 1V8_MICROPHONE | TPS7A2018 U20 | T5848 U10, A side of U15 | ≤ 0.4 mA | 310 µA in high-quality mode, 120 µA in low-power mode at 1.8 V [19, Tables 2 and 3] |
| DISPLAY_SUPPLY | 3V3 through the 0 Ω link R63 | display module at J5 | module load | outside the 0.42 A of the 3V3 row |
| 1V8 | TLV75518 from 3V3 | DAC3100 DVDD | ≤ 5 mA | DVDD supply current [26, §4.5] |

VOUT = 0.5 V × (1 + 511 kΩ / 91 kΩ) = 3.31 V [15, §10.2.2.5]. Off-state drain from the cell:
BQ25185 battery-only quiescent current 4 µA [6], MAX17048 in sleep with SDA and SCL low 0.5 µA
[12], TPS63802 shutdown 0.045 µA typical [15, §8.5], TPS3420 standby 350 nA typical at 3.3 V and
at most 1.2 µA at 6.5 V up to 85 °C [43, §6.5], TMP390 0.5 µA typical and 1 µA maximum for VDD up
to 3.3 V [38, §6.5]; the latch resistors carry no current while the button is released, apart
from the reverse current of D3 through R10, and D6 sees no reverse voltage while EN and VBUS are
both at 0 V. The pull-ups of the charge-permission and charger-status lines (R43, R5, R49, R50) run
from VBUS and carry nothing without USB.

**USB budget.** The input takes at most the 500 mA limit set by R3, at least 450 mA [6, §5.5 ILIM].
The charger asks for 441 mA, and the 3.3 V rail takes up to 3.3 V × 0.42 A / (0.85 × 4.5 V) =
0.36 A from VSYS at its 4.5 V regulation with USB [6, §5.5 VSYS_REG] [15, Fig. 10-5], plus the
display module. The sum exceeds the input limit. The power path then serves the system first: when
VSYS falls to the DPPM threshold, 100 mV above VBAT, the charger lowers the charge current, and if
the system load alone exceeds the input limit, the cell supplements the difference through the
battery FET [6, §6.3.2, §6.3.3]. The device therefore runs from USB with Wi-Fi, audio and the
display on, charging with the current left over.

## 3. Pin map

GPIO35 to GPIO37 are wired to the octal PSRAM inside the module and stay unconnected [1, §3].
Every GPIO of the MVP keeps its function except Start/Stop, which moves from GPIO16 to GPIO3 because
GPIO15 and GPIO16 carry the 32.768 kHz crystal; "MVP" names the pin of the DevKitC carrier it replaces
([esp32s3_devkitc_procpu.overlay](../../Development/system/coding/app/boards/esp32s3_devkitc_procpu.overlay)).

| GPIO | Module pin | Net | Function | Level | MVP |
|---|---|---|---|---|---|
| 0 | 27 | BOOT | download mode, BOOT button S3, 10 kΩ pull-up | low = download | same |
| 1 | 39 | VOLUME_RIGHT_A | right wheel E2, phase A, PCNT unit 1 signal | 10 kΩ pull-up | potentiometer wiper |
| 2 | 38 | VOLUME_RIGHT_B | right wheel E2, phase B, PCNT unit 1 control | 10 kΩ pull-up | — |
| 3 | 15 | START_STOP_BUTTON | Start/Stop button through D3, 10 kΩ pull-up; strapping pin of the JTAG source, ignored with the default eFuses [2, Table 3-5] | low = pressed | GPIO16 |
| 4 | 4 | MICROPHONE_CLOCK | I2S0 bit clock to U15 through R68 (33 Ω) | | same |
| 5 | 5 | MICROPHONE_WORD_SELECT | I2S0 word select to U15 through R69 (33 Ω) | | same |
| 6 | 6 | MICROPHONE_DATA | I2S0 data in from U15 through R70 (33 Ω); the 10 kΩ SD pull-down R25 sits on the 1.8 V side | | same |
| 7 | 7 | VOLUME_LEFT_A | left wheel E1, phase A, PCNT unit 0 signal | 10 kΩ pull-up | — |
| 8 | 12 | DAC_MASTER_CLOCK | I2S1 master clock for the DAC | | — |
| 9 | 17 | I2C_DATA | I2C data: DAC 0x18, expander 0x20, fuel gauge 0x36; 4.7 kΩ | | — |
| 10 | 18 | I2C_CLOCK | I2C clock; 4.7 kΩ | | — |
| 11 | 19 | DISPLAY_DATA_MCU | display SPI MOSI (FSPID) through R60 (33 Ω) | | — |
| 12 | 20 | DISPLAY_CLOCK_MCU | display SPI clock (FSPICLK) through R61 (33 Ω) | | — |
| 13 | 21 | DISPLAY_DATA_COMMAND | display D/C | high = data | — |
| 14 | 22 | STATUS_BLUE | status LED blue cathode, 100 Ω, LEDC channel 2 | low = on | — |
| 15 | 8 | XTAL_32K_P | 32.768 kHz crystal Y1 | | — |
| 16 | 9 | XTAL_32K_N | 32.768 kHz crystal Y1 | | — |
| 17 | 10 | START_STOP_LIGHT | red LED of the Start/Stop button, 330 Ω | high = on | same |
| 18 | 11 | FILTER_RAW | slide switch, rear position | low = selected | same |
| 19 | 13 | USB_DATA_MINUS_MODULE | USB Serial/JTAG D−, 22 Ω | | USB on the DevKitC |
| 20 | 14 | USB_DATA_PLUS_MODULE | USB Serial/JTAG D+, 22 Ω | | USB on the DevKitC |
| 21 | 23 | FILTER_MURMUR | slide switch, middle position | low = selected | same |
| 38 | 31 | DISPLAY_BACKLIGHT_MCU | display backlight PWM through the 0 Ω link R64; R65 100 kΩ pull-down | high = on | — |
| 39 | 32 | VOLUME_LEFT_B | left wheel E1, phase B, PCNT unit 0 control | 10 kΩ pull-up | — |
| 40 | 33 | DAC_BIT_CLOCK | I2S1 bit clock | | same |
| 41 | 34 | DAC_WORD_CLOCK | I2S1 word clock | | same |
| 42 | 35 | DAC_DATA | I2S1 data out | | same |
| 43 | 37 | UART_TRANSMIT | UART0 TX, TP24 and Tag-Connect pin 5 | | same |
| 44 | 36 | UART_RECEIVE | UART0 RX, TP25 and Tag-Connect pin 6 | | same |
| 45 | 26 | DAC_RESET | DAC3100 reset, 100 kΩ pull-down | low = reset | — |
| 46 | 16 | POWER_HOLD | keeps the 3.3 V converter on, 100 kΩ pull-down | high = hold | — |
| 47 | 24 | STATUS_GREEN | status LED green cathode, 100 Ω, LEDC channel 1 | low = on | — |
| 48 | 25 | STATUS_RED | status LED red cathode, 330 Ω, LEDC channel 0 | low = on | WS2812 data |
| EN | 3 | MODULE_ENABLE | reset: 10 kΩ / 1 µF, RESET button S4, buck PG | low = reset | same |

GPIO11 and GPIO12 are the IO_MUX pins of FSPI data and clock [2, Table 2-1].

**Expander U16, TCA6416A at 0x20 (ADDR low [42, Table 8-3]).** It carries only lines whose loss
leaves listening, volume, Start/Stop, power and charging working. The firmware polls it; INT goes
to TP40 with the 10 kΩ pull-up R58, and RESET is pulled up by R59. Every port is an input after
power-on [42, Table 5-1]; inputs accept up to 5.5 V above VCCP [42, §8.3.2], so the VBUS-derived
lines need no divider beyond the one of USB_POWER_SENSE.

| Port | Pin | Net | Function | Level |
|---|---|---|---|---|
| P00 | 1 | FILTER_BPM | slide switch, front position | low = selected |
| P01 | 2 | HEADPHONE_DETECT | jack tip switch through 15 kΩ, clamped by D5 | high = plug in |
| P02 | 3 | FUEL_GAUGE_ALERT | MAX17048 ALRT, 10 kΩ pull-up to 3V3 | low = alert |
| P03 | 4 | CHARGER_FAULT | BQ25185 STAT1, R5 100 kΩ pull-up to VBUS | low = fault [6, Table 6-2] |
| P04 | 5 | CHARGER_STATUS | BQ25185 STAT2, R49 100 kΩ pull-up to VBUS | low = charging [6, Table 6-2] |
| P05 | 6 | USB_POWER_SENSE | VBUS through R50 10 kΩ / R51 15 kΩ | high = USB present |
| P06 | 7 | DISPLAY_RESET | display reset, R66 100 kΩ pull-up | low = reset |
| P07 | 8 | DISPLAY_CHIP_SELECT | display chip select, R67 100 kΩ pull-up | low = selected |
| P10–P17 | 10–17 | — | unused; the firmware sets them to outputs | |

**Filter slide SW2.** The C&K JS203011SCQN is a double-pole three-position switch; its commons,
terminals 3 and 7, are on GND and its two poles work in parallel, so each position closes two
contacts to the same line. Terminal 1 faces the rear. The actuator positions at x 50, 52 and 54
connect terminals 3–1 and 7–5, 3–2 and 7–6, 3–4 and 7–8 [7]:

| Position (rear to front) | x | Contacts | GPIO18 FILTER_RAW | GPIO21 FILTER_MURMUR | P00 FILTER_BPM |
|---|---|---|---|---|---|
| Raw | 50 | 3–1, 7–5 | low | high | high |
| Murmur | 52 | 3–2, 7–6 | high | low | high |
| BPM | 54 | 3–4, 7–8 | high | high | low |

All three lines read high while the actuator moves between two positions. RAW and MURMUR sit on
native pins, so the position stays readable without the expander: BPM is the position in which
neither RAW nor MURMUR is low.

**Volume wheels.** The EC05E1220401 has 12 detents with one full A/B cycle per detent; turned
clockwise seen from above, A changes before B [22] [20, §10]. Both PCNT units take A as the signal
and B as the control input and count +2 per detent clockwise. Rolling a wheel forward turns the
left encoder E1 clockwise and the right encoder E2 counter-clockwise seen from above, because the
thumb drives the outer rim of each wheel towards the front. The volume step is therefore
count(E1) − count(E2), and forward on either wheel is louder.

## 4. Design decisions

| Topic | Decision | Reason |
|---|---|---|
| Module | ESP32-S3-WROOM-1-N16R8, antenna 6.0 mm beyond the board edge, no copper beyond the edge | Same module as the MVP firmware; the antenna area over no copper and outside the base board is Espressif's preferred placement [4, §"General Principles of PCB Layout for Modules"] |
| Module supply | 22 µF + 100 nF at pin 2 | ≥ 10 µF at the module supply input [3, §"Power Supply"] |
| Module reset | EN: 10 kΩ pull-up, 1 µF to GND; TPS63802 PG on EN | RC values from [3, §"Chip Power-up and Reset Timing"]; PG holds EN low until 3V3 is in regulation [15, §8.3.6], which covers a slowly rising or sagging supply |
| Strapping pins | GPIO0 10 kΩ pull-up; GPIO45 and GPIO46 100 kΩ pull-down; GPIO3 open | GPIO0 high selects SPI boot; GPIO45 low selects 3.3 V VDD_SPI for the N16R8 flash; GPIO46 low is required for download mode [2, Table 3-1 Strapping Pins]. GPIO45 and GPIO46 serve as outputs whose idle state matches the strap |
| Converter output capacitors | C6 (22 µF) sits at VOUT (pin 6) under the converter's top-layer pour; C7 (22 µF) sits beside the feedback divider, about 4 mm away, and the router joins it | TI recommends a single 22 µF output capacitor for output voltages up to 3.6 V, placed close to VOUT and PGND, and requires at least 7 µF effective capacitance above 2.3 V (SLVSEU9D §8.3, §10.2.2.3) [15]; C6 meets both at the pin, so C7 adds capacitance for load steps such as Wi-Fi transmit bursts outside the high-frequency loop |
| Stack-up | JLCPCB's default 6-layer build at 1.6 mm, ordered without a stack-up requirement: L1 signals and parts, 3313 prepreg 0.0994 mm, L2 ground, 0.55 mm core, L3 the long signals, 2116 prepreg 0.1164 mm, L4 ground, 0.55 mm core, L5 power (VSYS and 3V3 regions), 3313 prepreg 0.0994 mm, L6 signals and parts under a ground pour | Every layer with fast signals lies on the thin dielectric next to a ground plane: L1 0.0994 mm above L2, L3 0.1164 mm above L4. L6 lies on the power layer and carries few, slow signals. The thicknesses are JLCPCB's for the build without a stack-up requirement [21]. No line needs a controlled impedance: the ESP32-S3 USB runs at full speed, 12 Mbit/s, and its pair is short and length-matched; the antenna is on the module; the SPI and I²S lines have series resistors at the source |
| Display screw holes | Four plain NPTH Ø2.2, H6–H9, without countersink; M2 ultra-low-head screws (0.5 mm head) from the bottom; no copper on any layer within Ø4.9 | Plain holes need no extra machining step, no drawing and no surcharge, so the board is made as drawn. A low-head screw of the same nominal length as the ISO 7046-1 countersunk screw ends 0.05 mm further into the standoff, because its bearing face lies on the board bottom where the countersunk head's top lay 0.05 mm below it; without the countersink's ±0.075 mm seat tolerance the engagement becomes 1.81 ± 0.55 mm, 1.26 to 2.36 mm, inside the 1.0 to 2.4 mm the housing allows in the 2.5 mm standoff bore. The heads stand 0.5 mm below the board instead of 0.05 mm, so the cycled cell keeps 1.35 − 0.45 = 0.90 mm to them, above the 0.7 mm the housing asks. The copper keep-out of Ø4.9 mm stays, because the screws touch the display module's standoffs |
| USB-C retention | USB4105-GF-A-120: four shell stakes of 1.20 mm, the longest GCT offers (0.60, 0.95 and 1.20 mm), soldered into plated holes of the 1.6 mm board, plus the SMT signal pads and shell tabs | No variant has stakes that pass through a 1.6 mm board [9], and the housing keeps the board bottom free of lead ends. The longest stake gives the largest soldered length in the barrel; the plug forces of a hand-held device are taken by these solder joints, which the bring-up plug-force check confirms |
| USB | Native USB Serial/JTAG on GPIO19/20, 22 Ω series, USBLC6-2SC6Y (U2), 5.1 kΩ Rd on each CC pin, a TPD1E10B06 on each CC pin (U18, U19) | Series resistors and the 90 Ω pair from [3, §"USB"]; ESD rating of the USBLC6 [10]; the Rd pull-downs mark the board as a USB-C sink; the CC pins reach the receptacle like the data lines and get the same single-line clamp as the other user-reachable lines [11] U2 is the USBLC6-2SC6Y, ST's AEC-Q101 grade of the USBLC6-2SC6 with the same SOT23-6L pinout (I/O1, GND, I/O2, I/O2, VBUS, I/O1), 3.5 pF maximum I/O capacitance and 12 V clamping at 1 A [59] |
| USB lines | D+ and D− run as a length-matched, coupled pair on the top layer over the unbroken GND plane on L2: 0.2 mm tracks with a 0.2 mm gap | The ESP32-S3 USB Serial/JTAG controller runs at full speed, 12 Mbit/s [2]; at that rate a short, length-matched pair over a continuous ground plane needs no controlled impedance, so the board needs no paid stack-up |
| VBUS surge | SMF12A TVS | 12 V stand-off keeps 5 V and 9 V-capable chargers out of conduction; 19.9 V clamp stays under the 25 V tolerance of the BQ25185 input [6, §1] [27] |
| Charger | BQ25185, ILIM 500 mA, VBATREG 4.2 V, ICHG 441 mA (R4 = 680 Ω), CE from the temperature switch | 500 mA fits a plain USB 2.0 port; 4.2 V is the charge voltage of the Jauch cell [18]. The charger stops with a latched fault when a charge does not terminate within its fixed 360 min safety timer [6, §5.5 tMAXCHG, §6.3.7.7]. At the lower accuracy limit of −10 % [6, §5.5 ICHG_ACC], 441 mA becomes 397 mA, which delivers the 1920 mAh typical capacity of the cell [18] in 1920 mAh / 397 mA = 4.8 h of constant current and leaves 1.2 h of the timer for the constant-voltage taper to the 10 % termination current [6, §5.5]. 441 mA is 0.23 C, inside the cell's maximum charge current of 1.0 C [18]. At the upper accuracy limit of +10 % it becomes 485 mA, above the 450 mA minimum of the 500 mA input limit [6, §5.5 ILIM]; the charger then holds the input at its limit and reduces the charge current [6, §6.1], which only lengthens the charge, and the lower charge-current limit above sets the charge time. With the device off, the input limit leaves at least 450 mA less the few milliamperes of the off-state loads for the cell, more than the 397 mA lower limit. The input limit cannot rise: the next setting is 1050 mA, beyond a USB 2.0 port [6, Table 6-1]. The system load shares the input limit while USB keeps the 3.3 V rail on. The linear charger dissipates (5 V − 3.7 V) × 0.441 A = 0.57 W at the nominal cell voltage and up to (5 V − 3.0 V) × 0.441 A = 0.88 W from an empty cell, where its thermal regulation reduces the current [6, §1] The input draws up to this limit as soon as VBUS is present: J2's CC pins carry only the 5.1 kΩ Rd of a sink, which reads no source capability, and charging does not wait for the host to configure the device, while USB 2.0 grants an unconfigured device one unit load of 100 mA [29, §7.2.1]. Chargers, Type-C sources and PC ports supply this; a bus-powered hub or a port that enforces the unit load limits or switches off the port, which stops charging and harms nothing. R5 and R49 pull STAT1 and STAT2 up to VBUS, so that they draw nothing from the cell without USB. The pins then see VBUS: up to 5.25 V from a USB 2.0 port [29, §7.3.2] and up to 5.5 V from a Type-C source [61], inside the 5.5 V absolute maximum of the pins [6, §5.1] and, above 5.0 V, beyond TI's recommended pull-up voltage of 5 V [6, §4]; at 100 kΩ the sink current stays at 55 µA, against TI's 1 to 20 kΩ for driving an indicator [6, §4] |
| Charge temperature window | Cold limit on the charger's TS input: the leaded NTC RT2 on the cell (Murata NXFT15XH103FEAB050, 10 kΩ, B25/50 3380 K, R25 and B ±1 %) through JP4 bridged 1-2, or the board NTC RT1 (NCP15XH103F03RC, same R25 and B) with JP4 bridged 2-3, in series with R40 = 2.55 kΩ ±1 %. Hot limit by a TMP390A2 temperature switch U14 beside the charger (trip 38 °C with R41 = 1.87 kΩ, hysteresis 5 °C with R42 = 90.9 kΩ), whose OUTA drives CE through Q4. U14 runs from VSYS with 100 nF (C35); the gate of Q4 takes R43 = 200 kΩ from VBUS and R44 = 200 kΩ to GND; R45 = 100 kΩ pulls CE to VSYS | The cell takes charge only between 0 °C and 45 °C [18]. TS sources 38 µA (36.5 to 39.5 µA) and stops charging below 0.115 V (0.105 to 0.125 V) and above 1.0075 V (0.9575 to 1.0575 V) [6, §5.5]: below 3.03 kΩ (2.66 to 3.42 kΩ) and above 26.5 kΩ (24.2 to 29.0 kΩ). Holding both limits inside 0 to 45 °C over these tolerances needs R(0 °C) / R(45 °C) ≥ 29.0 / 2.66 = 10.9, while the XH material gives 27.445 / 4.911 = 5.6 [39]; a series or parallel resistor only lowers that ratio, so TS keeps the cold limit only and its hot trip lies above 100 °C. R40 sits in a window set by a shorted sensor. A shorted NTC leaves TS at R40 × ITS, which must stay below the hot entry of 0.105 V, so that charging stops, and above the 90 mV at which TS/MR detects a button press [6, §5.5]; a press held for tLPRESS arms factory mode [6, §6.3.8]. R40 > 90 mV / (0.99 × 36.5 µA) = 2.49 kΩ and R40 < 105 mV / (1.01 × 39.5 µA) = 2.63 kΩ; 2.55 kΩ puts a shorted sensor at 92.1 to 101.7 mV. An open or unplugged NTC lets the TS clamp rise above VCOLD [6, §6.3.9.1]: TS reads cold and charging stops. Murata's resistance table for NXFT15XH103 gives 27.445 kΩ at 0 °C, 22.165 kΩ at 5 °C and 10.000 kΩ at 25 °C [39]; interpolated logarithmically, the network R40 + R(T) reaches 26.5 kΩ at 3.17 °C, and the cold limit lies between 0.39 °C and 6.04 °C over the tolerances of the charger, the NTC and R40. RT1 follows the NCP□□XH103 table (27.219 kΩ at 0 °C) [39] and gives 3.01 °C, 0.20 to 5.89 °C. U14 pulls OUTA low above 38 °C ± 1.5 °C (0 to 70 °C) [38, §1, Table 7-1], at the latest at 39.5 °C, and releases it 5 °C lower. OUTA low turns Q4 off, R45 pulls CE above its 1.3 V input-high level, and charging stops; CE low enables charging [6, §4, §5.5]. U14 sits on the bottom side in a window of the cell bay at (51.5, 6.5), facing the cell across at least 0.70 mm of air after cell cycling, 40.9 mm from the charger, which dissipates (VSYS − VBAT) × ICHG ≈ (4.5 V − 3.6 V) × 0.441 A ≈ 0.4 W while charging. It measures the board and the air at the cell's face, not the cell itself; the release's validation test charges an instrumented cell in a warming enclosure and confirms that charging stops before the cell reaches 45 °C. R41 = 2.49 kΩ sets a 42 °C trip [38, Table 7-1] if the board runs warmer than the cell. Charging is possible only while VBUS is present, and the protection is powered exactly then, independent of the 3.3 V rail: U14 runs from VSYS (1.62 to 5.5 V [38, §6.3]), which the charger holds at 4.5 V with USB [6, §5.5], and the gate divider runs from VBUS. The divider keeps OUTA at most 5.5 V × 200 kΩ / 400 kΩ = 2.75 V, inside the pull-up limit of VDD + 0.3 V [38, §6.3] down to a VSYS of 2.45 V, and gives Q4 at least 4.75 V × 0.5 = 2.375 V of gate drive. Without VBUS the gate sits at 0 V, Q4 is off and R45 draws no current from the cell. An open or grounded R41 holds OUTA low [38, §7.3.1]; an open R43 leaves Q4 off through R44. A missing U14, a shorted Q4 or an open R45 shows in the trip test: SETA (TP35) driven above 0.8 × VDD pulls OUTA low [38, §7.3.2]; VDD is VSYS, 4.41 to 4.59 V with USB [6, §5.5], so the test ties TP35 to VSYS (TP2), and charging stops: STAT2 (TP34) goes high and the charge light goes off. 3.3 V lies below 0.8 × VSYS and does not trigger the test |
| Charge light | Green side LED from VBUS through 1 kΩ to STAT2, switched by Q6 (AO3400A): drain on the LED cathode, source on STAT2, gate on STAT1 with R5 = 100 kΩ to VBUS | STAT2 is low while charging; STAT1 low with STAT2 low marks a fault [6, Table 6-2]. Q6 opens the LED path while STAT1 is low, so the light shows charging only and goes off on a fault. The LED and both pull-ups run from VBUS, so they never draw from the cell and work with the 3.3 V rail off |
| Cell protection | AO3401A Q3 in the cell line, gate tied to GND through the 0 Ω link R17; JP1, a bridged solder jumper, between its drain and VBAT. Reversed-cell detector: MMBT3904 Q7 with its emitter on the cell input through R75 = 4.7 kΩ, its base on GND through R73 = 47 kΩ, its collector on the gate of Q4 through R74 = 51 kΩ; one BAT54C (D7, both anodes on GND) clamps that gate, one diode of another BAT54C (D8, pin 2 open) clamps VBAT | The pack carries its own protection circuit [18]; the P-MOSFET conducts in both directions for charge and discharge. Cutting JP1 isolates the cell from the board or lets an ammeter measure the cell current. The gate sits on GND directly: through a resistor, the step of a reversed cell plugged into a running board couples through the gate-drain capacitance and pulls the gate below GND, so Q3 conducts on and drives VBAT negative. Simulated with Q3's capacitances (Ciss 645 pF, Crss 55 pF at −15 V, up to 450 pF near 0 V [33]), a lead of 50 to 500 nH and the threshold range, 100 kΩ let VBAT reach −1.05 V for 0.1 ms with USB and −0.64 V without; with the gate on GND VBAT stays above −0.001 V and Q3's peak current, the board's 10 µF on VBAT discharging into the cell, stays below its 27 A pulse rating [33]. The link keeps the footprint; R17 can take a resistor again if a later revision needs one. A cell plugged in reversed puts CELL_POSITIVE up to 4.2 V below GND. Q3 stays off and its body diode blocks, but with USB the charger would lift BAT with its 7 mA trickle current [6, §5.5 IBATSC] until Q3 turns on and drives that current into the reversed cell. Q7 then conducts: base current flows from GND through R73, and the collector pulls the gate of Q4 below its threshold; Q4 opens, R45 lifts CE above 1.3 V and the charger turns its battery FET off, which also stops the trickle current [6, §6.1.1]. Simulated over cells of −4.2 to −0.8 V, VBUS 4.75 and 5.5 V, −20 to 55 °C, the Q4 threshold at 0.65 and 1.45 V [56] moved by −3 mV/K, Q7 at its minimum gain of 40 [55], the reverse current of D7 at 55 °C and the 1 % resistors at their worse end, CE stays at 4.5 V; a forward cell keeps the gate of Q4 at 1.91 V or more, above its 1.585 V maximum threshold at −20 °C, and CE below 0.4 V. Below 0.8 V the detector cannot conduct; a reversed cell of less than 0.8 V can then take at most the 7 mA trickle current. D7 holds that gate, which is also OUTA of U14, above −0.26 V at −20 °C, inside the −0.3 V limit [38, §6.1], and D8 holds VBAT above −0.16 V against Q3's drain leakage of up to 5 µA at 55 °C [33], inside the −0.3 V limit of BAT [6, §5.1]. A forward cell keeps the base-emitter junction of Q7 reverse-biased by at most 4.2 V, inside its 6.0 V rating [55], and a pack at 0 V with its protection open leaves Q7 off, so the charger still wakes it. Q7 only joins Q4's gate; U14 still stops charging above its trip. With a reversed cell the detector draws 70 to 130 µA from it. D8's one diode adds its reverse current to the off-state current: typically 0.35 µA at 25 °C and 3 µA at 55 °C at 3.3 V [34, Fig. 2]. The LTspice simulations `simulation/reverse_cell.net`, `reverse_cell_corners.net` and `reverse_cell_hot_plug.net` cover forward, reversed and dead cells with and without USB, the corners and the hot plug |
| Fuel gauge | MAX17048 on VBAT, QSTRT and CTG to GND | Pin use from [12, Pin Description]; the gauge sleeps when the I2C lines fall low with the 3.3 V rail off |
| 3.3 V rail | TPS63802 buck-boost, MODE on VSYS through the solder jumper JP3 (bridged 1–2: forced PWM; 2–3: power save), 0.47 µH DFE252012F, 2 × 22 µF 6.3 V 0603 at the output (C6, C7), 22 µF 6.3 V 0603 at the input (C5); JP2, a bridged solder jumper, between the converter output and the 3V3 loads | Buck-boost keeps 3.3 V down to the 3.0 V cut-off of the cell; forced PWM keeps the switching frequency fixed and out of the audio band [15, §8.4]; inductor and output capacitance from [15, Table 10-1]. The converter needs at least 7 µF effective at the output and 4 µF at the input [15, §8.3]. Samsung's DC-bias data for CL10A226MQ8NRN gives −56 % at 3.3 V and −67 % at 4.5 V [54], so C6 and C7 keep 2 × 22 µF × 0.8 × 0.44 = 15.4 µF and C5 keeps 22 µF × 0.8 × 0.33 = 5.75 µF at the highest VSYS, both with the −20 % tolerance. The LTspice simulations `simulation/converter_startup.net` and `converter_load_step.net` with TI's PSpice transient model of the TPS63802 (SLVMCX1C) keep the start-up peak at most 3.46 V over cell voltages of 3.0 to 4.2 V and the smallest to the largest effective capacitance, 3.55 V at the highest setpoint of 3.40 V; a load step from 50 mA to 420 mA at 3.0 V with the smallest capacitance keeps the rail at 3.23 V or more, 3.14 V at the lowest setpoint of 3.22 V, inside the module's 3.0 to 3.6 V [1]. JP2 separates the loads from the converter for a current measurement or a fault search |
| Power latch | Start/Stop pulls the gate of Q1 low through D3, and Q1 drives EN from VSYS through R47 = 10 kΩ and diode 2 of D6; firmware holds Q2 on through GPIO46; 10 kΩ (R10) from the gate of Q1 to VSYS; 100 kΩ (R11) on EN; 22 µF (25 V, 0805, C8) on EN through 100 Ω (R39); VBUS drives EN through 10 kΩ (R46) and diode 1 of D6. D6, a common-cathode BAT54C, OR-s the two sources onto EN | EN thresholds 1.07 to 1.13 V rising, 0.97 to 1.03 V falling [15, §8.5]. While the device is off, the diode of D3 towards the de-energised 3.3 V GPIO is reverse biased and its reverse current flows through R10: typically 0.35 µA at 25 °C and 25 µA at 85 °C at 3.3 V [34, Fig. 2]. Through 10 kΩ that pulls the gate of Q1 at most 0.25 V below VSYS, inside the AO3401A's minimum gate threshold of 0.5 V [33], so the device does not switch itself on when hot; while the firmware holds the device on, R10 draws VSYS / 10 kΩ = 0.42 mA. D6 separates the two sources: VBUS reaches neither Q1 nor its body diode, so no current flows from VBUS into VSYS past the charger's input limit, and diode 1 blocks EN from VBUS on the cell. The latch current is at most 4.2 V / 10.1 kΩ = 0.42 mA, at which D6 drops at most 0.32 V [34, Table 7, 1 mA row], so EN settles at (VSYS − 0.32 V) × 100 kΩ / 110 kΩ ≥ (3.0 V − 0.32 V) × 0.91 = 2.44 V while Q1 conducts, above the 1.13 V maximum rising threshold, and reaches it within (R47 ∥ R11) × C8 × ln(2.44 / (2.44 − 1.13)) = 9.1 kΩ × 22 µF × 0.62 = 0.13 s. R47 also limits the current that charges C8, so neither D6 nor the cell sees an inrush. With USB connected, R46 and R11 divide VBUS: EN = (VBUS − 0.24 V) × 100 kΩ / 110 kΩ = 4.1 V at VBUS = 4.75 V and at most 5.5 V × 100 kΩ / 110 kΩ = 5.0 V, below the 6 V absolute maximum of EN [15, §8.1]. EN passes 1.1 V within (R46 ∥ R11) × C8 × ln(4.1 / (4.1 − 1.13)) = 9.1 kΩ × 22 µF × 0.32 = 65 ms of plugging in, and R46 limits the charging current of C8 from VBUS to 0.5 mA. The 3.3 V rail then stays on for flashing and debugging, also of a blank board, without the button and through every reset; a switch-off by the firmware takes effect (R11 + R39) × C8 × ln(4.1 V / 1.0 V) = 3.1 s after USB is unplugged. Q1 leaks up to 5 µA at a junction temperature of 55 °C [33]; through 10 kΩ and 100 kΩ that is at most 0.5 V on EN, below the 0.97 V threshold, so the leakage cannot switch the converter on. The firmware sets GPIO46 once it has booted and the button has been held for 2 s since 3V3 came up; a press released earlier leaves the device off again. After the firmware releases GPIO46, D6 keeps C8 from discharging into Q1, and C8 holds EN above 1.0 V through R11 and R39. C8 keeps 80 % of its capacitance at 2.5 V and 65 % at 3.5 V [54], and with its −20 % tolerance the simulated hold is 1.5 s at a cell voltage of 3.0 V, 1.8 s at 3.7 V and 2.0 s at 4.2 V; a restarting firmware sets GPIO46 again within that time or the device switches off. The LTspice simulation `simulation/power_latch.net` covers switching on with boot delays of 0.3 to 2.0 s, a press released after 1 s, the release by the firmware and the forced switch-off. BAT54C keeps VSYS off the 3.3 V GPIO |
| Forced switch-off | TPS3420D U17 on VSYS with 100 nF (C36): PB1 on the Start/Stop switch node, PB2 and GND on ground, TS on VCC; its open-drain RST pulls EN low through R48 = 1 kΩ | RST goes low once both push-button inputs have stayed low for tTIMER = 12.5 s (10 to 15 s with TS on VCC) and is released as soon as either input goes high, so the action re-arms on release [43, §6.6, §7.4]. PB2 on ground leaves the button alone in control. The switch node reads high through R10 and D3 while the button is up, above the 0.85 V input-high level, and 0 V while it is pressed [43, §6.5]. During the pull-down the sources of EN are VBUS through R46 and D6 and VSYS through Q1, R47 and D6, both held by the button: their Thevenin equivalent with R11 is at most 4.58 V behind 4.76 kΩ at VBUS 5.5 V and VSYS 4.59 V, the upper SYS regulation limit [6, §5.5]. RST sinks 0.8 mA, at which its output resistance of at most 0.3 V / 5 mA = 60 Ω [43, §6.5] adds 0.05 V, so EN ≤ 4.58 V × 1.06 kΩ / 5.82 kΩ = 0.84 V, below the 0.97 V minimum falling threshold [15, §8.5]; on the cell alone EN ≤ 0.38 V. C8 discharges through R39 and R48 with at most 4.2 V / 1.1 kΩ = 3.8 mA, inside the 5 mA test current of the output-low level. The converter stops, the module loses its supply and GPIO46 with it, so a hung firmware cannot keep the device on. The timer runs from VSYS, independent of the module. The firmware's own actions on the same button end at 5 s (section 4, power states), well before the 10 s minimum of the timer |
| DAC | TLV320DAC3100 with MCLK from GPIO8, reset on GPIO45 | The Zephyr `ti,tlv320dac` driver derives its clock dividers from MCLK and needs `reset-gpios` [28]; RESET held low until the rails are up gives a pop-free start, because the headphone drivers stay off after reset and power up with soft stepping [26, §6.3.10.12] |
| DAC supplies | AVDD, HPVDD, SPKVDD on 3V3_AUDIO behind a 120 Ω ferrite; IOVDD 3V3; DVDD 1.8 V LDO; 100 nF + 10 µF per supply | Supply ranges and the decoupling of [26, §4.3, Figure 7-1]; SPKVDD ≥ AVDD avoids leakage [26, §4.3 note 1]; the ferrite keeps converter ripple out of the analogue supply |
| Headphone coupling | Two 220 µF 6.3 V X5R 1206 capacitors per channel (Murata GRM31CR60J227ME11L; C23 and C24 left, C25 and C26 right); ferrite beads FB3 and FB4 (Murata BLM15AX601SN1D: 600 Ω ± 25 % at 100 MHz, 0.34 Ω DC resistance, 500 mA [58]) in series behind them; bleed to GND 3.3 kΩ on the tip (left, R20), 10 kΩ on the ring (right, R21) | AC-coupled outputs [26, §6.3.10.12.1] into headphones of at least 32 Ω (product requirement). The outputs sit at the 1.65 V common mode; Murata's DC-bias curve for this part gives −28 % at 1.65 V (25 °C, 0.5 Vrms) [44], so each channel keeps 440 µF × 0.72 = 317 µF. The bleed resistor lies in parallel with the headphone: 32 Ω ∥ 3.3 kΩ = 31.7 Ω, and fc = 1 / (2π × 31.7 Ω × 317 µF) = 15.8 Hz; with the −20 % capacitance tolerance 253 µF and 19.8 Hz, below the 20–200 Hz of heart sounds. The beads add their 0.34 Ω: fc = 1 / (2π × 32.03 Ω × 317 µF) = 15.7 Hz, 19.6 Hz at 253 µF, and the level drops by 20 × log10(31.69 / 32.03) = −0.09 dB. On the board the outputs run beside the display clock; the beads keep its harmonics off the headphone cable, which leaves the housing and would radiate them |
| Jack detect | Tip switch pin 4 with 10 kΩ (R22) to 3V3, then 15 kΩ (R38) in series to expander port P01; one diode of a BAT54C (D5, pin 1) from GND to P01, the anode of the second diode (pin 2) open; the 3.3 kΩ tip bleed (R20) | With no plug the switch touches the tip, and R20 pulls the switch node to 3.3 kΩ / 13.3 kΩ = 0.25 of VCCP, at most 0.252 with 1 % resistors, below the input-low limit of 0.3 × VCCP [42, §6.3]; a plug opens it [8, schematic SJ-3524]. With a plug in, the reverse current of the diode at 3.3 V flows through R22 and R38: typically 0.35 µA at 25 °C and 25 µA at 85 °C [34, Fig. 2], so the high level drops by 9 mV at 25 °C and by 25 µA × 25 kΩ = 0.63 V to 2.67 V at 85 °C, still above the 2.31 V input-high limit of 0.7 × VCCP [42, §6.3]; the data sheet's maximum of 2 µA applies at 25 V and 25 °C only [34, Table 7]. One diode instead of two halves this current. With no plug the tip also carries the headphone signal around its 0.82 V bias. The driver output stays between 0 V and HPVDD = 3.3 V around a common mode of at most AVDD / 2 = 1.65 V [26, §6.3.10.12.1], so the coupling capacitors hold at most 1.65 V − 0.82 V = 0.83 V and the tip falls at most 0.83 V below ground. Through R38 that drives at most 0.83 V / 15 kΩ = 55 µA into the diode, and at 0.1 mA the BAT54C clamps P01 at most 0.24 V below ground [34, Table 7], inside the −0.5 V input minimum [42, §6.3] |
| Microphone | TDK T5848 (MMICT5848-00-012) U10 on 1V8_MICROPHONE from its own TPS7A2018 LDO U20, which takes 3V3 behind the ferrite FB2; 1 µF at the LDO input and output, 100 nF X7R at microphone pin 7. An SN74AXC4T774 U15 with VCCA on 1V8_MICROPHONE and VCCB on 3V3 translates SCK (bit 1) and WS (bit 2) from B to A, DIR low, and SD (bit 3) from A to B, DIR on VCCA; bit 4 runs B to A with B4 on ground; OE on ground. 33 Ω links R68, R69, R70 on the 3.3 V side, 47 Ω series resistors R76 (SCK) and R77 (WS) at the A outputs of U15, 10 kΩ SD pull-down R25 on the 1.8 V side, LR on ground through the 0 Ω link R71 (left slot), WAKE and THSEL open. 0.6 mm NPTH sound hole under the port, TDK's ring land 1.025/1.625 mm with TDK's four paste arcs 1.125/1.625 mm, and a 1.9 mm keep-out that holds the top-layer ground pour off the ring. Test points on SCK, WS and SD at 1.8 V (TP43 to TP45) and on 1V8_MICROPHONE (TP10) | The T5848 reaches −3 dB at 27 Hz and 68 dBA SNR in its high-quality mode [19, Tables 1 and 2], against the ICS-43434's response specified from 60 Hz and 65 dBA [45, p. 1, Table 2], and is in production at TDK, where the ICS-43434 is end of life [46]; heart sounds reach down to 20 Hz. Its supply is 1.62 to 1.98 V, the absolute maximum 1.98 V, and its inputs take at most VDD + 0.3 V or 1.98 V, whichever is less [19, Tables 1 and 8]. U20 holds 1.8 V within ±40 mV [41, §5.5], at most 1.84 V. The microphone's power-supply rejection of −82 dBFS at 20 Hz for 100 mV on VDD [19, Table 2] meets a rail on which U20 suppresses 3V3 ripple by 95 dB at 100 Hz and 1 kHz [41, §5.5]; a rail of its own also keeps the DAC's digital current off the microphone supply. The translator holds both ports high-impedance while either supply is below 100 mV [47, §1, §7.3], so the microphone never sees SCK or WS without its supply, as TDK asks [19, §6.1.2]; directions and enable are wired, and no input floats. U15 delays SCK and WS by at most 6 ns and SD by at most 7 ns at VCCA 1.8 V and VCCB 3.3 V [47, §5.11]. SD becomes valid at most 75 ns after the falling SCK edge [19, Table 7], so it reaches the ESP32-S3 at most 6 + 75 + 7 = 88 ns after its own falling edge; at 3.072 MHz with the 45 % minimum duty cycle [19, Table 7] the rising sampling edge follows 146 ns later, and at 2.048 MHz 220 ns later. The microphone selects its mode from the clock: 600 to 800 kHz with 48 clocks per frame (low power, 16 kHz × 48 = 768 kHz) or 2.0 to 3.7 MHz with 64 clocks per frame (high quality, 32 kHz × 64 = 2.048 MHz); both run on the same copper [19, Table 7, §6.3]. Pin use and decoupling [19, Table 10]; TDK names 100 kΩ for the SD pull-down and 10 kΩ where SD must discharge faster [19, §6.3.1]: 10 kΩ with the 22 pF of the line and the inputs gives 0.22 µs, against 2.2 µs with 100 kΩ, so the line has settled when U15 samples it, also in the low-power mode, whose frames end without trailing zero bits; WAKE and THSEL may stay open without acoustic activity detection [19, Table 10]. The hole lies in the recommended 0.5 to 1.0 mm range [19, §9], and the land and the paste are TDK's [19, Figs. 37 and 38]: the ring keeps 0.2125 mm of copper to the hole wall, above the 0.2 mm the fabricator holds between copper and a non-plated hole [57], and its paste arcs are 0.25 mm wide, an area ratio of 0.8 on a 0.12 mm stencil, above the 0.66 that IPC-7525 names for a reliable print [60]. The inner planes keep the board's 0.2 mm hole clearance. The 1.8 V clock and word select run 38 and 52 mm through the board, with test-pad stubs of 31 and 13 mm; driven without series resistance by the fast A outputs of U15 (at most 56 Ω output resistance from VOH at −8 mA [47, §5.5]), they overshoot the microphone's 1.98 V input limit (LTspice `simulation/microphone_lines.net`: up to 3.09 V at a 15 Ω driver, 0.3 ns edges and a 65 Ω line). R76 and R77 at the outputs keep the peak at U10 at most 1.89 V over lines of 45 to 65 Ω, drivers of 15 to 56 Ω and edges of 0.3 to 1 ns |
| Expander | TCA6416A U16 at 0x20 on the I2C bus, VCCI and VCCP on 3V3, 100 nF (C39), INT and RESET pulled up | The ESP32-S3 has no free GPIO for a four-wire SPI display with backlight PWM once PSRAM, straps, the crystal, native USB, UART0, both I2S links, the encoders and the latch are assigned (section 3). The expander takes the lines that change slowly and whose loss leaves listening, volume, Start/Stop, power and charging working: charger status, USB presence, jack detect, gauge alert, the BPM contact and the display's reset and select. The encoders stay on native pins for the hardware pulse counter, and both I2S links and UART0 stay native |
| Display | Four-wire SPI on GPIO11 (MOSI), GPIO12 (SCK), GPIO13 (D/C), with 33 Ω in MOSI and SCK; backlight PWM on GPIO38 through the 0 Ω link R64; chip select and reset from the expander with 100 kΩ pull-ups R67 and R66; backlight held off by R65 = 100 kΩ; supply from 3V3 through the 0 Ω link R63 with 10 µF (C40). The display is the Waveshare 1.28inch LCD Module; the wires of its PH2.0 cable are soldered to the pads J5: pad 1 to module pin 8 (VCC), 2 to 7 (GND), 3 to 6 (DIN), 4 to 5 (CLK), 5 to 4 (CS), 6 to 3 (DC), 7 to 2 (RST), 8 to 1 (BL) | The module carries the panel, a TXB0108 translator, an RT9193-33 regulator and an 8050 backlight transistor with a 10 kΩ base pull-down, so an open BL leaves the backlight off; its header pin order is from the module schematic [50]. The panel's FPC carries GND, LEDK, LEDA, VDD, GND, GND, D/C, CS, SCL, SDA, RESET, GND [51], the same signals as the panel connector of the schematic. The GC9A01A's 4-line serial interface takes SCL, SDA, CSX and D/CX [48, §4.5.2]; the board writes only and wires no read line. GPIO11 and GPIO12 are the IO_MUX pins of FSPI [2, Table 2-1]. The TXB0108 needs pull resistors above 50 kΩ [52, §4 note C], hence 100 kΩ on RST, CS and BL. The pull resistors give defined levels while the expander ports are inputs after reset and while GPIO38 floats: display deselected, out of reset, backlight off. Removing R63 or R64 isolates a faulty module or backlight without affecting any other function. The chip select changes only around display transfers, so the slow expander path costs no audio time. The module is 9.2 mm high overall [53] |
| Status light | LTST-C19HE1WT common anode on 3V3, cathodes on LEDC PWM through 330 Ω (red) and 100 Ω (green, blue) | Pin assignment R 1, G 2, B 3, anode 4 [10]; ≈ 4 mA red, ≤ 6 mA green and blue at a light-pipe distance of 0.72 mm |
| Controls | Slide switch common on GND with 10 kΩ pull-ups; encoders with 10 kΩ / 10 nF | The MVP decoder reads the same three active-low lines; RC of 0.1 ms debounces the contacts before the PCNT glitch filter |
| ESD | SRV05-4 on the encoder lines and on the filter and Start/Stop GPIOs, TPD1E10B06 on tip, ring and the Start/Stop contact, USBLC6 on USB | Every line a user touches through the housing; the Start/Stop contact also connects to VSYS through the latch, so it gets a rail-free bidirectional TVS instead of the SRV05-4, whose steering diodes would switch the device on through the 3V3 rail while it is off [11] |
| Ground | Solid GND plane on In1; GND pour on top and bottom; ground vias along the edge | A continuous reference plane under every signal; the audio parts sit together at the rear next to the jack, so digital return currents do not cross them, instead of splitting the plane as [26, §9.1] suggests |
| Rules | 0.15 mm track and space, 0.3/0.6 mm vias, 0.3 mm copper to edge. Net class Supply (VBUS, VSYS, VBAT, VBAT_PROTECTED, CELL_POSITIVE, 3V3_CONVERTER, BUCK_SWITCH_INPUT, BUCK_SWITCH_OUTPUT): 0.5 mm track, 0.2 mm clearance, 0.25 mm necks of at most 0.8 mm at 0.5 mm pitch pads; 3V3 runs in its L5 region with 0.25 mm stubs to vias. Net class Power (GND, 3V3, 1V8, 1V8_MICROPHONE, 3V3_AUDIO, 3V3_MICROPHONE, DISPLAY_SUPPLY): 0.25 mm track, narrower necks shorter than 1 mm ending on a pad; two fine-pitch escapes run 0.15 mm wide for longer: the 3V3 pins 21 and 23 of U16 pass the via of pin 22 between them on both sides (1.35 mm each, 2.0 mm to C39), and U7's 3V3 (1.1 mm to C14) and 1V8 (2.6 mm from C16 to its via) run through the 0.53 mm gap between C14 and C16. Net class USB: the pair 0.2 mm wide with a 0.2 mm gap on L1 | Inside JLCPCB's multilayer limits of 0.09 mm track and space and 0.2 mm vias [21] with margin. A 0.5 mm track of 35 µm outer copper has a cross-section of 19.7 mil × 1.38 mil = 27.1 mil²; IPC-2221B's external-conductor chart [49, Fig. 6-4], in the fit I = 0.048 × ΔT^0.44 × A^0.725, gives 0.048 × 10^0.44 × 27.1^0.725 = 1.45 A for a 10 °C rise. The largest supply currents are the 0.6 A VSYS peak and the 0.5 A VBUS limit (section 2), so the margin is at least 1.45 / 0.6 = 2.4. A 0.15 mm track of the same copper (8.1 mil²) carries 0.048 × 10^0.44 × 8.1^0.725 = 0.60 A for a 10 °C rise, and 2.6 mm of it has 1.72 × 10⁻⁸ Ω·m × 2.6 mm / (0.15 mm × 35 µm) = 8.5 mΩ. The module's USB runs at full speed [2]; full-speed edges rise in 4 to 20 ns [29], while a signal crosses the 95 mm pair in about 0.6 ns, so the pair is electrically short and needs no controlled impedance; on the 0.0994 mm prepreg 0.2 mm tracks with a 0.2 mm gap give about 76 Ω differential by the IPC-2141A microstrip equations [21] |
| Converter layout | C5 sits above VIN (pin 10), L1 beside L1 (pin 9) and L2 (pin 7), C6 and C7 below VOUT (pin 6), all on the top layer; locked 0.5 mm top-layer tracks join them, each leaving its 0.5 mm-pitch pad with a 0.3 mm neck; GND pin 8 joins pin 3 under the package, and pin 3 and the grounds of C5, C6 and C7 drop through vias to In1; the feedback divider R8/R9 sits at FB (pin 4), away from the switch nodes | TI's layout guidance keeps the input capacitor, the inductor and the output capacitor on the component side next to their pins with short, wide connections and the ground returns close to the IC [15, §12.1, §12.2]. The switch nodes stay compact, so their copper radiates little; the neck keeps 0.2 mm clearance to the neighbouring pins |
| DAC exposed pad | Five 0.3 mm vias from the exposed pad to the In1 GND plane, at the centre and 1.475 mm from it on both axes; paste as four 1.4 mm squares, 64 % of the pad, around a 0.6 mm cross-shaped gap that holds the vias; the GND pins 1, 11, 16, 18, 20, 25 and 29 tie into the pad on the top layer | The exposed pad is the analogue and digital ground of the DAC3100 [26, Pin Functions]; short ties keep the ground return of the headphone drivers inside the pad. The via positions are those of TI's RHB0032E land pattern, whose stencil example prints 75 % of the pad [26]; the apertures keep paste off the via holes, and TI asks for vias under paste to be filled, plugged or tented [26], here filled and capped (row Vias) |
| Thermal vias | BQ25185: two 0.3 mm vias in the exposed pad, 0.5 mm either side of its centre along its length. Module: four 0.3 mm vias where the gaps between the nine 0.9 mm EPAD segments cross. All filled and capped (row Vias) | Both carry heat into the In1 GND plane: the charger dissipates (5 V − 3.7 V) × 0.441 A = 0.57 W at the nominal cell voltage and up to (5 V − 3.0 V) × 0.441 A = 0.88 W from an empty cell, and soldering the module's EPAD to ground improves its thermal performance [1, §9]. The charger vias sit where TI's DLH0010A land pattern places them [6]; Espressif places the module's thermal vias in the gaps between the EPAD segments [1, Fig. 11-1], and at the crossings the 0.6 mm via pads stay clear of the segments |
| Vias | 0.3 mm drill, 0.6 mm pad, filled with epoxy and capped (JLCPCB's via covering "Epoxy Filled & Capped", its default process for six and more layers, for via diameters of 0.15 to 0.55 mm [57]) and tented on both sides; the vias inside the exposed pads of the DAC and the charger have no mask on the top side | The vias in the exposed pads of the charger and the DAC lie in or beside the paste; filled and capped, they take no solder from the joint under the pad. Covered vias keep solder paste and flux out of the holes next to fine-pitch pads and give the Altium and KiCad outputs the same mask |
| Bottom side over the cell bay | Nothing below the board over u 7.8…60.8; SW2 is a surface-mount part; vias are tented | The cell top reaches 1.0 mm below the board after cycling [18] [20, §7]; the interface allows no part, lead or label below the board over the cell bay [20, §13]. J3 and the wire pads of RT2 lie outside the bay |
| Power light | The red ring of the Start/Stop button (GPIO17) and the RGB status light show that the device is on; the green side LED D2 shows charging, independent of the 3.3 V rail | D2 runs from VBUS through STAT2 [6, Table 6-2]; the module drives the other two only while it runs |
| Mounting holes | 2.7 mm NPTH. H2, H3, H4 and H5: no copper on any layer, planes included, within Ø8.0 mm of the hole axis. H1: no copper on the outer layers within its Ø7.4 boss area | Plastic housing and brass inserts carry no ground. The screws at H2 to H5 lie in the insulation path from the chestpiece, and the interface requires the Ø8.0 copper-free area on every layer [20, §13]. board_checks.py measures the copper distance to every hole on every layer and fails on copper inside the Ø8.0 area; the pads 14 and 27 of the module U1 lie exactly 4.00 mm from the H4 and H5 axes |
| Assembly marks | Three fiducials; board name and revision; S/N field; function labels at USB-C (top and bottom), BOOT, RESET, the Tag-Connect pads (UART0) and the EN, IO0, TX and RX test points; the display cable's wire pads J4 carry VCC at pin 1 and BL at pin 8 on the silkscreen and all eight names (VCC, GND, DIN, CLK, CS, DC, RST, BL) in the assembly drawing, because the rows of pins 2 to 7 hold the vias of the display lines and of VSYS; pin-1 and polarity marks ("+" drawn beside J3 on the bottom at the height of pin 1, "+" at the anode of SW1's LED, "1" at the Tag-Connect pin 1); designators where they fit | Fiducials let the placement machine align the board; the S/N field takes the serial number because the device label sits on the removable battery cover; the order selects JLCPCB's Remove Mark option, so the board carries no order number. Silkscreen text reads from the bottom or the right edge, the two reading directions of IPC-7351B [37], and stays off pads, vias and part bodies; it is 1.0 mm high with 0.15 mm lines and keeps 0.15 mm from pads, JLCPCB's legend limits [21]; designators that find no free place appear only in the assembly drawings |
| Programming | Tag-Connect TC2030-IDC-NL pads: 1 3V3, 2 EN, 3 GND, 4 IO0, 5 TX, 6 RX | Console and download access with the housing open even when USB is reconfigured by firmware [5] |
| RTC crystal | Epson FC-135 32.768 kHz (Q13FC13500004, LCSC C32346): CL 12.5 pF, ESR ≤ 70 kΩ, ±20 ppm at 25 °C, on XTAL_32K_P/N (GPIO15/16) with 18 pF C0G from each pin to GND; no parallel resistor; no copper between its pads on the top layer. The RTC slow clock runs from it (overlay `&clock`) | A crystal clock keeps the RTC timer, the sleep timing and the timestamps of recordings at the crystal's ±20 ppm [31] while the device is on; the power latch removes 3V3 when it is off, so the time of day still comes from SNTP. Espressif asks for ESR ≤ 70 kΩ, load capacitors per the crystal's specification and, in general, no parallel resistor [3, §"RTC Clock Source"]. The load is CL = C1·C2 / (C1 + C2) + Cs [32, §3.3]: each 18 pF capacitor adds to the 2 pF of its pin [2, Table 5-4], so C1 = C2 = 20 pF, and with an estimated 2.5 pF for the traces inside the module and on the board CL = 10 + 2.5 = 12.5 pF. Epson asks for no circuit pattern between the pads [31]. XTAL_32K_P/N are GPIO15/16 [2, §2.3]; the left wheel's phase B moves to GPIO39 and Start/Stop to GPIO3 |
| Test points | VBUS, VSYS, VBAT, CELL_POSITIVE, 3V3, 3V3_AUDIO, 1V8_MICROPHONE (TP10), 1V8, GND, I2C, both I2S links, MCLK, EN, BOOT, UART, headphone L/R; the power latch (BUCK_ENABLE TP30, POWER_BUTTON_GATE TP31, POWER_HOLD TP32), the charger status (STAT1 TP33, STAT2 TP34) and the trip test of the temperature switch (SETA, TP35); BATTERY_TEMPERATURE TP36, CHARGE_ENABLE TP37, the timer output POWER_KILL TP38, USB_POWER_SENSE TP39, EXPANDER_INTERRUPT TP40, the converter output 3V3_CONVERTER TP41, the Start/Stop switch node TP42, and the microphone's SCK, WS and SD at 1.8 V (TP43, TP44, TP45); USB D+ and D− at the pads of R16 and R15 | 1.0 mm pads on the top side; the bottom side over the cell stays free [20, §7]. The USB lines have no test pads of their own, so the coupled pair carries no stubs |

| Cell temperature sensors | RT2, a leaded NTC taped to the rear face of the cell, soldered by hand to two 1.5 × 3.0 mm wire pads on the bottom side under the housing's NTC wire channel (u 0.8…8.3, v 21.0…26.0 [20, §13]); RT1 on the board over the cell as the alternative; JP4 connects exactly one of them to R40, bridged 1-2 (RT2) as delivered | The cell takes charge only between 0 °C and 45 °C at the cell [18]; a sensor on the board follows the board, the NTC on the cell follows the cell. Both NTCs have R25 = 10 kΩ and B25/50 = 3380 K [39], so R40 and the limits hold for either. RT2 is bought separately; LCSC does not stock it |
| Links | JP1 (cell line), JP2 (converter output), JP3 (converter MODE), JP4 (TS sensor), FB3/FB4 (headphone outputs), R63 (display supply), R64 (backlight), R71 (microphone LR) | A cut jumper or a removed 0 Ω part isolates a block for a current measurement or a fault search without lifting a part; a resistor in place of FB3/FB4 limits the headphone level |
| Cell connector J3 | JST B2B-PH-K-S, through hole, body and plug below the board, pins soldered from the top side | The plug enters from the battery bay below the board [20, §8]; the through-hole joint carries the plug forces into the board [14]. The pins end on the top side, away from the cell |
| Volume encoders | E1 at v 31.43 and E2 at v 4.57, wheel axes at v 33.5 and v 2.5 | The wheel rims reach 1.0 mm further out through the side walls than at v 32.5 and v 3.5 [20] |

### Power states

| State | VBUS | EN driven by | 3.3 V rail | Charging | Leaving the state |
|---|---|---|---|---|---|
| Off | absent | nothing | off | no | Start/Stop pressed: Q1 drives EN; the firmware starts and holds GPIO46 |
| On from the cell | absent | Q1, held by GPIO46 | on | no | Firmware releases GPIO46; EN falls below 1.0 V after 2.2 to 3.0 s |
| On with USB | present | VBUS through D6 and Q1 | on | yes | Firmware releases GPIO46: the device continues as "application off with USB" |
| Application off with USB | present | VBUS through D6 | on; the module sleeps with GPIO46 released | yes | Start/Stop wakes the module; unplugging USB lets EN fall below 1.0 V after 3.1 s |
| Blank board with USB | present | VBUS through D6 | on | yes | Flashing over USB Serial/JTAG; GPIO46 low through R12 at reset |
| Firmware hung, cell | absent | Q1, held by GPIO46 | on | no | Start/Stop held 10 to 15 s: U17 pulls EN to ≤ 0.38 V, the module loses its supply and GPIO46, C8 discharges; on release the device stays off |
| Firmware hung, USB | present | VBUS and Q1 | on | yes | Start/Stop held 10 to 15 s: U17 pulls EN to ≤ 0.84 V and the module resets; on release VBUS enables the converter again and the firmware starts from reset |
| Start/Stop held | either | Q1 while held | on | with USB | The firmware acts on release (2 s and 5 s thresholds); from 10 to 15 s U17 removes the supply until release |

Charging and its temperature protection depend only on VBUS and VSYS, not on the 3.3 V rail, so
the device charges in every state with USB, also while U17 holds the converter off.

## 5. Programming and debug

| Path | Connection | Use |
|---|---|---|
| USB-C J2 | D+ and D− through U2 and the 22 Ω resistors to GPIO20 and GPIO19, the USB Serial/JTAG controller of the ESP32-S3 | Flashing, console and debugging. The controller's CDC-ACM port lets the host reset the chip into download mode, so flashing needs no button; its JTAG adapter connects the host debugger to the CPU [2, §4.2.1.8] [35] [36]. VBUS keeps the 3.3 V rail on through D6 (section 4, power latch) |
| Tag-Connect J4, TC2030-IDC-NL | 1 3V3, 2 EN, 3 GND, 4 GPIO0, 5 TX, 6 RX of UART0 (GPIO43, GPIO44) | UART download and console; the programmer drives EN and GPIO0 [35] |
| TP22, TP23, TP24, TP25 | EN, GPIO0, UART0 TX, UART0 RX | Probing; silkscreen EN, IO0, TX, RX |
| BOOT S3, RESET S4 | GPIO0 to GND, EN to GND | Download mode by hand when the application no longer answers on USB: hold BOOT, press and release RESET, release BOOT. With GPIO0 and GPIO46 low at reset the chip starts in joint download boot on USB Serial/JTAG and UART0 [2, Table 3-3]; R12 holds GPIO46 low |

The board has no connector for an external JTAG adapter: the JTAG pins MTCK, MTDO, MTDI and MTMS are
GPIO39 to GPIO42 [2, Table 2-1], which carry the left wheel's phase B and the DAC's I2S. The
silkscreen marks the connector "USB-C" on the top side and "USB-C: charge, flash, debug" on the
bottom side.

## 6. Layout

| Area (u, v in mm) | Content |
|---|---|
| 0–12, 19–31 | USB-C J2, USBLC6 U2, SMF12A D4, CC resistors and their ESD clamps |
| 13–22, 22–30 | BQ25185 U3 with its capacitors and set resistors |
| 11–13, 16–20 | MAX17048 U4 |
| 24–34, 23–32 | TPS63802 U5, L1, C5 to C7, R8, R9 |
| 22–48, 22–34 | Power latch Q1, Q2, D3, D6, U17, C8 |
| 0–29, 1–14 | Jack J1 (its nose beyond the rear edge) with the tip and ring ESD and the coupling capacitors |
| 45–54, 2–19 | DAC U7 with its decoupling and the 1.8 V LDO U6 |
| 50–58, 6–15 | Temperature switch U14 on the bottom side, in the window of the cell bay, with R41, R42, C35 and TP35 |
| 38–43, 11–18 | Board NTC RT1, R40 and JP4 |
| 35–58, 7–11 | Reversed-cell detector Q7, R73, R74 and D7; R75 at the cell input |
| 3–6, 21–26 (bottom) | Wire pads of the cell NTC RT2 |
| 29–30, 11–24 | Display wire pads J4 |
| 16–29, 14–22 | Slide switch SW2 |
| 61–72, 13–24 | Microphone U10 with U15, U20, R76 and R77 |
| 55–59, 17–21 | Expander U16 |
| 95–120, 9–27 | Module U1 (its antenna beyond the front edge) |
| 58–74, 8–30 | Status LED, microphone over the acoustic hole with its LDO, translator and series links; expander |
| 74–90, 2–34 | Start/Stop switch, both encoders with their RC and ESD |
| 91–120, 0–36 | ESP32-S3 module, its supply and reset parts, the 32.768 kHz crystal beside pins 8 and 9, Tag-Connect pads |

The decoupling capacitors of the fine-pitch parts sit 1.5 to 3 mm from the pins so that the
pins escape between them; the module's 3.3 V capacitors sit at pin 2. The bottom side carries
copper, the body of J3 and the wire pads of RT2. No via lies inside the Ø10 seal land around the acoustic hole on the bottom.

## 7. Footprint checks

| Part | Check | Source |
|---|---|---|
| T5848 | Pads 1, 2, 6, 7 and 8 0.522 × 0.60 mm, 0.82 mm apart, the inner column 1.252 mm from the port; pads 4 and 5 0.30 × 0.30 mm, 0.765 mm beyond the port at ±1.05 mm, all as in the land pattern; numbering from the bottom view seen from above: pin 1 at the lower left, the port to the right; stencil apertures 0.422 × 0.50 mm and 0.27 × 0.27 mm; ring 1.2/1.625 mm (section 4). Origin and orientation are those of the JLCPCB library footprint of C20344623 (port 0.67 mm right of the origin, pin 1 at the lower left), so the placement file needs no correction | [19, Fig. 37, 38, 39] |
| FC-135 | Two pads 1.0 × 1.8 mm, 2.5 mm apart, as in the recommended footprint; no copper between them | [31] |
| LTST-C19HE1WT | Pad 1 red, 2 green, 3 blue, 4 common anode, as in the package drawing | [10] |
| LTST-S270KGKT | Pad 1 cathode, pad 2 anode; lens towards the rear edge | [11] |
| USB4105-GF-A-120 | Signal pads A1–B12, shell tabs and pegs from the LCSC footprint against the GCT drawing; opening towards the rear edge; the 1.20 mm shell stakes take the same holes as the 0.95 mm ones | [9] |
| SJ-3524-SMT | Pads 1 sleeve, 2 tip, 3 ring, 4 tip switch, and both pegs against the recommended layout; nose towards the rear | [8] |
| TL1240RQ | Switch holes Ø1.0 on 4.5 × 6.5, LED holes Ø0.7 at ±2.7; anode marked "+" on the pads-1/2 side | [24] |
| TLV320DAC3100, BQ25185, TPS63802, MAX17048 | Pin 1 and exposed pad from the LCSC footprints against each data sheet's pin table | [26] [6] [15] [12] |
| TCA6416A (RTW) | P00–P07 on pins 1–8, GND 9, P10–P17 on 10–17, ADDR 18, SCL 19, SDA 20, VCCP 21, INT 22, VCCI 23, RESET 24, exposed pad 25; the LCSC footprint and symbol against the data sheet's pin table | [42, Table 5-1] |
| SN74AXC4T774 (RSV) | A1–A4 on pins 1–4, DIR3 5, DIR4 6, OE 7, GND 8, B4–B1 on 9–12, VCCB 13, VCCA 14, DIR1 15, DIR2 16; the LCSC footprint and symbol against the data sheet's pin table | [47] |
| TPS3420D (DRY) | RST 1, GND 2, PB1 3, VCC 4, TS 5, PB2 6; the LCSC footprint and symbol against the data sheet's pin table | [43, §5] |
| TPS7A2018 (DBV) | IN 1, GND 2, EN 3, NC 4, OUT 5, the pinout of the TLV75518, whose SOT-23-5 footprint it shares; the LCSC symbol against the data sheet | [41, Fig. 4-4] [16] |
| JS203011SCQN | Eight pads 1.2 × 2.5 mm at x −4, −2, +2, +4 from the centre in two rows at ±2.75 mm, the maker's land pattern (2 / 4 / 2 mm pitch, rows 3.0 mm apart inside and 8.0 mm outside); terminals 1…4 on one row with terminal 1 at x −4, terminals 5…8 opposite; terminal 1 towards the rear. LCSC has no 3D model; `slide_switch_model.py` builds one from the catalogue dimensions with the actuator in the middle position | [7] |
| EC05E1220401 | The shaft centre lies on the line of the two mounting tabs, 7.6 mm apart; the board places that midpoint on the wheel axis. The LCSC 3D model has its origin 2.07 mm off that line and its shaft bore 0.6 mm from the origin towards the tabs; the footprint carries a 1.47 mm model offset, which puts the bore on the line | [30] |
| B2B-PH-K-S | KiCad library footprint `JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical`: two holes 2.0 mm apart with pin 1 marked; the part sits on the bottom side, so its pins end on the top | [14] |

## 8. JLCPCB assembly

JLCPCB places every top-side part except these:

| Part | Reason | Assembly |
|---|---|---|
| SW1, TL1240RQ | not in the JLCPCB parts library | soldered by hand; leads cut to ≤ 1.5 mm |
| E1, E2, EC05E1220401 | listed by LCSC with no stock | consigned to JLCPCB, which places them from the placement file, or soldered by hand |
| J3, B2B-PH-K-S | through-hole part with its body on the bottom side | soldered by hand from the top side |
| U14, TMP390A2DRLR (LCSC C5219772) | the only SMT part on the bottom side; a bottom-side SMT pass would add a second assembly setup | soldered by hand after assembly; the trip test of the release proves it |
| J4 | wire pads of the display cable | cable soldered by hand |
| JP1, JP2, JP3, JP4 | copper only: bridged solder jumpers | no part |
| RT2, NXFT15XH103FEAB050 | not stocked by LCSC; leaded part | bought separately, leads soldered by hand to its wire pads |

SW2, JS203011SCQN (LCSC C2799350), is an Extended part that JLCPCB places. Every other LCSC number of the BOM is checked against the JLCPCB
parts library for the manufacturer part and the stock of one board (`kicad/generator/jlcpcb_parts.py`,
result in `kicad/jlcpcb-parts.json`); the BOM carries the library type, Basic or Extended.

The placement file gives each part at its footprint origin with the KiCad orientation. All
polarised parts except the microphone use the LCSC footprints, whose origin and zero orientation
are JLCPCB's own, so no rotation offset applies; the microphone footprint follows TDK's land
pattern [19, Fig. 37] with the same origin and orientation as the LCSC footprint of C20344623.
JLCPCB lists nine TPS3420DDRYR (U17) [40]; the order needs their allocation. See [releases/rev-B/README.md](releases/rev-B/README.md).

## 9. Tooling

| Tool | Use | Why this tool |
|---|---|---|
| Python generator (`kicad/generator`, `design.py`) | Parts, nets and placement in one file; scripts write the schematic, the board, the libraries and the Altium exchange file | A design held as text is diffed, reviewed and regenerated like code, and an agent edits it reliably; a GUI edit cannot be repeated or reviewed line by line. One source keeps the schematic, the PCB and the Altium project from drifting apart |
| KiCad 9 Python (`pcbnew`) and `kicad-cli` | Board database, ERC, DRC, Gerber, drill, ODB++, STEP, PDF | Every step runs from a command line with a machine-readable report (DRC and ERC as JSON), so a script reads the result instead of a screenshot; the file formats are open text |
| Freerouting 2.6 | First autorouting pass through the Specctra interface | The only maintained free autorouter with a command-line mode |
| Own grid router (`repair_routes.py`), with numpy and Pillow | Reroutes chosen nets in a box after a rip-up, with planned fan-outs (`repairs/*.json`) | Freerouting leaves connections open around the 0.4 and 0.5 mm pitch parts and cannot be told how to fan them out. A small wavefront router on a 0.05 mm raster, with obstacles inflated by KiCad's own shape functions, makes each repair a reviewable job file; KiCad's DRC checks the result |
| `finish.py`, `silkscreen.py` | Pours, stitching vias, removal of dangling copper, silkscreen layout; each text keeps room for its length in KiCad's and in Altium's stroke font | The rules (delete only what keeps the copper islands of a net; silkscreen 1.0 mm high, 0.15 mm from pads) are written once and apply to every rerun |
| easyeda2kicad | Symbols, footprints and 3D models of the LCSC parts | The footprints are JLCPCB's own, so the placement origin and rotation match its library. Its 3D model offsets need a check of their own: the models of J3 and of the EC05E sat 1.41 mm and 1.47 mm off their pads and carry an offset in the footprint |
| `route_usb_pair.py` | Routes USB D+ and D− as one band on the top layer and offsets it into the two coupled tracks | A coupled pair needs both tracks to follow one centre line at a fixed gap; routing the band as one object keeps the gap constant by construction, which two separately routed nets do not. The tracks of other nets that the band crosses are removed and rerouted with `repair_routes.py` |
| `converter_copper.py` | Lays the TPS63802's input, switch-node and output copper as locked top-layer tracks before the autorouter runs | The power loop needs short, wide copper with a neck at each fine-pitch pad, which an autorouter does not produce; locked tracks stay in place through the later routing steps |
| `replace_parts.py` | Brings the routed board in line with `design.py` when a part changes its footprint or position | The routing stays; only the changed parts are replaced or moved and their connections rerouted, instead of rebuilding and rerouting the whole board |
| `finish.py`, stitching of pour islands | A GND via for every piece of the outer GND pours without one | A pour piece without a via reaches ground only through the pads it touches; the via ties it to the In1 plane |
| build123d (run through `uv`) | 3D model of SW2 (`slide_switch_model.py`), the interface check of the board STEP, and the housing fit check, which splits the board STEP into one body per interface part | Same CAD kernel and scripting style as the housing, so board and housing share one geometry engine; `uv` runs it in a throw-away environment without touching KiCad's Python. One body per part lets the fit check measure each clearance against the part it names instead of against the whole board |
| Altium Designer 26 DelphiScript (`altium/scripts`), started with `X2.EXE -RScriptingSystem:RunScriptFile` | Builds the Altium libraries, schematics and PCB from the exchange file, sets the rules, compiles, writes the netlist and runs the output job | AD26 opens no KiCad project without the separately installed importer; the scripting system runs unattended and builds with Altium's own objects, so Altium compiles and checks the result itself. Short probe scripts find the property names of the AD26 rule interfaces. UI automation was not used, because it depends on screen layout and dialogs. Afterwards `run_altium.py` turns the absolute paths Altium writes into its documents and outputs into paths relative to the repository, so that no file names a local folder |
| JLCPCB parts API (`jlcpcb_parts.py`) | LCSC number, manufacturer part, stock and library type of every BOM line | The same data the JLCPCB order page shows, read for all lines in one run |

## 10. Differences from the electromechanical interface

The board follows the interface; no item differs.

## 11. Rule settings and waivers

| Check | Setting or waiver | Reason |
|---|---|---|
| KiCad DRC, `lib_footprint_mismatch` (150 warnings) | accepted as warnings | `silkscreen.py` moves footprint silkscreen that touches a pad or the board edge to the fabrication layer and places the designators; the library keeps the makers' drawings, so the placed footprints differ from it on purpose |
| Altium, minimum solder-mask sliver | 0.10 mm | JLCPCB's minimum solder-mask bridge for green mask on 1 oz copper [21] |
| Altium, silkscreen to solder mask | 0.15 mm; solder-mask expansion 0 | JLCPCB's pad-to-silkscreen distance with a 1:1 mask opening [21] |
| Altium, silkscreen to silkscreen | 0.10 mm | Text and outlines stay apart at the 0.15 mm legend line width |
| Altium, clearance of keep-out regions (`KeepOutEdges`) | 0 mm | The keep-out regions mark mechanical areas (bosses, seal land); copper may come up to their edge but not into them |
| Altium, clearance inside J2 (`UsbReceptacleLandPattern`) | 0.12 mm | GCT's USB4105 land pattern puts its locating holes 0.14 mm from the shell pads [9] |
| Altium, vias | tented on both sides, set on each via in manual solder-mask mode | As in the KiCad design (section 4); the setting on the via is saved with the PCB document, so the document keeps the covered vias when it is opened again |

## Sources

1. Espressif Systems, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, 2026-03-02. https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf, accessed 2026-12-01.
2. Espressif Systems, *ESP32-S3 Series Datasheet*, v2.2, 2026-03-05. https://www.espressif.com/sites/default/files/documentation/esp32-s3_datasheet_en.pdf, accessed 2026-12-01.
3. Espressif Systems, *ESP32-S3 Hardware Design Guidelines: Schematic Checklist*, latest. https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html, accessed 2026-12-01.
4. Espressif Systems, *ESP32-S3 Hardware Design Guidelines: PCB Layout Design*, latest. https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html, accessed 2026-12-01.
5. Espressif Systems, *ESP-IDF Programming Guide: USB Serial/JTAG Controller Console*, stable. https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/usb-serial-jtag-console.html, accessed 2026-12-01.
6. Texas Instruments, *BQ25185 1-Cell, 1A Standalone Linear Battery Charger With Power Path*, SLUSF65B, rev. August 2026. https://www.ti.com/lit/ds/symlink/bq25185.pdf, accessed 2026-12-01.
7. C&K, *JS Series Sub-Miniature Slide Switches*, catalogue pp. I-49 to I-60, 2019-11-11, p. I-51 (JS203011SCQN: DP3T, terminals 3 and 7 common, land pattern of eight 1.2 × 2.5 mm pads). https://datasheet.lcsc.com/datasheet/pdf/6b3e64be1d585daee883fec39a25dec7.pdf?productCode=C2799350, accessed 2026-12-01.
8. Same Sky, *SJ-352X-SMT Audio Jack*, rev. 1.07, 2025-04-15. https://www.sameskydevices.com/product/resource/sj-352x-smt.pdf, accessed 2026-12-01.
9. Global Connector Technology, *USB4105 USB Type C Receptacle for USB 2.0, SMT Type*, drawing rev. B4, 2023-12-18. https://gct.co/files/drawings/usb4105.pdf, accessed 2026-12-01.
10. Lite-On, *LTST-C19HE1WT*, DS22-2008-0044 rev. C, 2019-05-08 (LCSC copy). https://datasheet.lcsc.com/datasheet/pdf/90ed7984e9524cb6ec545052e2af5714.pdf?productCode=C458749, accessed 2026-12-01.
11. Lite-On, *LTST-S270KGKT* (LCSC copy). https://datasheet.lcsc.com/datasheet/pdf/83ca6330b0504673b014b686b3c6052f.pdf?productCode=C125113, accessed 2026-12-01; ProTek Devices, *SRV05-4* and Texas Instruments, *TPD1E10B06*, SLLSEB1, https://www.ti.com/lit/ds/symlink/tpd1e10b06.pdf, accessed 2026-12-01.
12. Maxim Integrated, *MAX17048/MAX17049 3µA 1-Cell/2-Cell Fuel Gauge with ModelGauge*, 19-6171 Rev 7 (LCSC copy). https://datasheet.lcsc.com/datasheet/pdf/6ea2434b9fcbd476e93afe7bcb1f53c0.pdf?productCode=C2682616, accessed 2026-12-01.
13. STMicroelectronics, *USBLC6-2*, Rev 7, December 2021. https://www.st.com/resource/en/datasheet/usblc6-2.pdf, accessed 2026-12-01.
14. J.S.T. Mfg., *PH connector* catalogue, p. 3 (B2B-PH-SM4-TB) (LCSC copy). https://datasheet.lcsc.com/datasheet/pdf/6c6fce4367275d84ec6a99bf09f1250f.pdf?productCode=C160352, accessed 2026-12-01.
15. Texas Instruments, *TPS63802 2-A, High-Efficient Buck-Boost Converter*, SLVSEU9D, rev. January 2021. https://www.ti.com/lit/ds/symlink/tps63802.pdf, accessed 2026-12-01.
16. Texas Instruments, *TLV755P 500-mA Low-Dropout Regulator*, SBVS320D, rev. September 2024. https://www.ti.com/lit/ds/symlink/tlv755p.pdf, accessed 2026-12-01.
17. Murata, *BLM18PG121SN1D* and *DFE252012F-R47M* product data (LCSC C14709, C703140). https://www.lcsc.com/product-detail/C14709.html, accessed 2026-12-01.
18. Jauch Quartz, *LP103450JH+PCM 2 wires 70 mm*, MATD 246520. https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2026-11-30.
19. TDK InvenSense, *T5848 Bottom Port I²S Digital Output Multi-Mode Microphone*, DS-000479 Rev 1.1, 15 September 2026. https://d17t6iyxenbwp1.cloudfront.net/s3fs-public/2026-10/DS-000479%20T5848%20Datasheet%20v1.1.pdf, accessed 2026-12-03.
20. [Electromechanical interface](../mechanical/electromechanical-interface.md) of this product.
21. JLCPCB, *PCB Capabilities*. https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-01; JLCPCB, *Controlled Impedance PCB Parameters and Stackup* (6-layer 1.6 mm "No requirement" stack-up: 3313 prepreg 0.0994 mm, 0.55 mm cores, 2116 prepreg 0.1164 mm; dielectric constants 4.1 for 3313, 4.16 for 2116 and 4.6 for the core). https://jlcpcb.com/impedance, accessed 2026-12-04; IPC-2141A, *Design Guide for High-Speed Controlled Impedance Circuit Boards*, 2004 (microstrip equations).
22. Alps Alpine, *EC05E1220401* product sheet (LCSC copy). https://datasheet.lcsc.com/datasheet/pdf/407056d724234e6f9f4337d685380e91.pdf?productCode=C116648, accessed 2026-12-01.
23. XKB Connection, *TS-1187A-X-X-X* drawing (LCSC copy). https://datasheet.lcsc.com/datasheet/pdf/56c8799ae5193945a16a1ffbe378246a.pdf?productCode=C318884, accessed 2026-12-01.
24. E-Switch, *Series TL1240 Tact Switches Illuminated*, catalogue p. 42. https://www.e-switch.com/wp-content/uploads/2022/06/TL1240.pdf, accessed 2026-12-01.
25. Tag-Connect, *TC2030-IDC-NL* footprint as in the KiCad 9 library `Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical`.
26. Texas Instruments, *TLV320DAC3100 Low-Power Stereo Audio DAC With Audio Processing and Mono Class-D Speaker Amplifier*, SLAS671C, rev. January 2017. https://www.ti.com/lit/ds/symlink/tlv320dac3100.pdf, accessed 2026-12-01.
27. MDD, *SMF12A* TVS diode (LCSC C123800). https://www.lcsc.com/product-detail/C123800.html, accessed 2026-12-01.
28. Zephyr Project, `dts/bindings/audio/ti,tlv320dac.yaml` and `drivers/audio/tlv320dac310x.c` at revision 357467a011cd2557a1a3f0b4be83d817c4addc9b.
29. USB Implementers Forum, *Universal Serial Bus Specification*, Revision 2.0, 2000-04-27, Table 7-9 (full-speed rise and fall time 4 to 20 ns). https://www.usb.org/document-library/usb-20-specification, accessed 2026-12-01.
30. Alps Alpine, *EC05E1220401* land pattern and outline, LCSC copy of the Alps product page (shaft centre on the line of the two mounting tabs, 7.6 mm apart). https://datasheet.lcsc.com/datasheet/pdf/407056d724234e6f9f4337d685380e91.pdf?productCode=C116648, accessed 2026-12-01.
31. Seiko Epson, *FC-135 32.768 kHz crystal unit, Q13FC13500004* product specification (CL 12.5 pF, R1 ≤ 70 kΩ, ±20 × 10⁻⁶ at 25 °C, recommended footprint), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/d4d1bd2e87b2e72a8e8e7fe7d590f4c0.pdf?productCode=C32346, accessed 2026-12-01.
32. STMicroelectronics, *AN2867 Guidelines for oscillator design on STM8AF/AL/S and STM32 MCUs/MPUs*, Rev 25, October 2026, §3.3 "Load capacitance". https://www.st.com/resource/en/application_note/an2867-guidelines-for-oscillator-design-on-stm8afals-and-stm32-mcusmpus-stmicroelectronics.pdf, accessed 2026-12-01.
33. Alpha and Omega Semiconductor, *AO3401A 30V P-Channel MOSFET*, Rev 3.1, December 2023 (VGS(th) −0.5 / −0.9 / −1.3 V min / typ / max; IDSS −1 µA at 25 °C, −5 µA at TJ = 55 °C), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/fee353dd1e9e0bc90b295f14f381aa4c.pdf?productCode=C15127, accessed 2026-12-01.
34. Nexperia, *BAT54C Schottky barrier diode*, product data sheet, 2022-07-01 (Table 7: VF ≤ 240 mV at IF = 0.1 mA, IR ≤ 2 µA at VR = 25 V and 25 °C; Fig. 2, typical IR at VR = 3.3 V: about 0.35 µA at 25 °C and 25 µA at 85 °C), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/753e903e66757b8dda706efd5e61ce1e.pdf?productCode=C37704, accessed 2026-12-03.
35. Espressif Systems, *esptool documentation (ESP32-S3)*, "Boot Mode Selection". https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html, accessed 2026-12-03.
36. Espressif Systems, *ESP-IDF Programming Guide (ESP32-S3)*, "Configure ESP32-S3 Built-in JTAG Interface", stable. https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/jtag-debugging/configure-builtin-jtag.html, accessed 2026-12-03.
37. IPC, *IPC-7351B Generic Requirements for Surface Mount Design and Land Pattern Standard*, June 2010.
38. Texas Instruments, *TMP390 Ultra-Small, Dual-Channel (Hot and Cold Trip), 0.5-µA, Resistor-Programmable Temperature Switch*, SBOS904A, revised August 2020. https://www.ti.com/lit/ds/symlink/tmp390.pdf, accessed 2026-12-03.
39. Murata Manufacturing, *NTC Thermistors*, Cat. No. R44E-15, resistance-temperature tables of the NCP□□XH103 parts (27.219 kΩ at 0 °C) and of the leaded NXFT15XH103 (27.445 kΩ at 0 °C, 22.165 kΩ at 5 °C), both R25 = 10 kΩ, B25/50 = 3380 K. https://datasheet.octopart.com/NCP15XH103F03RC-Murata-datasheet-20747757.pdf, accessed 2026-12-03.
40. JLCPCB, *SMT parts library* search API (`selectSmtComponentList`), stock of C1848416. https://jlcpcb.com/parts, accessed 2026-12-03.
41. Texas Instruments, *TPS7A20 300mA, Ultra-Low-Noise, Low-IQ, High PSRR LDO*, SBVS338H, revised July 2024. https://www.ti.com/lit/ds/symlink/tps7a20.pdf, accessed 2026-12-03.
42. Texas Instruments, *TCA6416A Low-Voltage 16-Bit I2C and SMBus I/O Expander With Voltage Translation, Interrupt Output, Reset Input, and Configuration Registers*, SCPS194F, revised January 2023. https://www.ti.com/lit/ds/symlink/tca6416a.pdf, accessed 2026-12-03.
43. Texas Instruments, *TPS342x Low-Power, Push-Button Controllers With Configurable Delay*, SBVS211B, revised April 2015. https://www.ti.com/lit/ds/symlink/tps3420.pdf, accessed 2026-12-03.
44. Murata Manufacturing, *GRM31CR60J227ME11#* product data, characteristic data "C-DC bias (Cap Change)" at 25 °C and 0.5 Vrms (SimSurfing). https://www.murata.com/en-global/products/productdetail?partno=GRM31CR60J227ME11%23, accessed 2026-12-03.
45. TDK InvenSense, *ICS-43434 Multi-Mode Microphone with I2S Digital Output*, DS-000069 Rev 1.2. https://cdn-shop.adafruit.com/product-files/6049/6049_DS-000069-ICS-43434-v1.2.pdf, accessed 2026-12-01.
46. TDK InvenSense, *ICS-43434* product page (status EOL) and *T5848* product page (status Production). https://invensense.tdk.com/products/ics-43434/, https://www.invensense.tdk.com/en-us/products/microphone/t5848, accessed 2026-11-30.
47. Texas Instruments, *SN74AXC4T774 4-Bit Dual-Supply Bus Transceiver with Independent Direction Control, Configurable Voltage Translation, and Tri-State Outputs*, SCES898C, revised May 2022. https://www.ti.com/lit/ds/symlink/sn74axc4t774.pdf, accessed 2026-12-03.
48. GalaxyCore, *GC9A01A a-Si TFT LCD Single Chip Driver, 240RGB×240*, rev. 1.0, 2 July 2019. https://files.waveshare.com/upload/5/5e/GC9A01A.pdf, accessed 2026-12-03.
49. IPC, *IPC-2221B Generic Standard on Printed Board Design*, November 2012, §6.2 and Fig. 6-4 (conductor current and temperature rise).
50. Waveshare, *1.28inch LCD Module* schematic (J1 pin 8 VCC, 7 GND, 6 DIN, 5 CLK, 4 CS, 3 DC, 2 RST, 1 BL; TXB0108PWR, RT9193-33, 8050 backlight switch). https://files.waveshare.com/upload/b/b4/1.28inch_LCD_Module_SchDoc.pdf, accessed 2026-12-03.
51. *LH128R-IG01 1.28" round TFT LCD specification* (12-pin FPC: GND, LEDK, LEDA, VDD, GND, GND, D/C, CS, SCL, SDA, RESET, GND; driver GC9A01). https://lcddisplay.co/wp-content/uploads/2023/02/1.28-LCD-spec.pdf, accessed 2026-12-03.
52. Texas Instruments, *TXB0108 8-Bit Bidirectional Voltage-Level Translator with Auto-Direction Sensing and ±15-kV ESD Protection*, SCES643L, revised February 2026, §4 note C. https://www.ti.com/lit/ds/symlink/txb0108.pdf, accessed 2026-12-03.
53. Waveshare, *1.28inch LCD Module 3D Drawing* (0508.stp; module 40.45 × 37.5 × 9.2 mm). https://files.waveshare.com/upload/4/49/1.28inch_LCD_Module_3D_Drawing.zip, accessed 2026-12-03.
54. Samsung Electro-Mechanics, *Component Library*, characteristic data "DC Bias" at 25 °C of CL10A226MQ8NRN (120 Hz, 0.5 Vrms) and CL21A226MAQNNN (120 Hz, 0.5 Vrms). https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL10A226MQ8NRN, accessed 2026-12-06.
55. onsemi, *MMBT3904L, SMMBT3904L General Purpose Transistor NPN Silicon*, MMBT3904LT1/D Rev. 15, September 2026 (VEBO 6.0 V). https://www.onsemi.com/pdf/datasheet/mmbt3904lt1-d.pdf, accessed 2026-12-06.
56. Alpha and Omega Semiconductor, *AO3400A 30V N-Channel MOSFET*, Rev 3.1, July 2023 (VGS(th) 0.65 / 1.05 / 1.45 V min / typ / max). https://www.aosmd.com/res/datasheets/AO3400A.pdf, accessed 2026-12-05.
57. JLCPCB, *PCB Capabilities*, "Via covering": Epoxy Filled & Capped and Copper paste Filled & Capped, the default process for 6-layer and above multilayer boards, via diameters 0.15 to 0.55 mm; "NPTH to Track" 0.2 mm; "Minimum SMD pad" 0.25 mm × 0.25 mm; "SMD pad to pad clearance (different nets)" 0.15 mm. https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-12.
58. Murata Manufacturing, *BLM15AX601SN1# Ferrite Beads/Inductor type filters*, product data (1005 size; impedance 600 Ω ± 25 % at 100 MHz; DC resistance 0.34 Ω max.; rated current 500 mA at 125 °C). https://pim.murata.com/en-us/pim/details/?partNum=BLM15AX601SN1%23, accessed 2026-12-12.
59. STMicroelectronics, *USBLC6-2SC6Y Automotive very low capacitance ESD protection*, Doc ID 023201 Rev 2, September 2012. https://www.st.com/resource/en/datasheet/usblc6-2sc6y.pdf, accessed 2026-12-12.
60. IPC, *IPC-7525B Stencil Design Guidelines*, 2011: area ratio of a stencil aperture above 0.66 for a reliable paste release.
61. STMicroelectronics, *AN5225 Introduction to USB Type-C Power Delivery for STM32 MCUs and MPUs*, application note, default Type-C VBUS range 4.75 to 5.5 V (vSafe5V). https://www.st.com/resource/en/application_note/an5225-introduction-to-usb-typec-power-delivery-for-stm32-mcus-and-mpus-stmicroelectronics.pdf, accessed 2026-12-12.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
