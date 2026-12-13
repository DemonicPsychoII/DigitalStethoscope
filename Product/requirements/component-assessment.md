# DigitalStethoscope product PCB: component assessment

Scope: the owner's decisions (rechargeable battery, 3.5 mm headphone output that drives headphones directly, USB flashing without over-the-air updates, an INMP441-class I2S microphone, ESP32-S3 with 16 MB flash and 8 or 16 MB PSRAM). Bracketed numbers point to the sources at the end. Prices are for 10 pieces: LCSC prices are in USD from LCSC's product API on 2026-11-30 (where the first price break is 5 pieces, the 5-piece price is given). Part-DB prices are in EUR. "Part-DB" means the part is listed in Nico's Part-DB; every listed part has stock 0.

## 0. Microphone lifecycle (affects the "INMP441 stays" decision)

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| INMP441ACEZ-R7 | **Obsolete**; DigiKey suggests ICS-43434 as substitute [20] | module only (id 19) | – |
| ICS-43434 | **EOL** at TDK [21] and Mouser (Part-DB); VDD 1.65–3.63 V; 24-bit I2S; SNR 65 dBA; −26 dBFS [19]; low-power mode covers fWS 6.25–18.75 kHz, so it works at the firmware's 16 kHz [19] | yes (id 1) | 3.72 € (LCSC stock 9042) |
| **MMICT5848-00-012 (T5848)** | TDK "Production" [22]; **VDD 1.62–1.98 V only**, digital inputs at most VDD + 0.3 V or 1.98 V, whichever is less; SCK 600–800 kHz with 48 clocks per frame (low power, 16-bit, SNR 64 dBA) or 2.0–3.7 MHz with 64 clocks per frame (high quality, 24-bit, SNR 68 dBA, AOP 133 dB SPL); −3 dB at 27 Hz [18, Tables 1–3, 6–8] | no | $3.37; JLCPCB stock 254 on 2026-12-03, LCSC C20344623 [36] |
| SPH0645LM4H-B (Knowles) | I2S; reported to have I2S timing issues with the ESP32 (unverified, from a third-party breakout page [23]) | no | $2.02 (LCSC stock 0) |

**Recommendation:** the T5848. The INMP441 cannot go on a new PCB, and its successor, the ICS-43434, is end of life at TDK [21] and specifies its response from 60 Hz [19], above the lower end of heart sounds. The T5848 is in production [22], reaches −3 dB at 27 Hz and 68 dBA SNR against the ICS-43434's 65 dBA [18] [19]. It needs a 1.8 V supply, a three-line level translator and an I2S clock in one of its two ranges: the firmware's 16 kHz × 64-bit frame (BCK 1.024 MHz) lies between them, so the I2S runs at 16 kHz × 48 clocks = 768 kHz or at 32 kHz × 64 clocks = 2.048 MHz [18, Table 7]. The board parts for this are in section 11.

## 1. ESP32-S3 module

Firmware evidence (`prj.conf`, build `filter-library/build-ci-app` of 2026-11-30): `zephyr.bin` is 811,732 B in a 14,848 KiB application partition. `.ext_ram.data` is 1.09 MiB with `CONFIG_ESP_SPIRAM_HEAP_SIZE`=1 MiB, so PSRAM use is about 2 MiB or less of 8 MiB. The flash layout pins the server profile at 0xF00000, which needs 16 MB of flash. PSRAM runs in octal mode at 40 MHz (`SPIRAM_MODE_OCT`, `SPIRAM_SPEED_40M`).

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| **ESP32-S3-WROOM-1-N16R8** | 16 MB quad flash + 8 MB octal PSRAM (ESP32-S3R8, VDD_SPI 3.3 V); ambient −40…65 °C, or 85 °C with PSRAM ECC at 15/16 of the size [1]; PCB antenna; 25.5×18 mm | yes (id 3) | 4.70 € / $4.70 (LCSC stock 11878) |
| ESP32-S3-WROOM-1U-N16R8 | Same with U.FL connector and external antenna [1]; 19.2×18 mm | no | $4.52 (LCSC stock 19473) |
| ESP32-S3-WROOM-1-N16R16VA (-1U- variant too) | 16 MB PSRAM, ESP32-S3R16V, **VDD_SPI 1.8 V, so GPIO47/GPIO48 run at 1.8 V** [1]; not found at LCSC or Mouser on 2026-11-30 | no | unverified |

