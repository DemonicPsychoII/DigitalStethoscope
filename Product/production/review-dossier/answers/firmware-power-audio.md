# Main board revision B: power, firmware build, battery life, audio and programming

This page answers six review questions on main board revision B from its schematic generator
(`Product/hardware/kicad/generator/design.py`), its design notes (`Product/hardware/design-notes.md`),
its devicetree overlay ([digital_stethoscope_rev_b.overlay](../../../firmware/boards/digital_stethoscope_rev_b.overlay))
and the application firmware in [Development/system/coding/app](../../../../Development/system/coding/app/README.md).
Bracketed keys point to the sources at the end. Every current figure is typical at 25 °C unless
it says otherwise.

| Question | Short answer |
|---|---|
| 1. On/off | Start/Stop SW1 switches the 3.3 V converter on through Q1; the firmware keeps it on with GPIO46 (POWER_HOLD) through Q2 and switches off by releasing it. C8 bridges 2.4 to 3.3 s after a release or reset. The application does not drive POWER_HOLD, so it does not stay on by itself. |
| 2. Build tools | The DevKitC board target, the toolchain, `west flash`, OpenOCD and the crash decoder carry over. `local_ci.py build`, `build-firmware.ps1` and CI build the MVP image only. The application builds and links with the rev-B overlay. |
| 3. Battery life | About 23 h of listening on a new 1900 mAh cell (18 to 32 h over the load range). With the radio receiving continuously it is about 18 h. Switched off, the board draws about 7 µA. |
| 4. Audio output | The TLV320DAC3100's class-AB headphone drivers, AC-coupled to a 3.5 mm TRS jack; the class-D speaker output is unused. Gain is software-controlled by digital volume, analog volume and driver gain. The application does not configure the DAC. Use headphones of 16 Ω and up; 32 Ω is the better match. |
| 5. Programming | Flash, console and JTAG run over USB-C through the module's USB Serial/JTAG. UART0 and download control are on Tag-Connect pads. SW1 must stay pressed while the ROM bootloader runs. |
| 6. Components | Table in section 6. |

## 1. Switching on and off

### Circuit

| Part | Connection | Role |
|---|---|---|
| SW1 TL1240RQ | START_STOP_SWITCH to GND when pressed | Start/Stop button with red LED |
| D3 BAT54C (common cathode) | cathode START_STOP_SWITCH; anode 1 START_STOP_BUTTON (GPIO3, R27 10 kΩ to 3V3); anode 2 POWER_BUTTON_GATE | One button drives both the switch-on gate and the 3.3 V GPIO without connecting VSYS to the GPIO |
| Q1 AO3401A (P-MOSFET) | source VSYS, drain BUCK_ENABLE, gate POWER_BUTTON_GATE; R10 100 kΩ gate to VSYS | Connects the TPS63802 EN pin to VSYS while its gate is low |
| Q2 AO3400A (N-MOSFET) | drain POWER_BUTTON_GATE, source GND, gate POWER_HOLD (GPIO46, R12 100 kΩ to GND) | Firmware holds Q1's gate low |
| R11 100 kΩ | BUCK_ENABLE to GND | Holds EN low while Q1 is off |
| R39 100 Ω + C8 22 µF 25 V | BUCK_ENABLE to BUCK_ENABLE_HOLD to GND | Hold-up of EN across a reset; R39 limits the charging current of C8 |
| U5 TPS63802 | EN = BUCK_ENABLE; PG to MODULE_ENABLE | 3.3 V buck-boost; PG holds the module in reset until 3V3 is in regulation |
| R13 10 kΩ + C13 1 µF | 3V3 to MODULE_ENABLE to GND | Reset delay of the ESP32-S3 |

### Sequence and timing

- **Press.** SW1 pulls Q1's gate to the forward voltage of D3: at most 0.24 V at 0.1 mA [N1], with
  VSYS / R10 = 37 µA flowing. Q1's gate-source voltage is then about −3.5 V, beyond its
  threshold of −0.5 to −1.3 V [A1]. EN follows VSYS, above the 1.1 V rising threshold [T2, §8.5].
  C8 charges through R39 with τ = 100 Ω × 22 µF = 2.2 ms. The converter starts, PG releases
  MODULE_ENABLE once VOUT exceeds 95 % [T2, §9.3.10], and R13/C13 (τ = 10 ms) delay the module
  reset.
- **Release before the firmware holds.** C8 discharges through R39 and R11. EN stays above
  the 1.0 V falling threshold [T2, §8.5] for t = (R11 + R39) × C8 × ln(VSYS / 1.0 V):

  | VSYS | Hold-up |
  |---|---|
  | 3.0 V (cell at cut-off) | 100.1 kΩ × 22 µF × ln 3.0 = 2.4 s |
  | 3.7 V (nominal cell) | × ln 3.7 = 2.9 s |
  | 4.2 V (full cell) | × ln 4.2 = 3.2 s |
  | 4.5 V (SYS regulation with USB present [T4, §6.3.5]) | × ln 4.5 = 3.3 s |

  The 22 µF X5R capacitor loses part of its capacitance under DC bias, so the firmware deadline
  is shorter than these figures. The boot code drives POWER_HOLD high within 1 s of reset.
- **Hold.** GPIO46 high turns Q2 on, which keeps Q1's gate low after SW1 is released. GPIO46 is
  a strapping pin; R12 keeps it low at reset, as download boot requires [E1, Table 3-3].
