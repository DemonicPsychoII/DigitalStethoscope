# Main board, revision B: design notes

The main board carries the whole electronics of the device on one rigid 4-layer PCB of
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
  ESD1 -->|VBUS through R46 and D6| LATCH
  BB -->|3V3| MCU[ESP32-S3-WROOM-1<br/>N16R8]
  BB --> LDO[TLV75518 1.8 V]
  BB -->|ferrite| DAC[TLV320DAC3100]
  LDO -->|DVDD| DAC
  BB -->|ferrite| MIC[ICS-43434]
  MIC -->|I2S0| MCU
  MCU -->|I2S1 + MCLK| DAC
  MCU <-->|I2C| DAC
  MCU <-->|I2C| FG
  DAC -->|220 µF ×2 per channel| JACK[3.5 mm jack J1]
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
| 3V3_MICROPHONE | 3V3 through FB2 | ICS-43434 | 0.55 mA | [19, Table 1] |
| 1V8 | TLV75518 from 3V3 | DAC3100 DVDD | ≤ 5 mA | DVDD supply current [26, §4.5] |

VOUT = 0.5 V × (1 + 511 kΩ / 91 kΩ) = 3.31 V [15, §10.2.2.5]. Off-state drain from the cell:
BQ25185 battery-only quiescent current 4 µA [6], MAX17048 in sleep with SDA and SCL low 0.5 µA
[12], TPS63802 shutdown 0.045 µA typical [15, §8.5]; the latch resistors carry no current while
the button is released, apart from the reverse current of D3 through R10, and D6 sees no reverse
voltage while EN and VBUS are both at 0 V.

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
| 4 | 4 | MICROPHONE_CLOCK | I2S0 bit clock | | same |
| 5 | 5 | MICROPHONE_WORD_SELECT | I2S0 word select | | same |
| 6 | 6 | MICROPHONE_DATA | I2S0 data in, 100 kΩ pull-down | | same |
| 7 | 7 | VOLUME_LEFT_A | left wheel E1, phase A, PCNT unit 0 signal | 10 kΩ pull-up | — |
| 8 | 12 | DAC_MASTER_CLOCK | I2S1 master clock for the DAC | | — |
| 9 | 17 | I2C_DATA | I2C data: DAC 0x18, fuel gauge 0x36; 4.7 kΩ | | — |
| 10 | 18 | I2C_CLOCK | I2C clock; 4.7 kΩ | | — |
| 11 | 19 | HEADPHONE_DETECT | jack tip switch through 15 kΩ, clamped by D5 | high = plug in | — |
| 12 | 20 | FUEL_GAUGE_ALERT | MAX17048 ALRT, 10 kΩ pull-up | low = alert | — |
| 13 | 21 | CHARGER_FAULT | BQ25185 STAT1, 10 kΩ pull-up | low = fault | — |
| 14 | 22 | STATUS_BLUE | status LED blue cathode, 100 Ω, LEDC channel 2 | low = on | — |
| 15 | 8 | XTAL_32K_P | 32.768 kHz crystal Y1 | | — |
| 16 | 9 | XTAL_32K_N | 32.768 kHz crystal Y1 | | — |
| 17 | 10 | START_STOP_LIGHT | red LED of the Start/Stop button, 330 Ω | high = on | same |
| 18 | 11 | FILTER_RAW | slide switch, rear position | low = selected | same |
| 19 | 13 | USB_DATA_MINUS_MODULE | USB Serial/JTAG D−, 22 Ω | | USB on the DevKitC |
| 20 | 14 | USB_DATA_PLUS_MODULE | USB Serial/JTAG D+, 22 Ω | | USB on the DevKitC |
| 21 | 23 | FILTER_MURMUR | slide switch, middle position | low = selected | same |
| 38 | 31 | FILTER_BPM | slide switch, front position | low = selected | same |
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

**Filter slide SW2.** The C&K JS203011SCQN is a double-pole three-position switch; its commons,
terminals 3 and 7, are on GND and its two poles work in parallel, so each position closes two
contacts to the same line. Terminal 1 faces the rear. The actuator positions at x 50, 52 and 54
connect terminals 3–1 and 7–5, 3–2 and 7–6, 3–4 and 7–8 [7]:

| Position (rear to front) | x | Contacts | GPIO18 FILTER_RAW | GPIO21 FILTER_MURMUR | GPIO38 FILTER_BPM |
|---|---|---|---|---|---|
| Raw | 50 | 3–1, 7–5 | low | high | high |
| Murmur | 52 | 3–2, 7–6 | high | low | high |
| BPM | 54 | 3–4, 7–8 | high | high | low |

