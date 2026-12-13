# Main board revision B, second design round — 3 December 2026

Nico, *Revision B decisions*, personal communication relayed by the orchestrating agent, T3 Code,
3 December 2026; the independent direction review `rev-b-direction-review-astra.md` (GPT-6.2-Astra,
3 December 2026) and the housing round-2 inputs (PR #260, head `18b09b6f`). The board itself is one
JLCPCB order without a hardware iteration; only the printed parts are iterated. Every change
therefore carries a datasheet derivation and a cheap rework option.

The product documents state the results in [design notes](../../../Product/hardware/design-notes.md),
[component assessment](../../../Product/requirements/component-assessment.md),
[release README](../../../Product/hardware/releases/rev-B/README.md),
[ordering list](../../../Product/production/ordering-list.md) and
[regulatory map](../../../Product/regulatory/regulatory-map.md).

## Microphone: T5848 on a 1.8 V island

**Decision.** U10 is the TDK T5848 (MMICT5848-00-012, LCSC C20344623) on its own TPS7A2018 LDO
(U20) behind FB2, with an SN74AXC4T774 translator (U15) whose directions are hard-wired: SCK and WS
from 3.3 V down, SD up, channel 4 input tied low. 33 Ω links R68–R70 sit on the 3.3 V side, LR is
strapped by R71 (0 Ω), WAKE and THSEL stay open, the 100 kΩ SD pull-down sits on the 1.8 V side.
Test points TP43–TP45 and TP10 cover the 1.8 V side. The ESP32-S3 stays. This replaces the
interim "keep the ICS-43434" instruction of the same day.

**Reasons.** The ICS-43434 is end of life at TDK and its datasheet specifies the response from
60 Hz (DS-000069 v1.2); the T5848 reaches −3 dB at 27 Hz and 68 dBA against 65 dBA (DS-000479
rev 1.1, Tables 1–3). JLCPCB stock on 3 December 2026: 254 T5848, 7185 ICS-43434. The dedicated
LDO isolates the microphone from the DAC's DVDD rail and from 3V3 ripple (PSRR 95 dB at 100 Hz and
1 kHz). The translator's VCC isolation keeps SCK and WS off the microphone while its supply is down
(DS-000479 §6.1).

**Open points.** The block is not tested on hardware before the order; a separate model review
checks it against the datasheets. TDK's datasheet excludes life-critical applications such as
medical equipment: series production needs TDK's approval or another part. The firmware must clock
the I2S at 768 kHz (16 kHz × 48) or 2.048 MHz (32 kHz × 64); the ESP32-S3 TRM check of both modes
belongs to the firmware round.

## GPIO expander scope and display