- **Reset while on.** A watchdog or software reset returns GPIO46 to an input. R12 turns Q2
  off and C8 bridges the restart for the time in the table above. The restarted firmware
  asserts POWER_HOLD again within that time.
- **Switch-off.** The firmware drives GPIO46 low. Q1's gate rises to VSYS through R10 once SW1
  is released, and EN decays through R11 over the same 2.4 to 3.3 s. When EN falls below 1.0 V,
  the converter stops and PG drives MODULE_ENABLE low [T2, §9.3.10]. The module keeps running
  during that time, so the firmware mutes the DAC and switches the lights off before it
  releases POWER_HOLD, and then waits without restarting. As long as SW1 stays pressed, Q1
  remains on and the device remains on.

### States

| State | Condition | Rails | Firmware | Next state |
|---|---|---|---|---|
| S0 Off | SW1 released, POWER_HOLD low, EN < 1.0 V | VSYS from the cell; 3V3 off | not running | S1 on press; S0c on USB |
| S0c Off, charging | as S0, USB present | VSYS 4.5 V from VBUS, cell charging at 300 mA; 3V3 off; green D2 on while STAT2 is low [T4, Table 6-2] | not running | S1 on press; S0 on unplug |
| S1 Switching on | SW1 pressed | EN = VSYS through Q1; 3V3 rises; PG releases the module | booting; GPIO3 reads the held button | S2 on release before hold; S3 when POWER_HOLD goes high |
| S2 Hold-up | SW1 released, POWER_HOLD low, C8 above 1.0 V | 3V3 on from C8's charge on EN, for 2.4 to 3.3 s | must assert POWER_HOLD | S3 when it asserts; S0 when C8 runs out |
| S3 On | POWER_HOLD high | 3V3 on; with USB the cell charges and the system runs from VBUS | running; reads SW1 on GPIO3 | S4 on switch-off; S2 on reset |
| S4 Switching off | POWER_HOLD low, SW1 released | EN decays over 2.4 to 3.3 s | audio muted, lights off, idle | S0 (or S0c with USB) |

### Firmware behaviour

| Function | Hardware | Application |
|---|---|---|
| Start/Stop on GPIO3 | through D3, 10 kΩ pull-up | Read with a 30 ms debounce; short press below 2 s; long press at 2 s. A press already held at boot is the baseline and creates no event, so the switch-on press does not start listening |
| Short press | — | Starts or stops listening, or acknowledges a shown error |
| Long press (2 s) | — | In Idle requests Wi-Fi setup; otherwise rejected |
| POWER_HOLD on GPIO46 | Q2, R12, C8 hold-up | `power-hold-gpios` is in the overlay; the application does not drive it |
| Switch-off | GPIO46 low | No function |
| Charger fault on GPIO13 (STAT1) | 10 kΩ pull-up | In the overlay; not read |
| Fuel gauge on I2C and ALRT (GPIO12) | MAX17048 | In the overlay; I2C is not enabled in the application, so no state of charge |
| Charging state | STAT2 drives D2 only | The firmware cannot read it; the MAX17048 rate of charge is the only indication |

The application needs these functions for the board:

1. Drive POWER_HOLD high in an early `SYS_INIT` hook, within 1 s of reset, before Wi-Fi and audio
   start.
2. Switch off: mute the DAC, switch the lights off, set `MODE.EnSleep` in the MAX17048 so that it
   sleeps once the I2C lines fall low (0.5 µA instead of 3 µA in hibernate [M1, p.10]), then
   release POWER_HOLD and wait.
3. Switch off at a low state of charge from the MAX17048, before the cell's protection opens at
   3.00 V [J1].
4. Report a charger fault from GPIO13.

### Press assignment

The hardware switches on with any press. When on, the firmware decides what a press does. The
2 s long press already starts Wi-Fi setup in Idle, so a switch-off gesture must not pass
through it. The recommended assignment:

| Device state | Short press (< 2 s) | Long press (≥ 2 s) |
|---|---|---|
| Off | switches on | switches on |
| Idle | starts listening | switches off |
| Listening | stops listening | switches off |
| Error shown | acknowledges the error | switches off |
| Switching on, button held ≥ 5 s from power-on | — | starts Wi-Fi setup |

In this assignment, switch-off, the frequent action, gets the long press. Wi-Fi setup, which is
rare, moves to a hold during switch-on. An automatic switch-off after a period in Idle limits the
drain of a forgotten device. Section 3 gives about 34 h in Idle.

### Risks

- **Switch-on at high temperature.** With the device off, the switch node of D3 sits near VSYS
  through R10 and diode 2. Diode 1 is then reverse biased towards the de-energised 3V3 rail
  through R27. Its leakage flows through R10 and pulls Q1's gate below VSYS by I_R × 100 kΩ.
  The BAT54C leaks typically 0.35 µA at 25 °C and 25 µA at 85 °C at 3.3 V [N1, Fig. 2], giving
  35 mV and 2.5 V. 2.5 V exceeds the AO3401A threshold of −0.5 to −1.3 V [A1]. Q1 then needs to
  supply only 1.1 V / 100 kΩ = 11 µA into R11 to start the converter. Somewhere around 60 °C the
  device can switch itself on. With the 3V3 rail up, the leakage path disappears, so a firmware
  that releases POWER_HOLD without a button press can oscillate between on and off. A
  measurement on a hot board decides this. The countermeasures are a lower R10, such as 10 kΩ
  (0.25 V at 25 µA; 0.42 mA from VSYS while POWER_HOLD is on), or a silicon diode pair with a
  lower reverse current in place of D3.