- Octal PSRAM takes GPIO33–37. On the module, IO35–IO37 are lost (IO33/34 are not on the module pins) [1][3]. The overlay already avoids them.
- The N16R16VA would move the WS2812 data line off GPIO48 (1.8 V). Flash is quad 3.3 V on every listed variant; only the R16V die needs 1.8 V VDD_SPI [1][2].
- Supply: Wi-Fi TX peak is 355 mA (802.11b, 20.5 dBm) [1]. Espressif asks for ≥500 mA at 3.3 V, ≥10 µF at the entrance, EN RC 10 kΩ/1 µF, and a ~3.0 V supervisor if the supply is slow [3].
- Antenna: put the PCB antenna past the board edge and keep ≥15 mm of clearance inside the housing [4]. If the plastic housing cannot give that, use the -1U variant with a U.FL antenna.

**Recommendation:** ESP32-S3-WROOM-1-N16R8. It is the module the firmware runs on today, with 3.3 V I/O everywhere and at least 4× headroom on PSRAM. No external flash or RAM is needed. Use the -1U variant only if the housing cannot keep 15 mm around the antenna.

## 2. USB (flashing and console)

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| **USBLC6-2SC6** | 2-line + VBUS TVS; IEC 61000-4-2 8 kV contact / 15 kV air; 3.5 pF max [10] | yes (id 184) | 0.15 € |
| TPD2E2U06DRLR | 2-line TVS; 25 kV contact; 1.5 pF [11] | no | $0.33 |
| TYPE-C-31-M-12 (receptacle) | 16-pin USB-C, SMD | yes (id 206) | 0.19 € |

- The internal USB Serial/JTAG on GPIO19 (D−) and GPIO20 (D+) is a CDC-ACM device with "host controllable chip reset and entry into download mode" [2]. No CH340/CP2102 bridge is needed, and no DTR/RTS transistor pair either.
- Guidelines: 22–33 Ω series resistors near the chip, 90 Ω ±10 % differential pair [3][4].
- Limitations [5]: the port disappears in deep sleep, and when firmware reconfigures GPIO19/20 or disables the controller. Recovery is GPIO0 low plus reset. **Keep a BOOT (GPIO0) and a RESET (EN) button or pads on the PCB.** GPIO0 needs a pull-up [3].
- The firmware console is still on UART0 (`zephyr,console = &uart0`). Moving the console and shell to `usb_serial` is a firmware task. Keep UART0 TX/RX test pads as a fallback.
- USB-C sink: 5.1 kΩ pull-downs on CC1 and CC2, one per pin (USB Type-C specification; not checked against the spec PDF here).

**Recommendation:** native USB-C to GPIO19/20, USBLC6-2SC6 (already in Part-DB), BOOT and RESET buttons, UART0 pads.

## 3. Battery charger with power path

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| **BQ25185DLHR** | Linear, 1 A charge; system load up to 3.125 A; SYS regulated at 4.5 V with input present; 3–18 V input, 25 V tolerant; resistor-set ILIM 100/500/1100 mA; 4 µA battery-only IQ; 10 kΩ NTC on TS/MR; 2.2×2.0 mm WSON-10 [6] | no | $1.38 (stock 4173) |
| BQ24074RGTR | Linear, 1.5 A charge; DPPM power path; OUT regulated at 4.4 V; 10.5 V OVP (28 V rating); NTC input; 3×3 mm QFN-16 [7] | no | $2.00 (stock 570) |
| MCP73871-xxxI/ML | Load sharing, 1.8 A total input, 50 mA–1 A charge, VBAT options 4.10/4.20/4.35/4.40 V [8] | no | $4.39 (LCSC stock 0) |

Not chosen: MCP73831/TP4056 (in Part-DB), because they have no power path. The I2C BQ25180 has a Zephyr charger driver but is a BGA-8 part ($1.59). BQ25620 is a switch-mode charger, oversized for this load [9].

**Recommendation:** BQ25185. It is the smallest and cheapest true power-path charger, its SYS rail of ≤4.5 V suits the buck-boost below, and it has the lowest battery drain when off. Set ILIM to 500 mA so a plain USB-C port without PD is not overloaded (USB-C current advertisement not checked here). Its STAT1/2 pins drive the charge LED.