**Decision.** A TCA6416A (U16, 0x20) carries only signals whose loss leaves listening, volume,
Start/Stop, power and charging working: FILTER_BPM, HEADPHONE_DETECT, FUEL_GAUGE_ALERT, STAT1,
STAT2, USB_POWER_SENSE, DISPLAY_RESET and DISPLAY_CHIP_SELECT. FILTER_RAW and FILTER_MURMUR stay
native, so the filter position stays readable without the expander (BPM = neither low). The display
uses IO11 (MOSI), IO12 (SCK), IO13 (DC) and IO38 (backlight PWM). The display supply and the
backlight control each have a 0 Ω link (R63, R64); R65–R67 (100 kΩ, above the TXB0108's 50 kΩ minimum) hold BL off, RST inactive and CS
deselected while the pins float. The expander interrupt goes to a test point only; the firmware
polls.

**Reasons.** Orchestrator instruction after the direction review: neither the display nor the
expander is tested before the order, so a failure must not reach the core function.

## Display connector as wire pads

**Decision.** J5 is eight 0.9 × 2.2 mm wire pads at 1.27 mm pitch at u 47.5, v 3.5, provisionally,
instead of the S8B-PH-SM4-TB header. The Waveshare cable is cut at its jumper end and soldered on.

**Reasons.** The board has no free 20 × 7.6 mm top area for the PH header; the only free area of
about 11 × 5 mm is at that position. **Open:** the display placement and with it the final J5
position; the module's supply current, which the module documentation available to the project
does not state; the pin order of the cable against the module drawing.

## Forced switch-off and power states

**Decision.** A TPS3420D (U17) watches the Start/Stop switch with TS on VCC (tTIMER 12.5 s,
10–15 s) and pulls BUCK_ENABLE low through R48 = 1 kΩ while the button stays held; the latch drives
EN through R47 = 10 kΩ. With USB the device restarts on release; on the cell it stays off. The
firmware's 5 s normal switch-off under USB is a deep sleep with POWER_HOLD released, so unplugging
turns the device off.

**Reasons.** EN ≤ 0.84 V at VBUS 5.5 V and VSYS 4.59 V against the 0.97 V minimum falling
threshold, independent of a hung MCU. A true off under USB would remove the VBUS path that keeps a
blank board flashable. **Open:** JLCPCB lists only nine TPS3420DDRYR; allocation needs
confirmation.

## Charge protection supply and STAT pull-ups

**Decision.** U14 (TMP390) runs from VSYS; its output pull-up is R43 = 100 kΩ from VBUS with
R44 = 150 kΩ to GND; R5 (STAT1) is 100 kΩ from VBUS.

**Reasons.** Charging is possible whenever VBUS is present, independent of 3V3; without VBUS, Q4 is
off and no cell current flows through R45. OUTA stays ≤ 3.3 V at VBUS 5.5 V, inside VDD + 0.3 V.

## R40 = 2.55 kΩ

**Decision.** R40 = 2.55 kΩ ±1 % (C95596), not 2.7 kΩ.

**Reasons.** A shorted NTC leaves TS at R40 × ITS = 92.1–101.7 mV: below the 0.105 V hot entry,
so charging stops, and above the 90 mV TS/MR button-press threshold, so the short does not arm
factory mode (BQ25185 §5.5, §6.3.8). The window is R40 > 90 mV / (0.99 × 36.5 µA) = 2.49 kΩ and
R40 < 105 mV / (1.01 × 39.5 µA) = 2.63 kΩ. Cold cutoff with the leaded NXFT15XH103 (Murata R44E-15
table, 27.445 kΩ at 0 °C): 3.17 °C nominal, 0.39–6.04 °C worst case; with RT1: 3.01 °C, 0.20–5.89 °C.
An open NTC reads cold through the TS clamp and stops charging (§6.3.9.1).

## Cell temperature sensing

**Decision.** The default TS sensor is RT2, a leaded Murata NXFT15XH103FA2B050 taped to the rear
face of the cell, its leads hand-soldered to bottom-side wire pads under the housing's NTC wire
channel. RT1 on the board is the alternative; JP4 (3-pad, bridged 1-2) connects exactly one. The
TMP390 U14 sits beside the charger, the warmest area while charging (≈ 0.4 W in the BQ25185), so
its 38 °C trip acts no later than the cell's limit; R41 = 2.49 kΩ (42 °C) is the rework value if
it trips early in a warm room. J3 stays 2-pin. TH1 and R62 are gone.

**Reasons.** Direction review: board sensors do not track a cold replacement pack. Housing round 2
(PR #260, head 2dfea28b) drops the gap pads, so nothing presses on the cell, and adds the NTC wire
channel. **Open:** the cell-to-NTC and charger-to-U14 gradients are not measured; RT2 has no LCSC
stock and is bought separately.

## Patient insulation at H2 to H5

**Decision.** No copper on any layer, planes included, within Ø8.0 mm of the axes of H2, H3, H4 and
H5; all holes NPTH; board_checks.py fails otherwise. H1 keeps the Ø7.4 outer-layer boss keep-out.

**Reasons.** Housing round 2 (PR #260, head 2dfea28b): with Ø8.0 the creepage reaches 8.15 mm against
8.0 mm required. The released rev-B board has inner-layer copper 0.20 mm from the hole walls
(1.55 mm from the axis), found in the housing review. The U1 pads 14 and 27 lie exactly 4.00 mm from
the H4 and H5 axes.

## Power planes and converter layout

**Decision.** In1 solid GND; In2 split into VSYS (u 13–44, v ≥ 20.5) and 3V3 elsewhere; signals on
the outer layers. The TPS63802 has C5 above VIN, L1 beside L1/L2, C6 and C7 below VOUT, with
locked 0.5 mm top copper and 0.3 mm necks at the pins (`converter_copper.py`). VBUS, VSYS, VBAT,
CELL_POSITIVE, 3V3 and the switch nodes form the Supply class at 0.5 mm.

**Reasons.** Nico's power-plane decision and TI SLVSEU9D §12.

## J3, encoders and headphone coupling

**Decision.** J3 is the through-hole B2B-PH-K-S, body below the board, hand-soldered. E1 and E2 move
1.0 mm outwards (wheel centres v 33.5 and 2.5). The coupling stays 2 × 220 µF X5R 1206 per channel
(C23–C26), because a 7.3 × 4.3 mm polymer capacitor finds no free place between J1, S3 and U8;
R56 and R57 are 0 Ω links for a level-limiting resistor.

**Reasons.** Nico: hand soldering of J3 is fine, through-hole preferred; encoders outward; headphones
≥ 32 Ω. Murata's DC-bias curve gives −28 % at the 1.65 V common mode, so 317 µF per channel:
15.7 Hz at 32 Ω, 19.6 Hz at the −20 % tolerance.

## Review round 3 (PR #264 at 64268ff7, Sol re-review and Neon full review, 2026-12-12)

Nico asked the agent to decide on each item; the reasoning is recorded here, the product text lives in
`Product/hardware/design-notes.md` and the release README.

**Second hot limit through TS (Neon H3).** R40 = 0 Ω (was 2.55 kΩ), RT2 = NXFT15XV103FEAB050 (B25/50
3936 K, was the XH part with 3380 K), RT1 = NCP15XV103J03RC (C98099). Reasons: with R40 = 2.55 kΩ the TS hot
trip lay above 100 °C (reproduced: R_NTC ≤ 0.108 to 0.875 kΩ). A 3380 K NTC cannot hold a cold limit above
0 °C and a hot limit below 60 °C (R(0)/R(60) = 9.1 against 10.9 needed). With the XV material: cold 2.0 to
6.4 °C, hot 50.8 to 58.8 °C (256 corners). The shorted-NTC window of the old R40 gives way: a short now reads
as a button press, which stops charging too, and arms factory mode on USB removal (fail-safe). The cold
limit stays above 0 °C as Nico asked. The CE toggle by U14 restarts the safety timer at each release;
the timer then bounds each period between trips, the TS limit bounds the cell temperature. A 1.0 mm
Bergquist TGP 1000VOUS gap pad couples U14 to the cell (assembly item; housing check open).

**D4 = SMF6.0A (Neon H2).** U2's VBUS clamp breaks down from 6.0 V; the SMF12A (13.3 V) left the surge to
U2. The "9 V-capable chargers" statement was wrong (U5 EN reaches 7.9 V at 9 V).

**Reversed pack hot plug with USB (Sol 1).** Bounded with the Jauch data (AWG24, 70 mm; no impedance or
PCM delay given): 16 to 31 A in Q3 and up to 25 V (150 nH) / 37 V (500 nH). No C3 value from 1 to 10 µF
holds both 27 A and 30 V over 40 to 150 nH and 0 to 50 mΩ; the Q3 model also under-predicts the AO3401A's
transfer curve. Decision: no board change for the lot; the pack is plugged with USB unplugged (release
instructions); a polarity-controlled cell path is a follow-up issue.

**Q4/Q7 corners (Sol 2).** Sweep bounded with D7 at maximum VF / minimum and twice-typical leakage, OUTA and
gate leakage, a Q4 subthreshold bound, Q7 gain 20, independent resistor ends. The pack range −2.95 to
−4.28 V holds CE at 4.5 V; R74 = 100 kΩ was tried and loses the inhibit at 55 °C. OUTA reaches −0.31 V at
−20 °C with the worst diode (model temperature law) — recorded as an issue.

**R5 to VSYS, R49 stays on VBUS (Neon H9, Sol 3).** R5 moved by a local job. R49.1 sits between the VBUS
via of R50, the USB D+ pair and CHARGER_STATUS; the router found no VSYS path and no 0402 place on
CHARGER_STATUS inside the VSYS region. STAT2 above 5.0 V stays a bring-up check (#267 open for R49).

**Other values.** R23/R24 = 2.2 kΩ (H11); C29–C32 not placed (H6, contacts 0.55 mA); E1/E2 SMT (stock);
D7 pin 2 open (H18); R78 = 1 kΩ in series with C13 (H10, PG sinks 1 mA), C13 moved to v 30.9; TP27/TP28 on
the coupled headphone nets, joined at C23 and C26 (H4); J1.3 → U9 → R21 → FB4 on the top layer; U16 paste
as TI's RTW0024B example (H8); SW1 LED holes Ø0.75 (H15).

**Converter ground (Neon H5): not reproduced.** The F.Cu ground pour joins pin 8 with C5, C6 and C7 through
a channel at least 0.69 mm wide between the pin rows (measured on the board); no change. C7 cannot join C6
on F.Cu without moving POWER_HOLD past the BOOT via; C6 alone keeps 7.7 µF.

## Order preparation (PR #264 at eb6a3b51, 2026-12-12)

**Smallest order: 5 PCBs, 2 assembled, Standard PCBA.** JLCPCB assembles at least 2 boards and quotes bare
boards from 5. Standard rather than Economic for its solder paste inspection on the 0.4 mm parts. Options the
README did not set are decided in the order guide: green, white silkscreen, production file confirmation,
flying-probe test.

**U17 cannot come from JLCPCB stock.** JLCPCB holds 5 TPS3420DDRYR with a minimum purchase of 16; the guide
consigns 10 bought at DigiKey (2,644 in stock).

**U14 filler and display mounting from the housing round (PR #261, head 519213c8).** Thermal gel Parker
Chomerics THERM-A-GAP GEL 35VT instead of the Bergquist pad; display screws Misumi CBSTSE2-6 (NBK SETS-M2-6 as
alternative); display wires 23.0 ± 0.3 mm, display mounted on the board before the housing. J4 pad k goes to
module pin 9 − k, checked against design.py's J4 nets and the Waveshare schematic.

**Microphone line simulation** now takes R77 for the word select, ±5 % on R76/R77 and a 2–5 pF receiver:
peak 1.94 V against 1.98 V (Sol's minor finding at 64268ff7).