- **Charge safety timer.** At 300 mA, a 1900 mAh cell needs 1900 / 300 = 6.3 h at constant
  current alone, plus the taper to the 30 mA termination (10 % of I_CHG [T4]). The BQ25185 has a
  360 min safety timer [T4]. A charge from empty can reach the timer and latch a fault, which
  stops charging before the cell is full. The timer behaviour while the system load takes part
  of the 500 mA input limit decides how often this happens.
- **No ship mode.** The BQ25185 has a factory mode only (3.2 µA). It is entered with VIN present by
  holding TS/MR low for 10 s, and left only by applying VIN [T4, §6.3.8]. On this board TS
  carries the NTC, so the field cannot use the mode. The off state is the S0 drain in section 3.

## 2. Build tools

The board carries the ESP32-S3-WROOM-1-N16R8 of the MVP's DevKitC-1. A rev-B build therefore uses
the Zephyr board target `esp32s3_devkitc/esp32s3/procpu` and adds the rev-B overlay after the
application's own overlay. The command, run from the repository root in the pinned Zephyr
environment:

```sh
west build --pristine=always -b esp32s3_devkitc/esp32s3/procpu Development/system/coding/app \
  -d build-rev-b -- \
  -DEXTRA_DTC_OVERLAY_FILE=$PWD/Product/firmware/boards/digital_stethoscope_rev_b.overlay
```

| Tool | Revision B | Notes |
|---|---|---|
| Pinned toolchain (`toolchain.json`, Zephyr 357467a0, SDK 1.0.1) | carries over | same SoC and module |
| Board target and overlays | carries over | the DevKitC target with the rev-B overlay; no separate board definition |
| `build-firmware.ps1` | MVP only | has no overlay parameter; use the `west build` command above |
| `local_ci.py build` / `run_ci.py build` | MVP only | builds `BOARD` without the overlay, so a rev-B build has no CI coverage. A second build of the application with the overlay in `run_ci.py build` adds it; that file lies outside `.github/workflows`, so the change does not need a policy PR |
| CI workflow `quality-gates.yml` | MVP only | runs `run_ci.py build` |
| `flash-firmware.ps1 <COM> -BuildDir build-rev-b` | carries over | `west flash` with esptool over the USB Serial/JTAG COM port. SW1 stays pressed while flashing (section 5) |
| `erase-flash.ps1` | carries over | as flashing |
| `debug-firmware.ps1` (OpenOCD) | carries over | the DevKitC `openocd.cfg` uses `interface/esp_usb_jtag.cfg`, the built-in USB JTAG on GPIO19/20, which reaches USB-C on this board |
| `decode-crash.ps1` | carries over | works from the ELF |
| Serial console and shell | UART0 | The DevKitC target chooses `uart0` (GPIO43/44) for `zephyr,console` and `zephyr,shell-uart`, at 115200 baud. On this board these pins reach only Tag-Connect pins 5 and 6 and TP24/TP25. The overlay enables `usb_serial` but does not choose it. Setting both chosen properties to `&usb_serial` puts the shell and log on USB-C |

**Link fix.** The rev-B overlay deletes `io-channels` from `zephyr,user`, because the board has
no potentiometer. It also turns `status_light` from a WS2812 on SPI into a `pwm-leds` node with
three LEDC channels. `physicalinterface.c` instantiated `ADC_DT_SPEC_GET(zephyr_user)`
unconditionally and drove the status light through the LED strip API. The application now
derives both from the devicetree:

- `CONFIG_PHYSICALINTERFACE_VOLUME_POTENTIOMETER_FITTED` depends on
  `$(dt_node_has_prop,/zephyr,user,io-channels)`. Without the property, the ADC code is not
  compiled, and the volume is reported ABSENT at the safe 0 %.
- A hidden `CONFIG_PHYSICALINTERFACE_STATUS_LIGHT_PWM_LEDS` follows
  `$(dt_nodelabel_has_compat,status_light,pwm-leds)` and selects `CONFIG_LED`. Zephyr then builds
  `LED_PWM` and the ESP32 LEDC PWM driver. `physicalinterface.c` sets each colour with
  `led_set_brightness()` on the child of `status_red`, `status_green` and `status_blue`, scaled
  from 0–255 to 0–100 %.

The rev-B build links: FLASH 808 660 B of 16 MiB (4.8 %), DRAM 222 232 B (55.7 %), IRAM
71 508 B (17.2 %), PSRAM 1 861 696 B.

The volume wheels have no firmware: the PCNT units are defined in the overlay but not read. The
Zephyr `pcnt_esp32` driver returns only unit 0 through `sensor_channel_get()`. Reading both
wheels takes the asynchronous sensor API (`CONFIG_SENSOR_ASYNC_API`, `sensor_read()` with
channel indices 0 and 1) [Z1].

## 3. Battery life

### Current budget on the 3.3 V rail