**Charge temperature window.** The cell takes charge only between 0 °C and 45 °C [33]. The BQ25185's fixed TS thresholds give about 1.7 °C to 59.5 °C with the 10 kΩ, B 3435 K NTC it is set up for [6, §5.5, §6.3.9]; no resistor network around one NTC holds both limits inside 0 to 45 °C over the thresholds' tolerances. A 10 kΩ NTC with a steeper curve keeps the cold limit above 0 °C and gives a second hot limit below 60 °C: with the TDK B57861S0103F040 (characteristic 8016, B25/50 3934 K; R25 and B ±1 %) connected to TS directly, TS stops charging between 1.9 and 6.3 °C and between 50.8 and 58.8 °C [41]; the Murata NXFT15XV103 of the same curve gives 2.0 to 6.4 °C and 50.8 to 58.8 °C [35]. The NTC is a leaded part taped to the cell; the board NTC NCP15XV103J03RC (B25/50 3900 K) is the alternative, and a TMP390A2DRLR temperature switch (±1.5 °C from 0 °C to 70 °C, resistor-set trip, 0.5 µA, SOT-563; LCSC C5219772) disables charging through CE above 38 °C [34]. Factory-set switches with a push-pull output and a trip at or below 45 °C (MCP9502, TC6502) have no JLCPCB stock [30].

## 4. Fuel gauge (I2C)

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| **MAX17048G+T10** | ModelGauge, no sense resistor, 23 µA active / 3 µA hibernate, VDD 2.5–4.5 V [12]; Zephyr `fuel_gauge/max17048` driver | yes (id 189) | 1.72 € (stock 29347) |
| MAX17055ETB+ | ModelGauge m5 EZ with sense resistor; 7 µA hibernate; VBATT 2.3–4.9 V [13]; Zephyr sensor driver | no | $2.68 (stock 160) |
| BQ27441DRZR-G1A | Impedance Track, 10 mΩ sense resistor, 400 kHz I2C [14]; Zephyr sensor `bq274xx` | no | $4.94 (LCSC stock 0) |

**Recommendation:** MAX17048. A sense resistor brings no benefit for a percentage display, the part is already in Part-DB, and it has a native Zephyr fuel-gauge driver.

## 5. 3.3 V rail and on/off

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| **TPS63802DLAR** | Buck-boost, VIN 1.3–5.5 V, 2 A at VIN ≥2.3 V / 3.3 V out, IQ 11 µA, EN must not float [15] | no | $0.82 (stock 10730) |
| TPS63020DSJR | Buck-boost, 1.8–5.5 V in, 2 A at VIN >2.5 V, IQ 25 µA, 4 A switches, PG output [16] | no | $0.83 (stock 13734) |
| TLV75533PDBVR (LDO) | 500 mA, dropout 238 mV max at 500 mA [17] | yes (id 178) | 0.12 € |

- With an LDO, 3.3 V holds only while VSYS ≥ ~3.54 V, so the cell's lower part is lost. The share of capacity depends on the cell (not quantified, unverified). TPS63901 is ruled out: >400 mA out [24] is below the 355 mA Wi-Fi peak plus audio.
- Soft power latch (the topology, not one part): the power button pulls TPS63802 EN high from VSYS. The ESP32 then holds EN through a GPIO and a diode or small MOSFET (AO3400A/AO3401A in Part-DB), reads the button on a second GPIO, and releases EN after a long press. Off-state drain is the charger IQ (4 µA [6]) plus the gauge (3 µA [12]) plus TPS63802 shutdown current.

**Recommendation:** TPS63802 after BQ25185 SYS, with a button-driven EN latch.

## 6. Headphone output

The PCM5102A line output is specified for loads ≥1 kΩ and 2.1 Vrms [25]. It cannot drive 16–32 Ω headphones. MAX98357A (in Part-DB) is a mono class-D speaker amplifier with a bridge-tied (BTL) output. That output cannot share a ground with a 3.5 mm TRS jack and has no stereo, so it is out.

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| **TLV320DAC3100IRHBR** | Stereo DAC + headphone driver, 30 mW/ch into 16 Ω at 3.3 V, AC-coupled output (DC-blocking capacitors needed); headphone detect with debounce; de-pop and soft start; PLL can run from BCLK (no MCLK); analogue VOL/MICDET pin 0…0.5·AVDD (unused with the volume wheels); AVDD/HPVDD 2.7–3.6 V, **DVDD 1.65–1.95 V** [26]; Zephyr `ti,tlv320dac` driver | no | $1.70 (stock 799) |
| PCM5102APWR + TPA6132A2RTER | Keeps the existing DAC. TPA6132A2: DirectPath 0 V-biased output (no capacitors), 25 mW into 16 Ω, pop suppression, 2.3–5.5 V, gain −6/0/3/6 dB [27]. Volume stays digital in firmware; no jack detect | PCM5102A module only | $1.40 + $4.00 (TPA6132A2 LCSC stock 0) |
| ES8388 / WM8960 | ES8388 is a codec with ADC and no Zephyr driver; WM8960 has a Zephyr driver | no | $0.94 / $13.06 (stock 0) |