All three lines read high while the actuator moves between two positions.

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
| USB | Native USB Serial/JTAG on GPIO19/20, 22 Ω series, USBLC6-2SC6, 5.1 kΩ Rd on each CC pin | Series resistors and the 90 Ω pair from [3, §"USB"]; ESD rating of the USBLC6 [10]; the Rd pull-downs mark the board as a USB-C sink |
| USB lines | D+ and D− run as an edge-coupled pair on the top layer over the unbroken In1 GND plane: 0.26 mm tracks with a 0.15 mm gap, 82.5 mm from the USBLC6 U2 to the 22 Ω resistors R16 and R15 at the module, without vias. U2 sits 5.3 mm behind the J2 origin; the lines pass under it from pin 1 to pin 6 and from pin 3 to pin 4, so the protection adds no stub. Between J2 and U2, 0.2 mm tracks join the A and B contacts of the receptacle on the top layer. From the J2 pads to the resistors, D+ is 89.4 mm and D− 88.5 mm long | The edge-coupled microstrip equations of IPC-2141 [21], Z0 = 87 / √(εr + 1.41) × ln(5.98 h / (0.8 w + t)) and Zdiff = 2 Z0 (1 − 0.48 e^(−0.96 s / h)), give Z0 = 59.4 Ω and Zdiff = 90.0 Ω for w 0.26, s 0.15, t 0.035 and the 0.2104 mm 7628 prepreg (εr 4.4) between the top layer and In1 of JLC04161H-7628 [21]; 90 Ω is the pair impedance of [3, §"USB"]. The bottom layer faces In2, which carries signals and the 3V3 pour, so only the top layer has a continuous ground reference. The 0.9 mm length difference lies in the connector junction and amounts to less than 10 ps, against full-speed edges of 4 to 20 ns [29, Table 7-9] |
| VBUS surge | SMF12A TVS | 12 V stand-off keeps 5 V and 9 V-capable chargers out of conduction; 19.9 V clamp stays under the 25 V tolerance of the BQ25185 input [6, §1] [27] |
| Charger | BQ25185, ILIM 500 mA, VBATREG 4.2 V, ICHG 441 mA (R4 = 680 Ω), CE from the temperature switch | 500 mA fits a plain USB 2.0 port; 4.2 V is the charge voltage of the Jauch cell [18]. The charger stops with a latched fault when a charge does not terminate within its fixed 360 min safety timer [6, §5.5 tMAXCHG, §6.3.7.7]. At the lower accuracy limit of −10 % [6, §5.5 ICHG_ACC], 441 mA becomes 397 mA, which delivers the 1920 mAh typical capacity of the cell [18] in 1920 mAh / 397 mA = 4.8 h of constant current and leaves 1.2 h of the timer for the constant-voltage taper to the 10 % termination current [6, §5.5]. 441 mA is 0.23 C, inside the cell's maximum charge current of 1.0 C [18], and below the 450 mA minimum of the 500 mA input limit [6, §5.5 ILIM], which the system load shares while USB keeps the 3.3 V rail on. The linear charger dissipates (5 V − 3.7 V) × 0.441 A = 0.57 W at the nominal cell voltage and up to (5 V − 3.0 V) × 0.441 A = 0.88 W from an empty cell, where its thermal regulation reduces the current [6, §1] |
| Charge temperature window | Cold limit on the charger's TS input: NTC RT1 (NCP15XH103F03RC, 10 kΩ, B25/50 3380 K, R25 and B ±1 %) in series with R40 = 2.4 kΩ. Hot limit by a TMP390A2 temperature switch U14 (trip 38 °C with R41 = 1.87 kΩ, hysteresis 5 °C with R42 = 90.9 kΩ), whose OUTA drives CE through Q4: R43 10 kΩ from 3V3 and R44 100 kΩ to GND on the gate, R45 100 kΩ from CE to VSYS. U14 and RT1 sit on the top side over the cell bay | The cell takes charge only between 0 °C and 45 °C [18]. TS sources 38 µA (36.5 to 39.5 µA) and stops charging below 0.115 V (0.105 to 0.125 V) and above 1.0075 V (0.9575 to 1.0575 V) [6, §5.5]: below 3.03 kΩ (2.66 to 3.42 kΩ) and above 26.5 kΩ (24.2 to 29.0 kΩ). With Murata's resistance table for the XH material (27.219 kΩ at 0 °C, 4.917 kΩ at 45 °C, 3.014 kΩ at 60 °C) [39], interpolated logarithmically and with R25 and B ±1 %, the NTC alone reaches these at 59.9 °C and 0.6 °C. Holding both limits inside 0 to 45 °C over these tolerances needs R(0 °C) / R(45 °C) ≥ 29.0 / 2.66 = 10.9, while the table gives 27.219 / 4.917 = 5.5; a series or parallel resistor only lowers that ratio, so TS keeps the cold limit only. At 0 °C the NTC is at least 27.219 kΩ × 0.98 = 26.68 kΩ, so R40 must be at least (28.97 kΩ − 26.68 kΩ) / 0.99 = 2.32 kΩ; with R40 = 2.4 kΩ the network R40 + R(T) reaches 26.5 kΩ at 2.9 °C, and the cold limit lies between 0.07 °C and 5.7 °C over the tolerances of the charger, the NTC and R40. The TS hot limit lies at 95.9 °C or above, beyond the switch. U14 pulls OUTA low above 38 °C ± 1.5 °C (0 to 70 °C) [38, §1, Table 7-1], at the latest at a board temperature of 39.5 °C, and releases it 5 °C lower. OUTA low turns Q4 off, R45 pulls CE above its 1.3 V input-high level, and charging stops; CE low enables charging [6, §4, §5.5]. 45 °C − 39.5 °C leaves 5.5 °C for the board over the cell bay leading the cell. U14 and R43 run from 3V3, which D6 holds on whenever USB is present; without 3V3, R44 keeps Q4 off and charging off. An open or grounded R41 holds OUTA low [38, §7.3.1]; an open R43 leaves Q4 off through R44. A missing U14, a shorted Q4 or an open R45 shows in the trip test: 3.3 V on TP35 (SETA) pulls OUTA low [38, §7.3.2], which stops charging, so STAT2 (TP34) goes high and the charge light goes off. The switch draws nothing while the device is off and USB is absent, because 3V3 is off |
| Charge light | Green side LED from VBUS through 1 kΩ to STAT2 | STAT2 is low while charging [6, Table 6-2]; the LED runs from VBUS, so it never draws from the cell |
| Cell protection | AO3401A in the cell line, gate to GND | The pack carries its own protection circuit and PTC against over-current and short circuit [18]; the P-MOSFET blocks a reversed hand-crimped plug and conducts in both directions for charge and discharge |
| Fuel gauge | MAX17048 on VBAT, QSTRT and CTG to GND | Pin use from [12, Pin Description]; the gauge sleeps when the I2C lines fall low with the 3.3 V rail off |
| 3.3 V rail | TPS63802 buck-boost, MODE tied to VSYS (forced PWM), 0.47 µH DFE252012F, 2 × 22 µF | Buck-boost keeps 3.3 V down to the 3.0 V cut-off of the cell; forced PWM keeps the switching frequency fixed and out of the audio band [15, §8.4]; inductor and output capacitance from [15, Table 10-1] |
| Power latch | Start/Stop pulls the gate of Q1 low through D3, and Q1 drives EN from VSYS through diode 2 of D6; firmware holds Q2 on through GPIO46; 10 kΩ (R10) from the gate of Q1 to VSYS; 100 kΩ (R11) on EN; 22 µF (25 V, 0805, C8) on EN through 100 Ω (R39); VBUS drives EN through 10 kΩ (R46) and diode 1 of D6. D6, a common-cathode BAT54C, OR-s the two sources onto EN | EN thresholds 1.1 V rising, 1.0 V falling [15, §8.5]. While the device is off, the diode of D3 towards the de-energised 3.3 V GPIO is reverse biased and its reverse current flows through R10: typically 0.35 µA at 25 °C and 25 µA at 85 °C at 3.3 V [34, Fig. 2]. Through 10 kΩ that pulls the gate of Q1 at most 0.25 V below VSYS, inside the AO3401A's minimum gate threshold of 0.5 V [33], so the device does not switch itself on when hot; while the firmware holds the device on, R10 draws VSYS / 10 kΩ = 0.42 mA. D6 separates the two sources: VBUS reaches neither Q1 nor its body diode, so no current flows from VBUS into VSYS past the charger's input limit, and diode 1 blocks EN from VBUS on the cell. The diode drops at most 0.24 V at the 0.1 mA that R11 draws [34, Table 7], so EN sits at VSYS − 0.24 V ≥ 3.0 V − 0.24 V = 2.76 V while Q1 conducts, above the 1.13 V maximum rising threshold [15, §8.5]. With USB connected, R46 and R11 divide VBUS: EN = (VBUS − 0.24 V) × 100 kΩ / 110 kΩ = 4.1 V at VBUS = 4.75 V and at most 5.5 V × 100 kΩ / 110 kΩ = 5.0 V, below the 6 V absolute maximum of EN [15, §8.1]. EN passes 1.1 V within (R46 ∥ R11) × C8 × ln(4.1 / (4.1 − 1.13)) = 9.1 kΩ × 22 µF × 0.32 = 65 ms of plugging in, and R46 limits the charging current of C8 from VBUS to 0.5 mA. The 3.3 V rail then stays on for flashing and debugging, also of a blank board, without the button and through every reset; a switch-off by the firmware takes effect (R11 + R39) × C8 × ln(4.1 V / 1.0 V) = 3.1 s after USB is unplugged. Q1 leaks up to 5 µA at a junction temperature of 55 °C [33]; through 100 kΩ that is 0.5 V, below the 1.0 V threshold, so the leakage cannot switch the converter on. When Q1 switches on, the empty C8 takes its charge from the VSYS capacitors and, through the charger's battery FET, from the cell; R39 limits that current to 4.2 V / 100 Ω = 42 mA, far below the battery over-current threshold of 3.13 A ± 18 % at which the BQ25185 turns its battery FET off [6, §5.5, §6.3.7.3]. EN follows VSYS through Q1 and D6, and C8 reaches 99 % of its final voltage within 5 × 100 Ω × 22 µF = 11 ms; at the 42 mA peak D6 drops at most 0.5 V [34, Table 7], inside its 200 mA rating [34, Table 5]. After a reset or a release, D6 keeps C8 from discharging into Q1, and the RC holds EN above 1.0 V for (100 kΩ + 100 Ω) × 22 µF × ln((VSYS − 0.24 V) / 1.0 V): 2.2 s at a cell voltage of 3.0 V, 2.7 s at 3.7 V and 3.0 s at 4.2 V, longer than the firmware needs to re-assert GPIO46; a 25 V capacitor keeps most of its capacitance at the 3.7 to 4.5 V on EN. BAT54C keeps VSYS off the 3.3 V GPIO |
| DAC | TLV320DAC3100 with MCLK from GPIO8, reset on GPIO45 | The Zephyr `ti,tlv320dac` driver derives its clock dividers from MCLK and needs `reset-gpios` [28]; RESET held low until the rails are up gives a pop-free start, because the headphone drivers stay off after reset and power up with soft stepping [26, §6.3.10.12] |
| DAC supplies | AVDD, HPVDD, SPKVDD on 3V3_AUDIO behind a 120 Ω ferrite; IOVDD 3V3; DVDD 1.8 V LDO; 100 nF + 10 µF per supply | Supply ranges and the decoupling of [26, §4.3, Figure 7-1]; SPKVDD ≥ AVDD avoids leakage [26, §4.3 note 1]; the ferrite keeps converter ripple out of the analogue supply |
| Headphone coupling | 2 × 220 µF X5R per channel; bleed to GND 1 kΩ on the tip (left), 10 kΩ on the ring (right) | AC-coupled outputs [26, §6.3.10.12.1]; with 50 % DC-bias derating the 220 µF per channel give fc = 1 / (2π × 32 Ω × 220 µF) = 23 Hz into 32 Ω, below the 20–200 Hz of heart sounds |
| Jack detect | Tip switch pin 4 with 10 kΩ (R22) to 3V3, then 15 kΩ (R38) in series to GPIO11; one diode of a BAT54C (D5, pin 1) from GND to GPIO11, the anode of the second diode (pin 2) open; the 1 kΩ tip bleed (R20) | With no plug the switch touches the tip, and R20 pulls the switch node to 3.3 V × 1 / 11 = 0.30 V, below the 0.825 V input-low limit [2, Table 5-4]; a plug opens it [8, schematic SJ-3524]. With a plug in, the reverse current of the diode at 3.3 V flows through R22 and R38: typically 0.35 µA at 25 °C and 25 µA at 85 °C [34, Fig. 2], so the high level drops by 9 mV at 25 °C and by 25 µA × 25 kΩ = 0.63 V to 2.67 V at 85 °C, still above the 2.475 V input-high limit [2, Table 5-4]; the data sheet's maximum of 2 µA applies at 25 V and 25 °C only [34, Table 7]. One diode instead of two halves this current. With no plug the tip also carries the headphone signal around its 0.30 V bias. The driver output stays between 0 V and HPVDD = 3.3 V around a common mode of at most AVDD / 2 = 1.65 V [26, §6.3.10.12.1], so the coupling capacitors hold at most 1.65 V − 0.30 V = 1.35 V and the tip falls at most 1.35 V below ground. Through R38 that drives at most 1.35 V / 15 kΩ = 90 µA into the diode, and at 0.1 mA the BAT54C clamps GPIO11 at most 0.24 V below ground [34, Table 7], inside the −0.3 V input minimum [2, Table 5-4] |
| Microphone | ICS-43434, LR to GND (left slot), 100 nF + 1 µF behind FB2, 100 kΩ SD pull-down, 0.8 mm NPTH sound hole, ring land 1.2/1.625 mm with four paste segments | Pin use, decoupling and the 100 kΩ pull-down [19, Table 8, §"Power Supply Decoupling"]; land and stencil pattern [19, Fig. 13 and 14]; the hole is larger than the 0.375 mm port and ≥ 0.5 mm [19, §"PCB Design"]. The package ring is 1.025/1.625 mm and TDK draws the land 1:1 [19, Fig. 13]; the board ring starts at 1.2 mm, so that its copper stays 0.2 mm from the 0.8 mm hole of the interface [20, §3], and still overlaps the package ring by 0.21 mm all round for the acoustic seal |
| Status light | LTST-C19HE1WT common anode on 3V3, cathodes on LEDC PWM through 330 Ω (red) and 100 Ω (green, blue) | Pin assignment R 1, G 2, B 3, anode 4 [10]; ≈ 4 mA red, ≤ 6 mA green and blue at a light-pipe distance of 0.72 mm |
| Controls | Slide switch common on GND with 10 kΩ pull-ups; encoders with 10 kΩ / 10 nF | The MVP decoder reads the same three active-low lines; RC of 0.1 ms debounces the contacts before the PCNT glitch filter |
| ESD | SRV05-4 on the encoder lines and on the filter and Start/Stop GPIOs, TPD1E10B06 on tip, ring and the Start/Stop contact, USBLC6 on USB | Every line a user touches through the housing; the Start/Stop contact also connects to VSYS through the latch, so it gets a rail-free bidirectional TVS instead of the SRV05-4, whose steering diodes would switch the device on through the 3V3 rail while it is off [11] |
| Ground | Solid GND plane on In1; GND pour on top and bottom; ground vias along the edge | A continuous reference plane under every signal; the audio parts sit together at the rear next to the jack, so digital return currents do not cross them, instead of splitting the plane as [26, §9.1] suggests |
| Stack-up | JLC04161H-7628: 35 µm top copper, 0.2104 mm 7628 prepreg (εr 4.4), 15.2 µm In1, 1.065 mm core (εr 4.6), 15.2 µm In2, 0.2104 mm 7628 prepreg (εr 4.4), 35 µm bottom copper; solder mask 15.2 µm over the tracks (εr 3.8). Top signal + GND, In1 GND, In2 signals + 3V3 pour, bottom signals + GND. The KiCad and Altium layer stacks carry these values | JLCPCB standard 4-layer 1.6 mm stack and its published thicknesses and dielectric constants [21]; In2 sits next to the In1 plane |
| Rules | 0.15 mm track and space, 0.3/0.6 mm vias, 0.3 mm copper to edge | Inside JLCPCB's 4-layer limits of 0.09 mm track and space and 0.15 mm vias [21] with margin |
| DAC exposed pad | Five 0.3 mm vias from the exposed pad to the In1 GND plane, at the centre and 1.475 mm from it on both axes; paste as four 1.4 mm squares, 64 % of the pad, around a 0.6 mm cross-shaped gap that holds the vias; the GND pins 1, 11, 16, 18, 20, 25 and 29 tie into the pad on the top layer | The exposed pad is the analogue and digital ground of the DAC3100 [26, Pin Functions]; short ties keep the ground return of the headphone drivers inside the pad. The via positions are those of TI's RHB0032E land pattern, whose stencil example prints 75 % of the pad [26]; the apertures keep paste off the via holes, and TI asks for vias under paste to be filled, plugged or tented [26], here tented on the bottom side |
| Thermal vias | BQ25185: two 0.3 mm vias in the exposed pad, 0.5 mm either side of its centre along its length. Module: four 0.3 mm vias where the gaps between the nine 0.9 mm EPAD segments cross. All tented on the bottom side | Both carry heat into the In1 GND plane: the charger dissipates (5 V − 3.7 V) × 0.441 A = 0.57 W at the nominal cell voltage and up to (5 V − 3.0 V) × 0.441 A = 0.88 W from an empty cell, and soldering the module's EPAD to ground improves its thermal performance [1, §9]. The charger vias sit where TI's DLH0010A land pattern places them [6]; Espressif places the module's thermal vias in the gaps between the EPAD segments [1, Fig. 11-1], and at the crossings the 0.6 mm via pads stay clear of the segments |
| Vias | 0.3 mm drill, 0.6 mm pad, tented on both sides; the vias inside the exposed pads of the DAC and the charger are tented on the bottom side | Covered vias keep solder paste and flux out of the holes next to fine-pitch pads and give the Altium and KiCad outputs the same mask |
| Bottom side over the cell bay | Nothing below the board over u 7.8…60.8 except the two SMT contact tails of J3 over u 7.8…8.13, which reach 0.55 mm below the board with their solder; SW2 is a surface-mount part; vias are tented | The cell top reaches 1.0 mm below the board after cycling [18] [20, §7]; the interface allows the J3 tails over u 7.8…9.0 at most 0.6 mm below the board and nothing else [20, §13] |
| Power light | The red ring of the Start/Stop button (GPIO17) and the RGB status light show that the device is on; the green side LED D2 shows charging, independent of the 3.3 V rail | D2 runs from VBUS through STAT2 [6, Table 6-2]; the module drives the other two only while it runs |
| Mounting holes | 2.7 mm NPTH, no copper in the Ø7.4 boss area on the outer layers | Plastic housing and brass inserts carry no ground; the boss presses only on the outer surfaces, so inner layers route through the area |
| Assembly marks | Three fiducials; board name and revision; S/N field; function labels at USB-C, BOOT, RESET, the Tag-Connect pads (UART0) and the EN, IO0, TX and RX test points; pin-1 and polarity marks ("+" at J3 pin 1 on the bottom, "+" at the anode of SW1's LED, "1" at the Tag-Connect pin 1); designators where they fit | Fiducials let the placement machine align the board; the S/N field takes the serial number because the device label sits on the removable battery cover; the order selects JLCPCB's Remove Mark option, so the board carries no order number. Silkscreen text reads from the bottom or the right edge, the two reading directions of IPC-7351B [37], and stays off pads, vias and part bodies; it is 1.0 mm high with 0.15 mm lines and keeps 0.15 mm from pads, JLCPCB's legend limits [21]; designators that find no free place appear only in the assembly drawings |
| Programming | Tag-Connect TC2030-IDC-NL pads: 1 3V3, 2 EN, 3 GND, 4 IO0, 5 TX, 6 RX | Console and download access with the housing open even when USB is reconfigured by firmware [5] |
| RTC crystal | Epson FC-135 32.768 kHz (Q13FC13500004, LCSC C32346): CL 12.5 pF, ESR ≤ 70 kΩ, ±20 ppm at 25 °C, on XTAL_32K_P/N (GPIO15/16) with 18 pF C0G from each pin to GND; no parallel resistor; no copper between its pads on the top layer. The RTC slow clock runs from it (overlay `&clock`) | A crystal clock keeps the RTC timer, the sleep timing and the timestamps of recordings at the crystal's ±20 ppm [31] while the device is on; the power latch removes 3V3 when it is off, so the time of day still comes from SNTP. Espressif asks for ESR ≤ 70 kΩ, load capacitors per the crystal's specification and, in general, no parallel resistor [3, §"RTC Clock Source"]. The load is CL = C1·C2 / (C1 + C2) + Cs [32, §3.3]: each 18 pF capacitor adds to the 2 pF of its pin [2, Table 5-4], so C1 = C2 = 20 pF, and with an estimated 2.5 pF for the traces inside the module and on the board CL = 10 + 2.5 = 12.5 pF. Epson asks for no circuit pattern between the pads [31]. XTAL_32K_P/N are GPIO15/16 [2, §2.3]; the left wheel's phase B moves to GPIO39 and Start/Stop to GPIO3 |
| Test points | VBUS, VSYS, VBAT, CELL_POSITIVE, 3V3, 3V3_AUDIO, 3V3_MICROPHONE, 1V8, GND, I2C, both I2S links, MCLK, EN, BOOT, UART, headphone L/R; the power latch (BUCK_ENABLE TP30, POWER_BUTTON_GATE TP31, POWER_HOLD TP32) the charger status (STAT1 TP33, STAT2 TP34) and the trip test of the temperature switch (SETA, TP35); USB D+ and D− at the pads of R16 and R15 | 1.0 mm pads on the top side; the bottom side over the cell stays free [20, §7]. The USB lines have no test pads of their own, so the coupled pair carries no stubs |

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
| 0–12, 18–30 | USB-C J2, USBLC6, SMF12A, CC resistors |
| 12–22, 22–34 | BQ25185 with its capacitors and set resistors; MAX17048 below it |
| 26–36, 24–34 | TPS63802, inductor, output capacitors |
| 34–46, 20–30 | Power latch Q1, Q2, D3 and the EN RC |
| 1–16, 2–12 | Jack J1; tip and ring ESD and coupling capacitors next to it |
| 20–40, 8–20 | DAC3100 with its decoupling, 1.8 V LDO, ferrite, I2C pull-ups |
| 44–58, 15–26 | Slide switch with pull-ups and ESD |
| 58–70, 10–24 | Status LED, microphone over the acoustic hole |
| 74–90, 2–34 | Start/Stop switch, both encoders with their RC and ESD |
| 91–120, 0–36 | ESP32-S3 module, its supply and reset parts, the 32.768 kHz crystal beside pins 8 and 9, Tag-Connect pads |

The decoupling capacitors of the fine-pitch parts sit 1.5 to 3 mm from the pins so that the
pins escape between them; the module's 3.3 V capacitors sit at pin 2. The bottom side carries
only J3 and copper. No via lies inside the Ø10 seal land around the acoustic hole on the bottom.

## 7. Footprint checks

| Part | Check | Source |
|---|---|---|
| ICS-43434 | Pads 1–6 match Fig. 3 (top view) and the land pattern; the ring keeps the package's 1.625 mm outer diameter with a 1.2 mm inner diameter (section 4); pin 1 (WS) at the corner opposite the ring | [19] |
| FC-135 | Two pads 1.0 × 1.8 mm, 2.5 mm apart, as in the recommended footprint; no copper between them | [31] |
| LTST-C19HE1WT | Pad 1 red, 2 green, 3 blue, 4 common anode, as in the package drawing | [10] |
| LTST-S270KGKT | Pad 1 cathode, pad 2 anode; lens towards the rear edge | [11] |
| USB4105-GF-A | Signal pads A1–B12, shell tabs and pegs from the LCSC footprint against the GCT drawing; opening towards the rear edge | [9] |
| SJ-3524-SMT | Pads 1 sleeve, 2 tip, 3 ring, 4 tip switch, and both pegs against the recommended layout; nose towards the rear | [8] |
| TL1240RQ | Switch holes Ø1.0 on 4.5 × 6.5, LED holes Ø0.7 at ±2.7; anode marked "+" on the pads-1/2 side | [24] |
| TLV320DAC3100, BQ25185, TPS63802, MAX17048 | Pin 1 and exposed pad from the LCSC footprints against each data sheet's pin table | [26] [6] [15] [12] |
| JS203011SCQN | Eight pads 1.2 × 2.5 mm at x −4, −2, +2, +4 from the centre in two rows at ±2.75 mm, the maker's land pattern (2 / 4 / 2 mm pitch, rows 3.0 mm apart inside and 8.0 mm outside); terminals 1…4 on one row with terminal 1 at x −4, terminals 5…8 opposite; terminal 1 towards the rear. LCSC has no 3D model; `slide_switch_model.py` builds one from the catalogue dimensions with the actuator in the middle position | [7] |
| EC05E1220401 | The shaft centre lies on the line of the two mounting tabs, 7.6 mm apart; the board places that midpoint on the wheel axis. The LCSC 3D model has its origin 2.07 mm off that line and its shaft bore 0.6 mm from the origin towards the tabs; the footprint carries a 1.47 mm model offset, which puts the bore on the line | [30] |
| B2B-PH-SM4-TB | Mounting tabs and contact-tail pads from the LCSC footprint; the LCSC 3D model sits 1.41 mm off its tab pads and carries a −1.41 mm offset in the footprint, which puts the 5.0 mm wafer where the JST drawing has it | [14] |

## 8. JLCPCB assembly

JLCPCB places every part except three:

| Part | Reason | Assembly |
|---|---|---|
| SW1, TL1240RQ | not in the JLCPCB parts library | soldered by hand; leads cut to ≤ 1.5 mm |
| E1, E2, EC05E1220401 | listed by LCSC with no stock | consigned to JLCPCB or soldered by hand |

SW2, JS203011SCQN (LCSC C2799350), is an Extended part that JLCPCB places. Every other LCSC number of the BOM is checked against the JLCPCB
parts library for the manufacturer part and the stock of one board (`kicad/generator/jlcpcb_parts.py`,
result in `kicad/jlcpcb-parts.json`); the BOM carries the library type, Basic or Extended.

The placement file gives each part at its footprint origin with the KiCad orientation. All
polarised parts except the microphone use the LCSC footprints, whose origin and zero orientation
are JLCPCB's own, so no rotation offset applies; the microphone footprint follows TDK's land
pattern [19, Fig. 13] with the same origin and orientation as the LCSC footprint. J3 on the bottom
side gives JLCPCB the mirrored angle 180° − θ. See [releases/rev-B/README.md](releases/rev-B/README.md).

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
| `replace_parts.py` | Brings the routed board in line with `design.py` when a part changes its footprint or position | The routing stays; only the changed parts are replaced or moved and their connections rerouted, instead of rebuilding and rerouting the whole board |
| `finish.py`, stitching of pour islands | A GND via for every piece of the outer GND pours without one | A pour piece without a via reaches ground only through the pads it touches; the via ties it to the In1 plane |
| build123d (run through `uv`) | 3D model of SW2 (`slide_switch_model.py`), the interface check of the board STEP, and the housing fit check, which splits the board STEP into one body per interface part | Same CAD kernel and scripting style as the housing, so board and housing share one geometry engine; `uv` runs it in a throw-away environment without touching KiCad's Python. One body per part lets the fit check measure each clearance against the part it names instead of against the whole board |
| Altium Designer 26 DelphiScript (`altium/scripts`), started with `X2.EXE -RScriptingSystem:RunScriptFile` | Builds the Altium libraries, schematics and PCB from the exchange file, sets the rules, compiles, writes the netlist and runs the output job | AD26 opens no KiCad project without the separately installed importer; the scripting system runs unattended and builds with Altium's own objects, so Altium compiles and checks the result itself. Short probe scripts find the property names of the AD26 rule interfaces. UI automation was not used, because it depends on screen layout and dialogs. Afterwards `run_altium.py` turns the absolute paths Altium writes into its documents and outputs into paths relative to the repository, so that no file names a local folder |
| JLCPCB parts API (`jlcpcb_parts.py`) | LCSC number, manufacturer part, stock and library type of every BOM line | The same data the JLCPCB order page shows, read for all lines in one run |

## 10. Differences from the electromechanical interface

| Item | Interface | Board | Reason |
|---|---|---|---|
| Boss keep-outs on inner layers | both sides | inner layers route through the Ø7.4 areas | The bosses press only on the outer surfaces |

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
19. TDK InvenSense, *ICS-43434 Multi-Mode Microphone with I2S Digital Output*, DS-000069 Rev 1.2. https://cdn-shop.adafruit.com/product-files/6049/6049_DS-000069-ICS-43434-v1.2.pdf, accessed 2026-12-01.
20. [Electromechanical interface](../mechanical/electromechanical-interface.md) of this product.
21. JLCPCB, *PCB Capabilities*. https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-01; JLCPCB, *Controlled Impedance PCB Parameters and Stackup* (JLC04161H-7628 layer thicknesses; dielectric constants 4.4 for 7628 prepreg and 4.6 for the core; solder mask 0.6 mil over a trace, εr 3.8). https://jlcpcb.com/impedance, accessed 2026-12-03; IPC-2141A, *Design Guide for High-Speed Controlled Impedance Circuit Boards*, 2004 (microstrip equations).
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
39. Murata Manufacturing, *NTC Thermistors*, Cat. No. R44E-15, resistance-temperature table of the NCP□□XH103 parts (R25 = 10 kΩ, B25/50 = 3380 K). https://datasheet.octopart.com/NCP15XH103F03RC-Murata-datasheet-20747757.pdf, accessed 2026-12-03.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