| Load | Listening, typical | Range | Basis |
|---|---|---|---|
| ESP32-S3 module, 240 MHz, one core (`CONFIG_MP_MAX_NUM_CPUS=1`), Wi-Fi radio idle | 66 mA | 48 to 76 mA | modem-sleep: 65.9 mA with one core running and all peripheral clocks on; 47.6 mA in WAITI; +10 mA for flash access [E1, Table 5-9] |
| ESP32-S3 module, radio receiving continuously | 95 mA | 95 to 97 mA | 802.11n RX, HT20/HT40 [E2, Table 6-4] |
| ICS-43434 | 0.6 mA | 0.49 to 0.55 mA | 490 µA typical, 550 µA maximum at 1.8 V and 48 kHz; no figure for 3.3 V [I1, Table 2] |
| TLV320DAC3100, stereo headphone playback | 8 mA | 7.4 to 8 mA | 24.3 mW at AVDD = HPVDD = 3.3 V, DVDD 1.8 V, 48 kHz, PRB_P7 [T1, §6.3.8.1]: 24.3 mW / 3.3 V = 7.4 mA, rounded up for the DVDD share that passes the linear 1.8 V regulator |
| Headphone load, 32 Ω, both channels | 1.6 mA | 0 to 5 mA | class-AB from one supply draws V_peak / (π × R_L) per channel: 0.1 mW per channel → 0.8 mA; 1 mW → 2.5 mA |
| TLV75518 ground current | 0.03 mA | 0.025 to 0.033 mA | [T3, §5.5] |
| Status light, one colour | 5 mA | 0 to 16 mA | ≈ 4 mA red, ≤ 6 mA green and blue (design notes, section 4); white at full brightness is 16 mA |
| Button light | 0 mA | 0 to 4 mA | (3.3 V − 2.0 V) / 330 Ω ≈ 4 mA, while an error code shows |
| Pull-ups | 1 mA | 0.4 to 2 mA | slide switch: one contact closed, 3.3 V / 10 kΩ = 0.33 mA; encoders: 0 to 4 × 0.33 mA by detent; jack without plug: 3.3 V / 11 kΩ = 0.3 mA; R12 0.03 mA |
| **Total, radio idle** | **82 mA** | 57 to 108 mA | |
| **Total, radio receiving** | **111 mA** | | ESP32-S3 at 95 mA |

### From the rail to the cell

The TPS63802 runs in forced PWM. Its efficiency at VOUT 3.3 V is about 88 % at 50 mA and 93 % at
100 mA from 3.6 V, and about 74 % and 85 % from 4.2 V [T2, Fig. 10-6]. At 82 mA and a mean cell
voltage of 3.7 V, the interpolated efficiency is 89 %. On the VSYS side, R10 and R11 each carry
VSYS / 100 kΩ = 37 µA while the device is on, and the MAX17048 draws 23 µA [M1]. Both are below
0.1 mA.

| Case | Rail power | Efficiency | Cell power | Runtime on 1900 mAh × 3.7 V = 7.03 Wh |
|---|---|---|---|---|
| Listening, radio idle (typical) | 3.3 V × 82 mA = 271 mW | 89 % | 305 mW | **23 h** |
| Listening, low end (WAITI CPU, no LEDs, quiet) | 3.3 V × 57 mA = 188 mW | 87 % | 216 mW | 32 h |
| Listening, high end (flash access, white status light, 1 mW per channel) | 3.3 V × 108 mA = 355 mW | 92 % | 386 mW | 18 h |
| Listening, radio receiving continuously | 3.3 V × 111 mA = 367 mW | 92 % | 399 mW | **18 h** |
| On in Idle, radio idle, DAC off | 3.3 V × 54 mA = 177 mW | 86 % | 205 mW | 34 h |

The application joins a saved network at boot and stays associated. It performs no network work
while listening, and the radio's mean current then lies between the radio-idle and
radio-receiving rows. The application does not record or stream audio. Its uploads are short
FHIR requests with transmit peaks of up to 355 mA [E2, Table 6-4], and their share of the charge
is negligible against hours of listening.

The 1900 mAh is the cell's minimum capacity at 0.2 C to 3.0 V [J1]. At 82 mA (0.04 C), the
capacity is at least that figure. After 300 cycles the cell keeps about 80 % [J1]: about 18 h of
listening.

### Off

| Drain from the cell | Typical | Maximum | Basis |
|---|---|---|---|
| BQ25185, battery only | 4 µA | 5 µA | I_Q_BAT [T4, p.6] |
| MAX17048, hibernate | 3 µA | 5 µA | [M1]; 0.5 µA typical and 2 µA maximum in sleep, with `MODE.EnSleep` set and the I2C lines low [M1, p.10] |
| TPS63802, shutdown | 0.05 µA | 0.6 µA | [T2, §8.5] |
| D3 reverse leakage through R10 and R27 | 0.35 µA | — | [N1, Fig. 2], at 25 °C; 25 µA at 85 °C |
| Q1, Q2 drain leakage | — | 1 µA each | IDSS at 30 V [A1]; far lower at 3.7 V |
| **Total** | **≈ 7.4 µA** (4.9 µA with EnSleep) | ≈ 13 µA | |

7.4 µA take 7.4 µA × 730 h = 5.4 mAh per month, or 0.3 % of 1900 mAh. The board would need
1900 mAh / 7.4 µA = 29 years to empty the cell, so the cell's own self-discharge sets the shelf
time. The Jauch data sheet gives no self-discharge figure [J1]. The cell ships at ≤ 30 % state of
charge [J1].