- Pop and click: the DAC3100 sequences its own power-up [26]. With the PCM5102A, use XSMT soft mute plus the TPA6132A2's internal suppression [25][27].
- Volume: the product replaces the potentiometer with two endless wheels (section 9), so the volume is set through the DAC3100's digital volume register over I2C; its analogue VOL pin stays unused. A hardware volume ceiling (fixed gain) limits acoustic shock.
- Jack: 3.5 mm with a detect switch: SJ-3524-SMT-TR ($0.84); the PJ-313D at LCSC has three terminals and no detect switch ([chestpiece-and-mechanical-parts.md](chestpiece-and-mechanical-parts.md)). ESD on the tip and ring with TPD1E10B06 ($0.18/5 pcs).

**Recommendation:** TLV320DAC3100. One chip drives the headphones and gives jack detect, de-pop and a digital volume control, it has an upstream Zephyr driver, and it costs less than PCM5102A + TPA6132A2. It needs I2C, a reset GPIO and a 1.8 V LDO for DVDD.

## 7. Indicators

| MPN | Key facts | Part-DB | Price @10 |
|---|---|---|---|
| SK6812MINI-E | VDD 3.7–5.5 V; VIH 0.65·VDD; 12 mA/colour [28] | yes (id 199) | 0.08 € |
| WS2812B-B/W | VDD 3.7–5.3 V; VIH 2.7 V in this datasheet [29] | yes (id 198) | 0.10 € |
| **LTST-C19HE1WT** | Discrete common-anode RGB, 1.6×1.6 mm (LCSC parameters) | no | $0.07 |

- Both addressable LEDs are out of spec on 3.3 V. On VSYS they drop below 3.7 V as the battery runs down, and 0.65·4.5 V = 2.9 V is marginal for a 3.3 V data line. They also have a static current that the garbled datasheet table does not show reliably (unverified).
- Charge LED: BQ25185 STAT pins drive a KT-0603 LED (Part-DB) directly. The button LED stays on a GPIO through a resistor, as today.

**Recommendation:** a discrete RGB LED on three LEDC PWM channels at 3.3 V. It has no level problem and draws no idle current. Blue headroom at 3.3 V must be checked against its forward voltage (unverified).

## 8. Also needed

- **Battery:** a 1S Li-ion/LiPo pack with its own protection board, on a keyed JST-PH header (B2B-PH-K-S, through hole), and a 10 kΩ NTC wired to TS [6]. On-board protection (DW01A + FS8205A) only if the pack has none.
- **ESD** on the USB, the jack, every user button, the switch and the volume wheels (TPD1E10B06). Espressif also asks for ESD at the power entrance [3].
- **Test points:** VBUS, VSYS, VBAT, 3V3, 1V8, GND, EN, GPIO0, UART0 TX/RX, I2C, I2S lines.
- **Unique ID:** not needed. The ESP32-S3 eFuse holds the factory MAC and 1792 user bits [2].
- **RTC:** not needed with SNTP. XTAL_32K is optional [2].
- **I2C bus:** charger (if the BQ25180 is chosen), fuel gauge and DAC3100 share one bus with pull-ups.

## 9. Volume wheels

The product has an endless volume wheel on each side of the housing. Either wheel changes the
same volume, so the operator reaches one with the thumb of either hand. Each wheel lies parallel
to the PCB on the hollow shaft of a vertical incremental encoder, and its rim protrudes through a
slot in the side wall.