## 4. Audio output

### Amplifier

The output is amplified. The TLV320DAC3100 drives the jack from its stereo headphone drivers HPL
and HPR. Each output is AC-coupled through 2 × 220 µF (C23/C24 left, C25/C26 right), with bleed
resistors of 1 kΩ (R20, tip) and 10 kΩ (R21, ring) and TPD1E10B06 ESD diodes (U8, U9). The mono
class-D speaker output SPKP/SPKM is separate [T1, §6.3.10.12.2] and is left unconnected. The
drivers run from HPVDD = 3V3_AUDIO behind ferrite FB1.

### Gain controls

| Control | Register | Range | Source |
|---|---|---|---|
| DAC digital volume | page 0, registers 65 (left) and 66 (right) | +24 dB to −63.5 dB in 0.5 dB steps | [T1, p.34, pp.75–76] |
| DAC channel mute | page 0, register 64, bits D3/D2 | mute | [T1, p.75] |
| Digital volume soft-stepping | page 0, register 63, bits D1–D0 | 0.125 dB per sample, per 2 samples, or off | [T1, p.34] |
| Headphone analog volume | page 1, registers 36 (HPL) and 37 (HPR), bits D6–D0 | 0 dB to −78 dB, mostly in 0.5 dB steps, and mute | [T1, §6.3.10.11.2, Table 6-24] |
| Headphone driver gain | page 1, registers 40 (HPL) and 41 (HPR), bits D6–D3 | 0 to +9 dB in 1 dB steps; bit D2 unmutes | [T1, pp.83–84] |
| Headphone driver power-up and pop control | page 1, register 33 | power-on time 0 to 6.1 s, ramp step 0 to 3.9 ms | [T1, p.82] |
| Class-D driver gain | page 1, register 42, bits D4–D3 | 6, 12, 18, 24 dB | [T1, p.84] |

The application drives no codec: `CONFIG_I2C` and `CONFIG_AUDIO_CODEC` are off, and GPIO45's
100 kΩ pull-down holds the DAC in reset. The application scales the samples with a linear
software gain of 0 to 100 % before I2S. The Zephyr `ti,tlv320dac` driver [Z2] behaves as follows
once it is enabled:

- It sets the output common mode to 1.65 V.
- It configures HPL and HPR as **line-out** drivers (page 1, register 44, bits D2 and D1). Their
  rated load is 10 kΩ [T1, §4.3].
- It unmutes the headphone drivers at 0 dB.
- It maps `AUDIO_PROPERTY_OUTPUT_VOLUME` (0 to −78 dB) to the headphone analog volume, starting
  at register value 64.
- It leaves the digital volume at 0 dB.
- It powers up the class-D amplifier.

For this board, the firmware therefore also sets the headphone driver mode (register 44, D2 and
D1 = 0) and powers down the class-D amplifier (page 1, register 32, bit D7 = 0). The product
requirements put the volume wheels on the DAC digital volume.

### Headphones

| Property | Value | Source or derivation |
|---|---|---|
| Load | ≥ 16 Ω | minimum headphone load [T1, §4.3] |
| Full-scale output | 0.707 V rms at 0 dB driver gain, common mode 1.65 V | [T1, p.8] |
| Power at full scale | 0.707² / 32 Ω = 15.6 mW; 0.707² / 16 Ω = 31 mW | derived |
| Maximum power at THD+N −60 dB | 20 mW into 32 Ω; 60 mW into 16 Ω | [T1, p.8]; §6.3.10.12.1 of the same data sheet states up to 30 mW per channel into 16 Ω |
| Clipping limit | 1.65 V peak = 1.17 V rms | supply 3.3 V around 1.65 V |
| SNR, THD+N | 95 dB, −82 dB into 16 Ω | [T1, p.8] |
| Low-frequency corner | 1 / (2π × 32 Ω × 220 µF) = 23 Hz into 32 Ω; 45 Hz into 16 Ω | with the 440 µF per channel derated to about 220 µF by DC bias (design notes) |

Sound pressure follows from the headphone's sensitivity: SPL = sensitivity (dB SPL/mW) +
10 × log10(P / 1 mW). A 32 Ω headphone of 100 dB SPL/mW reaches 100 + 10 × log10(15.6) = 112 dB
SPL at full scale. Any common headphone of 16 to 300 Ω therefore plays loud enough.
High-impedance headphones get less power: 0.707² / 300 Ω = 1.7 mW, or 102 dB SPL at
100 dB SPL/mW. **32 Ω and above** is the better choice, because the corner frequency of 45 Hz
into 16 Ω cuts into the 20 to 200 Hz of heart sounds.

| Plug | Behaviour |
|---|---|
| Stereo TRS | Tip left (J1 pin 2, HEADPHONE_LEFT), ring right (J1 pin 3), sleeve GND (J1 pin 1) [D1] |
| Mono TS | The sleeve shorts the ring contact, so the right driver drives into ground through C25/C26. The left channel plays. Before such plugs are allowed, the right driver's short-circuit behaviour [T1] is checked or the right channel is muted |
| Four-pole TRRS, ground on the sleeve | Works as stereo; the microphone ring is unused |
| Four-pole TRRS, ground on the second ring | The three-pole jack does not contact the plug's ground, so left and right play in series through the headphone. The firmware sends the same signal on both channels, so almost nothing is heard |

**Headphone detect.** The jack's tip switch (pin 4) touches the tip when no plug is in. R22
(10 kΩ to 3V3) and the 1 kΩ tip bleed R20 then hold the switch node at 3.3 V × 1 / 11 = 0.30 V,
so GPIO11 reads low. A plug opens the switch and GPIO11 reads high, at least 2.67 V up to 85 °C
(design notes). The overlay declares `headphone-detect-gpios`; the application does not read it.
The detection mutes the output and powers the drivers down while no plug is in, and powers them
up with soft-stepping on insertion. The DAC's own headset detection (page 0, register 67) uses
the VOL/MICDET and MICBIAS pins [T1, §6.3.10.5], which this board leaves unconnected.

### Line output

The jack serves as a line output into a load of 10 kΩ or more. This is the mode the Zephyr driver
selects [T1, §4.3]. Full scale is 0.707 V rms (−3.0 dBV) at 0 dB driver gain and rises with the
driver gain up to the 1.17 V rms (+1.4 dBV) clipping limit. The 1 kΩ bleed R20 on the left
channel is in parallel with the line input.

## 5. Programming and debugging

| Path | Pins | Use |
|---|---|---|
| USB-C J2 → USBLC6-2SC6 → 22 Ω → GPIO19/20 | USB Serial/JTAG of the ESP32-S3 | Flashing with esptool / `west flash`: esptool selects `--before usb-reset` and puts the chip into download mode with no button [E3, E4]. JTAG debugging with OpenOCD `esp_usb_jtag` and the ROM log. The application's shell when the overlay chooses `usb_serial` |
| Tag-Connect TC2030-IDC-NL J4: 1 3V3, 2 EN, 3 GND, 4 IO0, 5 TX, 6 RX | UART0 (GPIO43/44), EN, GPIO0 | UART download with the classic DTR/RTS reset on EN and IO0; the application's shell and log at 115200 baud |
| TP22 EN, TP23 BOOT, TP24 TX, TP25 RX | same nets | probing |
| BOOT S3, RESET S4 | GPIO0, EN | manual download mode |

There is no external JTAG: MTCK, MTDO, MTDI and MTMS are GPIO39 to GPIO42, which carry the left
wheel's phase B and the DAC's I2S.

**Power while programming.** The ROM bootloader and download mode do not drive GPIO46. Every
reset that esptool or OpenOCD triggers therefore releases POWER_HOLD, and the board switches off
2.4 to 3.3 s later. **SW1 stays pressed** from before the reset until the new application runs
and holds the power. A 3.3 V supply on Tag-Connect pin 1 does not replace this: with the
converter off, the TPS63802 drives PG low and so holds MODULE_ENABLE low [T2, §9.3.10].

**Download mode with a broken application.** Download boot needs GPIO0 low and GPIO46 low
[E1, Table 3-3]; R12 keeps GPIO46 low.

1. Keep SW1 pressed.
2. If the application still runs USB Serial/JTAG, esptool enters download mode by itself.
3. Otherwise hold BOOT S3, press and release RESET S4, then release S3. The ROM then waits in
   joint download mode on USB Serial/JTAG and on UART0.

This is also the way in when the application disables USB Serial/JTAG or reconfigures GPIO19/20
[E3]. With Tag-Connect, a programmer drives IO0 and EN the same way. S3, S4 and J4 sit on the top
side of the board, inside the housing.

## 6. Component roles