| MPN | Key facts | Part-DB | Availability |
|---|---|---|---|
| **EC10E1220501** (Alps Alpine) | 10 mm hollow-shaft incremental encoder, horizontal mounting, 9.0 mm mount height; 2-phase A/B, 12 pulses, 24 detents, detent torque 5 ± 3 mN·m; 100,000 cycles; rated 1 mA 5 V DC; status "Standard: mass-produced and recommended for new designs" [31] | no | LCSC C160889, Mouser 688-EC10E1220501 |
| EC05E1220401 (Alps Alpine) | 5 mm hollow-shaft encoder, **vertical** mounting, 2.8 high (2.7 body and a 0.1 step), 12 pulses, 12 detents, one full A/B cycle per detent, detent torque 1.6 ± 1.3 mN·m, 100,000 cycles [32]; the shaft stands perpendicular to the PCB, so a wheel on it lies parallel to the PCB | no | LCSC C116648, Mouser 688-EC05E1220401 |

- Two encoders take four GPIOs. The ESP32-S3 pulse counter decodes the quadrature in hardware;
  the pinned Zephyr revision has the `pcnt_esp32` sensor driver with the
  `SENSOR_CHAN_ENCODER_COUNT` and `SENSOR_CHAN_ROTATION` channels for several units [30].
- The firmware combines the steps of both wheels into one volume, keeps it within a ceiling and
  stores it across restarts. The two wheels turn in opposite senses for the same gesture, so each
  encoder's count carries its own sign; the
  [electromechanical interface](../mechanical/electromechanical-interface.md), section 10, gives
  the sign of each wheel. The 12 detents per revolution give a step that the operator can feel.

**Recommendation:** 2 × EC05E1220401 with Ø18.8 mm knurled wheels parallel to the PCB, whose rims
leave the side walls. The EC10E's 9.0 mm shaft height does not fit above the PCB in the 27 mm
body; the [electromechanical interface](../mechanical/electromechanical-interface.md), section 11,
gives the geometry.

## 10. Availability

All recommended parts are listed at LCSC and Mouser on 2026-11-30, with LCSC stock given in the
sections above. Mouser marks only the ICS-43434 as end of life; LCSC reports no lifecycle status
(Part-DB documentation). The exceptions are the microphone (section 0) and some alternatives that
LCSC lists with stock 0 on 2026-11-30: T5848, SPH0645, MCP73871, BQ27441, TPA6132A2 and WM8960; JLCPCB lists 254 T5848 on 2026-12-03 [36]. The
ESP32-S3-WROOM-1-N16R16VA is not listed at LCSC or Mouser. The TLV320DAC3100 has the smallest
stock of the recommended parts (799 at LCSC); order it with the first PCB batch.

## 11. Parts of the microphone, expander and power-off circuits

| MPN | Key facts | JLCPCB stock on 2026-12-03 [36] |
|---|---|---|
| **TPS7A2018PDBVR** (LCSC C963430) | 1.8 V low-noise LDO, ±1.5 % or ±30 mV output tolerance, PSRR 95 dB at 100 Hz and 1 kHz (20 mA), 7 µVrms noise; SOT-23-5 with IN 1, GND 2, EN 3, NC 4, OUT 5, the pinout of the TLV75518 [37] | 34049 |
| **SN74AXC4T774RSVR** (LCSC C1849454) | Four-bit dual-supply translator, 0.65–3.6 V on each side, one direction pin per bit; both ports high-impedance when either supply is below 100 mV; tpd ≤ 7 ns A→B and ≤ 6 ns B→A at VCCA 1.8 V, VCCB 3.3 V [38] | 4736 |
| **TCA6416ARTWR** (LCSC C182336) | 16-bit I2C I/O expander, 1.65–5.5 V, inputs tolerate 5.5 V above VCC, address 0x20 with ADDR low [39] | 28131 |
| **TPS3420DDRYR** (LCSC C1848416) | Two-input push-button timer, open-drain RST low while both inputs stay low longer than tTIMER: 12.5 s (10–15 s) with TS on VCC; 350 nA standby at 3.3 V; VCC 1.6–6.5 V [40] | 5 |

JLCPCB holds five TPS3420DDRYR and LCSC none [36]: one part for each of five boards, without the
attrition spares that JLCPCB adds to a placement. The order needs JLCPCB's allocation of five parts
and their spares, or the part consigned.

## Sources (accessed 2026-11-30)

1. Espressif, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, 2026-03-02. https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf
2. Espressif, *ESP32-S3 Series Datasheet*, v2.2, 2026-03-05. https://www.espressif.com/sites/default/files/documentation/esp32-s3_datasheet_en.pdf
3. Espressif, *ESP32-S3 Hardware Design Guidelines – Schematic Checklist*, latest (no version shown). https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html
4. Espressif, *ESP32-S3 Hardware Design Guidelines – PCB Layout Design*, latest. https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html
5. Espressif, *ESP-IDF Programming Guide: USB Serial/JTAG Controller Console*, stable. https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/usb-serial-jtag-console.html
6. Texas Instruments, *BQ25185 1-Cell, 1A Standalone Linear Battery Charger With Power Path*, SLUSF65B, rev. Aug 2026. https://www.ti.com/lit/ds/symlink/bq25185.pdf
7. Texas Instruments, *BQ2407x Standalone 1-Cell 1.5-A Linear Battery Chargers with Power Path*, SLUS810N, rev. Oct 2021. https://www.ti.com/lit/ds/symlink/bq24074.pdf
8. Microchip, *MCP73871 Stand-Alone System Load Sharing and Li-Ion/Li-Polymer Battery Charge Management Controller*, DS20002090E, 2019. https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73871-Data-Sheet-20002090E.pdf
9. Texas Instruments, *BQ25620/BQ25622*, SLUSEG2D, rev. Feb 2025. https://www.ti.com/lit/ds/symlink/bq25620.pdf
10. STMicroelectronics, *USBLC6-2 datasheet*, Rev 7, Dec 2021. https://www.st.com/resource/en/datasheet/usblc6-2.pdf
11. Texas Instruments, *TPD2E2U06*, SLLSEG9C, rev. Dec 2019. https://www.ti.com/lit/ds/symlink/tpd2e2u06.pdf
12. Maxim Integrated, *MAX17048/MAX17049 3µA 1-Cell/2-Cell Fuel Gauge with ModelGauge*, 19-6171 Rev 7, 11/16 (Part-DB copy of the LCSC datasheet). https://www.analog.com/media/en/technical-documentation/data-sheets/MAX17048-MAX17049.pdf
13. Maxim Integrated, *MAX17055 7µA 1-Cell Fuel Gauge with ModelGauge m5 EZ*, 19-8726 Rev 0, 1/17; figures from the search excerpt, PDF not opened (analog.com timed out). https://www.analog.com/media/en/technical-documentation/data-sheets/max17055.pdf
14. Texas Instruments, *bq27441-G1 System-Side Impedance Track Fuel Gauge*, SLUSBH1C, rev. Dec 2014. https://www.ti.com/lit/ds/symlink/bq27441-g1.pdf
15. Texas Instruments, *TPS63802 2-A Buck-Boost Converter*, SLVSEU9D. https://www.ti.com/lit/ds/symlink/tps63802.pdf
16. Texas Instruments, *TPS6302x Buck-Boost Converter with 4-A Switches*, SLVS916I, rev. Oct 2019. https://www.ti.com/lit/ds/symlink/tps63020.pdf
17. Texas Instruments, *TLV755P 500mA Low-Dropout Regulator*, SBVS320D, rev. Sep 2024. https://www.ti.com/lit/ds/symlink/tlv755p.pdf
18. TDK InvenSense, *T5848 Bottom Port I2S Digital Output Multi-Mode Microphone*, DS-000479 Rev 1.1, 15 September 2026. https://d17t6iyxenbwp1.cloudfront.net/s3fs-public/2026-10/DS-000479%20T5848%20Datasheet%20v1.1.pdf, accessed 2026-12-03
19. TDK InvenSense, *ICS-43434 datasheet*, DS-000069 Rev 1.2 (Part-DB copy). https://invensense.tdk.com/products/ics-43434/
20. DigiKey, *INMP441ACEZ-R7 product page* (status Obsolete, substitute ICS-43434). https://www.digikey.com/en/products/detail/tdk-invensense/INMP441ACEZ-R7/2606606
21. TDK InvenSense, *ICS-43434 product page* (status EOL). https://invensense.tdk.com/products/ics-43434/
22. TDK InvenSense, *T5848 product page* (status Production). https://www.invensense.tdk.com/en-us/products/microphone/t5848
23. atomic14, *ICS-43434 I2S Microphone Breakout Board*, Tindie (third-party claim). https://www.tindie.com/products/atomic14/ics-43434-i2s-microphone-breakout-board/
24. Texas Instruments, *TPS63901*, SLVSGC1B, rev. Aug 2024. https://www.ti.com/lit/ds/symlink/tps63901.pdf
25. Texas Instruments, *PCM510xA 2.1 VRMS Audio Stereo DAC*, SLAS859C, rev. May 2015. https://www.ti.com/lit/ds/symlink/pcm5102a.pdf
26. Texas Instruments, *TLV320DAC3100 Low-Power Stereo Audio DAC*, SLAS671C, rev. Jan 2017. https://www.ti.com/lit/ds/symlink/tlv320dac3100.pdf
27. Texas Instruments, *TPA6132A2 25-mW DirectPath Stereo Headphone Amplifier*, SLOS597B, rev. Jul 2017. https://www.ti.com/lit/ds/symlink/tpa6132a2.pdf
28. OPSCO, *SK6812MINI-E-012 datasheet*, Rev B/1 (Part-DB copy).
29. Worldsemi, *WS2812B-B/W datasheet* (Part-DB copy).
30. LCSC product API `wmsc.lcsc.com/ftps/wm/product/detail?productCode=…`, prices and stock on 2026-11-30; Zephyr tree at revision 357467a0 (`drivers/audio`, `drivers/fuel_gauge`, `drivers/charger`) for driver availability.