| Block | Designator | Part | Function | Key value |
|---|---|---|---|---|
| Connectors | J2 | GCT USB4105-GF-A | USB-C receptacle: power and USB 2.0 | VBUS ≤ 500 mA |
| Connectors | R1, R2 | 5.1 kΩ | CC pull-downs (Rd): USB-C sink | 5.1 kΩ |
| Connectors | J3 | JST B2B-PH-SM4-TB | cell connector, bottom side | 2 mm pitch |
| Connectors | J1 | Same Sky SJ-3524-SMT-TR | 3.5 mm TRS jack with tip switch | tip L, ring R |
| Connectors | J4 | Tag-Connect TC2030-IDC-NL pads | 3V3, EN, GND, IO0, TX, RX | copper only |
| Protection | U2 | ST USBLC6-2SC6 | ESD on USB D+/D− and VBUS | — |
| Protection | D4 | MDD SMF12A | VBUS surge TVS | 12 V stand-off, 19.9 V clamp |
| Protection | Q3, R17 | AO3401A, 100 kΩ | reverse-polarity protection of the cell | gate to GND |
| Protection | U8, U9 | TI TPD1E10B06 | ESD on tip and ring | — |
| Protection | U13 | TI TPD1E10B06 | ESD on the Start/Stop contact, which connects to VSYS | — |
| Protection | U11, U12 | ProTek SRV05-4 | ESD on the encoder lines, the filter lines and GPIO3 | — |
| Charging | U3 | TI BQ25185DLHR | linear charger with power path | VBATREG 4.2 V, SYS 4.5 V with USB |
| Charging | R3 | 18 kΩ | input limit and charge voltage set | ILIM 500 mA, 4.2 V |
| Charging | R4 | 1 kΩ | charge current set | ICHG = 300 A·Ω / 1 kΩ = 300 mA |
| Charging | RT1 | Murata NCP15XH103F03RC | cell-bay temperature on TS | 10 kΩ, β 3435 K |
| Charging | R6, D2 | 1 kΩ, Lite-On LTST-S270KGKT | green charge light from VBUS through STAT2 | ≈ 3 mA |
| Charging | R5 | 10 kΩ | STAT1 pull-up → CHARGER_FAULT (GPIO13) | low = fault |
| Charging | C1, C2, C3 | 1 µF, 10 µF, 10 µF 25 V | VBUS, VSYS, VBAT capacitors | — |
| Fuel gauge | U4 | Analog Devices MAX17048G+T10 | ModelGauge state of charge on VBAT, I2C 0x36 | 23 µA active |
| Fuel gauge | R7, C4 | 10 kΩ, 100 nF | ALRT pull-up (GPIO12), VBAT decoupling | — |
| Power | U5 | TI TPS63802DLAR | buck-boost VSYS → 3V3, forced PWM | 3.31 V, 2 A |
| Power | L1 | Murata DFE252012F-R47M | converter inductor | 0.47 µH |
| Power | R8, R9 | 511 kΩ, 91 kΩ | feedback divider | 0.5 V × (1 + 511/91) = 3.31 V |
| Power | C5, C6, C7 | 10 µF, 2 × 22 µF | converter input and output capacitors | — |
| Power | Q1, R10 | AO3401A, 100 kΩ | switch-on: SW1 pulls the gate low, EN = VSYS | VGS(th) −0.5 to −1.3 V |
| Power | Q2, R12 | AO3400A, 100 kΩ | power hold from GPIO46 | R12 keeps the strap low |
| Power | D3 | Nexperia BAT54C | separates GPIO3 (3.3 V) from Q1's gate (VSYS) | common cathode |
| Power | R11, R39, C8 | 100 kΩ, 100 Ω, 22 µF 25 V | EN pull-down and reset hold-up | 2.4 to 3.3 s |
| Power | U6 | TI TLV75518PDBVR | 1.8 V LDO for DAC DVDD | 25 µA ground current |
| Power | C9, C10 | 1 µF, 1 µF | LDO capacitors | — |
| Power | FB1, FB2 | Murata BLM18PG121SN1D | 3V3_AUDIO and 3V3_MICROPHONE filters | 120 Ω at 100 MHz |
| MCU | U1 | Espressif ESP32-S3-WROOM-1-N16R8 | application processor, Wi-Fi | 16 MB flash, 8 MB octal PSRAM |
| MCU | C11, C12 | 22 µF, 100 nF | module supply | — |
| MCU | R13, C13 | 10 kΩ, 1 µF | module reset delay; TPS63802 PG on the same net | τ = 10 ms |
| MCU | Y1, C33, C34 | Epson FC-135, 2 × 18 pF C0G | RTC crystal on GPIO15/16 | 32.768 kHz, CL 12.5 pF |
| MCU | R14, S3 | 10 kΩ, XKB TS-1187A | BOOT (GPIO0) pull-up and button | low = download |
| MCU | S4 | XKB TS-1187A | RESET button on EN | — |
| MCU | R15, R16 | 22 Ω | USB series resistors | — |
| MCU | R19 | 100 kΩ | DAC reset pull-down on GPIO45, strap low | — |
| Audio in | U10 | TDK InvenSense ICS-43434 | I2S MEMS microphone, left slot, I2S0 | −26 dBFS at 94 dB SPL, SNR 65 dBA |
| Audio in | C27, C28, R25 | 100 nF, 1 µF, 100 kΩ | microphone decoupling, SD pull-down | — |
| Audio out | U7 | TI TLV320DAC3100IRHBR | stereo DAC with headphone drivers, I2S1 + MCLK, I2C 0x18 | 0.707 V rms full scale |
| Audio out | C14–C22 | 100 nF and 10 µF per supply | DAC decoupling | — |
| Audio out | C23–C26 | 4 × 220 µF 6.3 V X5R | headphone coupling, 2 per channel | 23 Hz into 32 Ω |
| Audio out | R20, R21 | 1 kΩ, 10 kΩ | tip and ring bleed resistors | — |
| Audio out | R22, R38, D5 | 10 kΩ, 15 kΩ, BAT54C (one diode) | headphone detect on GPIO11 with negative clamp | high = plug in |
| Audio out | R23, R24 | 4.7 kΩ | I2C pull-ups (DAC, fuel gauge) | 400 kHz bus |
| UI | SW1, R26 | E-Switch TL1240RQ, 330 Ω | illuminated Start/Stop; red LED on GPIO17 | ≈ 4 mA |
| UI | R27 | 10 kΩ | Start/Stop pull-up on GPIO3 | low = pressed |
| UI | D1 | Lite-On LTST-C19HE1WT | RGB status light, common anode on 3V3 | — |
| UI | R28, R29, R30 | 330 Ω, 100 Ω, 100 Ω | status light red, green, blue (LEDC on GPIO48/47/14) | ≈ 4, ≤ 6, ≤ 6 mA |
| UI | SW2 | C&K JS203011SCQN | filter slide Raw / Murmur / BPM (GPIO18/21/38) | DP3T, poles in parallel |
| UI | R31, R32, R33 | 10 kΩ | filter slide pull-ups | — |
| UI | E1, E2 | Alps Alpine EC05E1220401 | left and right volume wheels on PCNT units 0 and 1 | 12 detents, 2 counts per detent |
| UI | R34–R37, C29–C32 | 10 kΩ, 10 nF | encoder pull-ups and debounce | τ = 0.1 ms |
| Test | TP1–TP29 | 1.0 mm pads | rails, I2C, I2S, MCLK, EN, BOOT, UART, headphone L/R | top side |

## Sources

- [A1] Alpha and Omega Semiconductor, *AO3401A 30V P-Channel MOSFET*, Rev 3.1, December 2023, electrical characteristics (VGS(th) −0.5 / −0.9 / −1.3 V at ID −250 µA; IDSS −1 µA at −30 V, −5 µA at TJ 55 °C), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/fee353dd1e9e0bc90b295f14f381aa4c.pdf?productCode=C15127, accessed 2026-12-03.
- [D1] Same Sky, *SJ-352X-SMT Audio Jack*, rev. 1.07, 2025-04-15. https://www.sameskydevices.com/product/resource/sj-352x-smt.pdf, accessed 2026-12-01.
- [E1] Espressif Systems, *ESP32-S3 Series Datasheet*, v2.2, 2026-03-05, Tables 3-1, 3-3, 5-7, 5-9, 5-10. https://www.espressif.com/sites/default/files/documentation/esp32-s3_datasheet_en.pdf, accessed 2026-12-03.
- [E2] Espressif Systems, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, 2026-03-02, Tables 6-4, 6-6, 6-7. https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf, accessed 2026-12-03.
- [E3] Espressif Systems, *ESP-IDF Programming Guide* v6.1.1 (ESP32-S3), "USB Serial/JTAG Controller Console" and "Configure ESP32-S3 Built-in JTAG Interface". https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/usb-serial-jtag-console.html and https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/jtag-debugging/configure-builtin-jtag.html, accessed 2026-12-03.
- [E4] Espressif Systems, *esptool documentation* (ESP32-S3), "Boot Mode Selection" and "Advanced Options". https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html and https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/advanced-options.html, accessed 2026-12-03.
- [I1] TDK InvenSense, *ICS-43434 Multi-Mode Microphone with I2S Digital Output*, DS-000069 Rev 1.2, 2016-08-29, Tables 1 to 3. https://cdn-shop.adafruit.com/product-files/6049/6049_DS-000069-ICS-43434-v1.2.pdf, accessed 2026-12-03.
- [J1] Jauch Quartz, *LP103450JH*, Jauch No. 246520, Rev 1.1, August 2024 (capacity 1920 mAh typical, 1900 mAh minimum at 0.2 C to 3.0 V; charge 4.2 V; protection 3.00 V ± 0.05 V; 300 cycles to about 80 %; shipped at ≤ 30 % state of charge). https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2026-12-03.
- [M1] Maxim Integrated, *MAX17048/MAX17049 3µA 1-Cell/2-Cell Fuel Gauge with ModelGauge*, 19-6171 Rev 7, November 2016 (active 23 µA, hibernate 3 µA, sleep 0.5 µA; sleep needs MODE.EnSleep, p.10), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/6ea2434b9fcbd476e93afe7bcb1f53c0.pdf?productCode=C2682616, accessed 2026-12-03.
- [N1] Nexperia, *BAT54C Schottky barrier diode*, product data sheet, 2022-07-01, Table 7 and Fig. 2 (typical reverse current at 3.3 V: about 0.35 µA at 25 °C, 25 µA at 85 °C), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/753e903e66757b8dda706efd5e61ce1e.pdf?productCode=C37704, accessed 2026-12-03.
- [T1] Texas Instruments, *TLV320DAC3100 Low-Power Stereo Audio DAC With Audio Processing and Mono Class-D Speaker Amplifier*, SLAS671C, revised January 2017. https://www.ti.com/lit/ds/symlink/tlv320dac3100.pdf, accessed 2026-12-03.
- [T2] Texas Instruments, *TPS63802 2-A, High-Efficient Buck-Boost Converter*, SLVSEU9D, revised January 2021, §8.5, §9.3.10, Fig. 10-6. https://www.ti.com/lit/ds/symlink/tps63802.pdf, accessed 2026-12-03.
- [T3] Texas Instruments, *TLV755P 500-mA Low-Dropout Regulator*, SBVS320D, revised September 2024, §5.5. https://www.ti.com/lit/ds/symlink/tlv755p.pdf, accessed 2026-12-03.
- [T4] Texas Instruments, *BQ25185 1-Cell, 1A Standalone Linear Battery Charger With Power Path*, SLUSF65B, revised August 2026 (I_Q_BAT 4 µA; factory mode §6.3.8; SYS 4.5 V §6.3.5; termination 10 % of I_CHG; safety timer 360 min; Table 6-2). https://www.ti.com/lit/ds/symlink/bq25185.pdf, accessed 2026-12-03.
- [Z1] Zephyr Project, `drivers/sensor/espressif/pcnt_esp32/pcnt_esp32.c` and `dts/bindings/sensor/espressif,esp32-pcnt.yaml` at revision 357467a011cd2557a1a3f0b4be83d817c4addc9b.
- [Z2] Zephyr Project, `drivers/audio/tlv320dac310x.c`, `tlv320dac310x.h` and `dts/bindings/audio/ti,tlv320dac.yaml` at revision 357467a011cd2557a1a3f0b4be83d817c4addc9b.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