31. Alps Alpine, "EC10E1220501, 10mm Size Hollow Shaft Type EC10E Series", product page, https://tech.alpsalpine.com/e/products/detail/EC10E1220501/, accessed 2026-11-30.
32. Alps Alpine, "EC05E1220401, 5mm Size Hollow Shaft Type EC05E Series", product page, https://tech.alpsalpine.com/e/products/detail/EC05E1220401/, accessed 2026-11-30.
33. Jauch Quartz, *LP103450JH+PCM 2 wires 70 mm*, MATD 246520 Rev 1.1, August 2024 (charging temperature 0 °C to +45 °C). https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2026-12-03.
34. Texas Instruments, *TMP390 Ultra-Small, Dual-Channel (Hot and Cold Trip), 0.5-µA, Resistor-Programmable Temperature Switch*, SBOS904A, revised August 2020. https://www.ti.com/lit/ds/symlink/tmp390.pdf, accessed 2026-12-03.
35. Murata Manufacturing, *NTC Thermistors*, Cat. No. R44C-6, 2015-04-30, resistance-temperature tables of NXFT15XV103 and NCP□□XV103. https://datasheet.lcsc.com/datasheet/pdf/b9c7b6519a004e1695126648bb954e45.pdf?productCode=C98099, accessed 2026-12-12.
36. JLCPCB, *SMT parts library* search API (`selectSmtComponentList`), stock of C20344623, C963430, C1849454, C182336, C1848416 and C209896; LCSC product data of C1848416. https://jlcpcb.com/parts, accessed 2026-12-12.
37. Texas Instruments, *TPS7A20 300mA, Ultra-Low-Noise, Low-IQ, High PSRR LDO*, SBVS338H, revised July 2024. https://www.ti.com/lit/ds/symlink/tps7a20.pdf, accessed 2026-12-03.
38. Texas Instruments, *SN74AXC4T774 4-Bit Dual-Supply Bus Transceiver with Independent Direction Control, Configurable Voltage Translation, and Tri-State Outputs*, SCES898C, revised May 2022. https://www.ti.com/lit/ds/symlink/sn74axc4t774.pdf, accessed 2026-12-03.
39. Texas Instruments, *TCA6416A Low-Voltage 16-Bit I2C and SMBus I/O Expander With Voltage Translation, Interrupt Output, Reset Input, and Configuration Registers*, SCPS194F, revised January 2023. https://www.ti.com/lit/ds/symlink/tca6416a.pdf, accessed 2026-12-03.
40. Texas Instruments, *TPS342x Low-Power, Push-Button Controllers With Configurable Delay*, SBVS211B, revised April 2015. https://www.ti.com/lit/ds/symlink/tps3420.pdf, accessed 2026-12-03.
41. TDK Electronics (EPCOS), *NTC thermistors for temperature measurement, miniature sensors with bendable wires, series B57861S*, data sheet, March 2013, R/T characteristic 8016 (RT/R25 3.265 at 0 °C, 0.3603 at 50 °C, 0.2488 at 60 °C), B57861S0103+040: R25 and B25/100 ±1 %. LCSC C209896, https://www.lcsc.com/product-detail/C209896.html, accessed 2026-12-12.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
