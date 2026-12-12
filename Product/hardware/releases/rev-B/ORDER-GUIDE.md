# Main board revision B: ordering at JLCPCB, step by step

This guide follows JLCPCB's order form from the Gerber upload to the payment. Each step names the file of
this folder to use and every option to set. The order options come from [README.md](README.md); where the
form asks something the README did not decide, the decision and its reason are given here and in the
README. Stock figures are from 2026-12-12 (JLCPCB parts API and LCSC product data).

## The smallest order

**5 bare boards, 2 of them assembled.** JLCPCB assembles at least 2 boards ("The minimum order quantity is 2
boards", JLCPCB, *PCB Prototype Assembly Service*, https://jlcpcb.com/solutions/pcb-prototype-assembly,
accessed 2026-12-12; the same page and *PCB Assembly Capabilities*,
https://jlcpcb.com/capabilities/pcb-assembly-capabilities, give the PCBA quantity as 2–80,000 for Standard
PCBA). The bare boards are quoted from 5 pieces: JLCPCB prices every rigid board per 5 pieces and its quote
starts at 5 (JLCPCB home page and quote form, https://jlcpcb.com, accessed 2026-12-12). One assembled board
cannot be ordered. The second assembled board is a spare; the three bare boards remain for rework practice
and measurements.

## Before the order

Do these first; the order waits for them.

### 1. U17 from outside JLCPCB's stock

U17, TPS3420DDRYR (LCSC C1848416), is the forced switch-off and must be fitted. On 2026-12-12 JLCPCB held 5,
LCSC 0, and JLCPCB's minimum purchase for this part is 16 (`minPurchaseNum` of the parts API), more than its
stock: the BOM step cannot buy it from stock. Two ways:

- **Consign it (preferred).** Buy 10 TPS3420DDRYR, cut tape (DigiKey: 2,644 in stock on 2026-12-12, 1.50 €
  each, 1.091 € from 10, https://www.digikey.de/en/products/detail/texas-instruments/TPS3420DDRYR/4134658).
  In JLCPCB's Parts Manager, register them as consigned parts for C1848416 and ship them to JLCPCB before the
  order; 2 boards need 2, and the rest covers placement loss. Wait until JLCPCB shows them in your parts
  library.
- **Global sourcing.** If the BOM step offers C1848416 through JLCPCB's global sourcing, accept at least 4
  pieces there.

Do not accept a substitute: TPS3421 and TPS3422 have a 0.7 × VCC input threshold and a fixed 400 ms pulse
and do not work in this circuit.

### 2. Parts bought separately

Order the parts of README "Parts JLCPCB does not place" and of "Before the order" (sources in
`Product/production/ordering-list.md`): SW1 TL1240RQ, J3 B2B-PH-K-S(LF)(SN), RT2 TDK B57861S0103F040, U14
TMP390A2DRLR, the display module and wire, the display screws and the thermal gel. J3, RT2 and U14 are LCSC
parts (C131337, C209896, C5219772: 102,840, 10,607 and 33,591 at LCSC on 2026-12-12); order them in the
same LCSC basket as any other LCSC part, or through JLCPCB's parts shop to your parts library, which ships
them with the boards.

### 3. Written confirmations from JLCPCB

Ask JLCPCB support (chat or ticket, with the Gerber zip attached) before paying, with this text:

> Before I order a 6-layer PCBA (DigitalStethoscope main board, 114.3 × 36.0 mm, ENIG, Epoxy Filled & Capped
> vias), please confirm in writing:
> 1. U3 (BQ25185, WSON-10, 0.4 mm pitch) and U15 (SN74AXC4T774, UQFN-16, 0.4 mm pitch) have 0.20 mm wide
>    copper lands, below the 0.25 mm in your published capabilities. Will you build and assemble them as
>    drawn, without changing the lands?
> 2. U10 (TDK T5848 microphone) has a 0.60 mm non-plated hole under its sound port, a copper ring around it
>    and four arc-shaped paste openings on that ring in the top paste layer. Will you cut the stencil apertures
>    exactly as in the paste Gerber, without adding paste over the hole, with a 0.12 mm stencil?
> 3. The vias in the exposed pads of U3 and U7 (0.30 mm hole) are filled with epoxy and capped (plated over),
>    so that no solder flows into them. Is that what "Epoxy Filled & Capped" gives for every via of the board?
> 4. Please add the 5 mm process rails on the two long edges only. The short edges must stay free: the
>    ESP32 module overhangs one of them by 6 mm, and the USB-C receptacle sits at the other.

**Go:** a "yes" to 1 to 4, without conditions. **Stop and ask again:** any answer that changes a land, an
aperture or the via process, offers "plugged" or "tented" vias instead of filled and capped, or puts a rail on
a short edge.

## Step 1: Upload the Gerber

Upload **`DigitalStethoscope-revB-gerber.zip`** in the quote form ("Add Gerber file"). The form reads the
board from it: it must show 6 layers and 114.3 × 36 mm. Use the zip as it is; do not upload the `gerber/`
folder or the `altium-outputs/` files.

## Step 2: PCB options

| Form option | Select | Source or reason |
|---|---|---|
| Base material | FR-4 | README |
| Layers | 6 | README; read from the Gerber |
| Dimensions | 114.3 × 36 mm | README; read from the Gerber |
| PCB qty | 5 | the smallest order (above) |
| Product type | Industrial/Consumer electronics | JLCPCB's standard type; the prototype lot needs no other |
| Different design | 1 | one design |
| Delivery format | Single PCB | README "Panel": a single board; JLCPCB adds the assembly rails |
| PCB thickness | 1.6 mm | README; the housing assumes 1.6 ± 0.16 mm |
| PCB color | Green | not set by the design: the board sits inside the housing, so the colour has no function; green is JLCPCB's standard and adds no cost or time |
| Silkscreen | White | the standard on green |
| Material type | FR4 TG155 | README |
| Surface finish | ENIG, 1 µ" gold | README: flat pads for the 0.4 mm parts and the microphone land |
| Outer copper weight | 1 oz | README |
| Inner copper weight | 0.5 oz | README |
| Specify stackup / impedance control | No requirement (JLCPCB's default 6-layer stack-up) | README: no line needs a controlled impedance; a named stack-up costs $100.27 |
| Via covering | Epoxy Filled & Capped | README: required for the vias in the exposed pads of U3 and U7 |
| Min via hole size / diameter | 0.3 mm hole (the option with 0.3 mm) | README: all 557 vias have a 0.30 mm hole and a 0.6 mm pad |
| Board outline tolerance | ±0.2 mm (regular) | README |
| Confirm production file | Yes | not set by the README before; JLCPCB shows its production data for approval before building, so a single order cannot go wrong unseen |
| Mark on PCB | Remove Mark | README: the board has no field for an order number |
| Electrical test | Flying probe, fully tested | JLCPCB's standard; every net is tested |
| Gold fingers, castellated holes, edge plating, press-fit holes | No | the board has none |
| Build time | standard (7–8 days) | README: a faster build costs from $132 and gains nothing here |

Any further option on the form that this table does not name: keep JLCPCB's default. None of them changes
copper, holes or finish; note in the order remark which ones the form showed.

## Step 3: PCB assembly options

Switch on **PCB Assembly** under the PCB options.

| Form option | Select | Source or reason |
|---|---|---|
| PCBA type | Standard | Economic PCBA would also take this board (6 layers, 1.6 mm, single side, 0402 and 0.4 mm pitch are inside its limits), but only Standard PCBA inspects the solder paste (SPI) (*PCB Assembly Capabilities*, accessed 2026-12-12). With 0.4 mm pitch parts, 0.20 mm lands and the microphone's seal ring, the paste check is worth the higher fees on the one order there is. |
| Assembly side | Top side | README: U14, the only bottom part, is soldered by hand |
| PCBA qty | 2 | the smallest order |
| Tooling holes | Added by JLCPCB | README: on the rails |
| Edge rails | added by JLCPCB, on the two long edges | Standard PCBA needs 70 × 70 mm and JLCPCB adds 5 mm rails on two sides of a smaller board (JLCPCB, *Common PCBA After-Sales Issues & FAQs*, https://jlcpcb.com/help/article/common-pcba-after-sales-issues-and-faq, accessed 2026-12-12); confirmation 4 above fixes the edges |
| Confirm parts placement | Yes | README: the placement preview is checked (step 6) |

Fees for this order from JLCPCB's public price table (*PCB Prototype Assembly Service*, accessed 2026-12-12):
Standard setup $25.56, stencil $8.21, $0.0016 per solder joint (2 boards × 524 joints ≈ $1.68), and $1.53 per
extended part line for loading its feeder (33 lines ≈ $50.49). The parts themselves come on top, and the bare
boards: $52.80 for 5 with ENIG in the quote of 2026-12-04 (README).

## Step 4: BOM and placement files

- BOM: **`DigitalStethoscope-revB-BOM-JLCPCB.csv`** (70 lines).
- Placement (CPL): **`DigitalStethoscope-revB-CPL-JLCPCB.csv`** (156 parts, top side, coordinates from the
  lower left corner of the outline, rotations in JLCPCB's own convention).

Do not use the Altium BOM or pick-and-place; the two CSV files are the order set.

## Step 5: Parts matching

The matching screen must show **62 lines matched to their LCSC numbers**: 29 Basic and 33 Extended parts,
5 of the Extended ones in JLCPCB's preferred list (C25762 R3, C25130 R4, C37704 D3/D5–D8, C25118 R76/R77,
C85364 U11/U12). Eight lines carry no LCSC number and are not placed:

| Line | Why | Later |
|---|---|---|
| SW1 TL1240RQ | not in JLCPCB's library | soldered by hand (README "After assembly") |
| J3 B2B-PH-K-S(LF)(SN) | through-hole body on the bottom side | soldered by hand from the top |
| RT2 B57861S0103F040 | leaded NTC on the cell | soldered by hand to its wire pads |
| U14 TMP390A2DRLR | the only bottom-side SMT part | soldered by hand on the bottom side |
| C29, C30, C31, C32 | footprints only ("DO NOT PLACE") | stay empty |

Set these eight to "do not place" where the screen asks. Check on the screen:

- **U17 (C1848416)** shows the consigned parts or the global-sourcing quantity of step "Before the order";
  it must not show "out of stock" or "not placed".
- The lines with little stock still have enough for 2 boards plus loss: RT1 C98099 (223), U7 C179677 (558),
  J1 C20182907 (839), U10 C20344623 (1,116), L1 C703140 (1,148), J2 C5184243 (1,335; minimum purchase 8),
  SW2 C2799350 (1,612), U2 C2969755 (1,701). FB3/FB4 C76886 (6,478) has a minimum purchase of 1,962; the
  parts cost about $12 and the rest stays in the parts library.
- No line is matched to another part number than the BOM names; if the screen proposes a replacement, refuse
  it.

The stock of every line on 2026-12-12 is listed under "Stock on 2026-12-12" below.

## Step 6: Placement preview

JLCPCB places by the zero orientation of LCSC's footprints, which the CPL uses, so no rotation should need
correction. In the preview, compare each part below with the assembly drawing
**`DigitalStethoscope-revB-assembly-top.pdf`** (board coordinates u, v from the lower left corner, top view):

| Designator | Check |
|---|---|
| U1 ESP32-S3 module | antenna end overhangs the front edge (u = 114.3); pin 1 at (112.80, 26.75) |
| U2 USBLC6-2SC6Y | pin 1 at (9.25, 24.45); a part turned by 180° swaps VBUS and GND |
| U3 BQ25185 | pin 1 at (15.70, 26.55) |
| U4 MAX17048 | pin 1 at (11.65, 17.66) |
| U5 TPS63802 | pin 1 at (29.17, 29.50) |
| U6 TLV75518 | pin 1 at (47.35, 2.76) |
| U7 TLV320DAC3100 | pin 1 at (46.30, 14.43) |
| U10 T5848 microphone | sound port over the 0.6 mm hole at (67.30, 18.00); pin 1 at (65.23, 17.10) |
| U11, U12 SRV05-4 | pin 1 at (89.45, 19.35) and (50.72, 24.19) |
| U15 SN74AXC4T774 | pin 1 at (69.90, 22.72) |
| U16 TCA6416A | pin 1 at (54.94, 19.79) |
| U17 TPS3420 | pin 1 at (40.48, 22.92) |
| U20 TPS7A2018 | LCSC's TSOT-23-5 footprint, pins 1 to 3 on the north side, pin 1 at (62.95, 15.15) |
| U8, U9, U13, U18, U19 TPD1E10B06 | pin 1 (the protected line) at (13.45, 1.21), (7.10, 12.80), (82.50, 21.60), (7.47, 29.03), (10.51, 19.98) |
| Q1, Q3 AO3401A; Q2, Q4, Q6 AO3400A | pin 1 (gate) at (42.82, 27.16), (9.83, 14.03), (25.68, 23.00), (54.70, 12.33), (21.01, 25.02) |
| Q7 MMBT3904 | pin 1 (base) at (36.00, 9.45) |
| D1 LTST-C19HE1WT | pin 1 (red) at (9.85, 18.83) |
| D2 LTST-S270KGKT | side-view lens towards the rear edge (u = 0); pin 1 at (2.12, 14.10) |
| D3, D5, D6, D7, D8 BAT54C | common cathode (pin 3) away from pin 1; pin 1 at (38.41, 25.75), (19.01, 5.69), (24.24, 31.05), (54.00, 9.84), (18.34, 31.35) |
| D4 SMF6.0A | cathode band at pin 1, (8.65, 30.00), the VBUS side |
| J1 audio jack | opening at the rear edge (u = 0), as in the assembly drawing; pin 1 at (3.40, 3.30) |
| J2 USB-C | opening at the rear edge (u = 0) |
| SW2 slide switch | terminal 1 towards the rear edge, at (18.30, 15.25) |
| E1, E2 encoders | shaft centres on the wheel axes, E2 turned by 180° against E1 |

Approve the preview only when every line agrees. Otherwise ask JLCPCB to correct the part, naming the pin-1
position of this table.

## Step 7: Order remark and payment

Paste into the order remark:

> 6-layer PCBA, top side only. Please keep the 5 mm process rails on the two long edges only (confirmed by
> support on [date]). Parts SW1, J3, RT2, U14 and C29–C32 are deliberately not placed. U17 (C1848416) comes
> from my consigned parts. Please do not change lands, paste apertures or the via process (Epoxy Filled &
> Capped) without asking.

Then pay. Keep the confirmations of step "Before the order" with the order.

## After the order: questions from JLCPCB's engineers

JLCPCB's engineers check the files and may hold the order with a question. Answer these:

| Question | Answer |
|---|---|
| Pads of U3 or U15 are narrower than 0.25 mm / spacing below the standard | Build as designed; confirmed by support before the order (quote the reply). |
| Vias in or beside the pads of U3 and U7 | Keep them; Epoxy Filled & Capped as ordered. |
| The 0.6 mm hole at U10 is non-plated inside a copper ring / no paste over it | Correct: non-plated, ring and paste arcs as drawn. |
| The board is smaller than 70 × 70 mm, rails are needed | Yes, 5 mm rails on the two long edges only. |
| Parts not placed (SW1, J3, RT2, U14, C29–C32) | Correct; they stay unplaced. |
| U17 shortage, substitute proposed | No substitute; use the consigned TPS3420DDRYR. |
| Polarity or rotation of a part | Compare with step 6 and the assembly drawing; give the pin-1 position. |
| Silkscreen over pads or too small | Clip it where needed; the silkscreen has no function. |
| Copper close to the board edge | 0.3 mm copper to edge is intended. |
| Impedance or stack-up | No requirement; JLCPCB's default 6-layer stack-up. |
| Plated slots of J2 | Plated as drawn. |

Answer anything else that would change copper, holes, paste or a part with "stop, please wait", and settle
it before the build continues.

## What arrives and the first checks

The order delivers the two assembled boards on their rails; the three boards that are not assembled come with them as bare boards (check in the cart that the order reads 5 PCBs, 2 assembled). Before any hand
soldering:

1. Count the boards and compare each assembled board with the assembly drawing: every part of the CPL
   placed, no part on C29–C32, SW1, J3, RT2 or U14.
2. Look at U3, U15, U16, U17 and U10 under magnification for bridges and lifted pins; the microphone port
   hole must be free of solder and flux.
3. Measure with the board unpowered: VBUS (TP1), VSYS (TP2), VBAT (TP3) and 3V3 (TP5) against GND (TP29)
   must not read a short.
4. First power from USB only, without the cell: README "Bring-up", step 2 (VBUS, VSYS, 3V3).

Then follow README "After assembly" for the hand-soldered parts and README "Bring-up" for the board.

## Stock on 2026-12-12

JLCPCB parts API and LCSC product data, 2026-12-12. "Need" is for 2 boards.

| LCSC | Part | Designators | Need | Library | JLCPCB | LCSC |
|---|---|---|---|---|---|---|
| C5184243 | USB4105-GF-A-120 | J2 | 2 | Extended | 1,335 | 532 |
| C25905 | 0402WGF5101TCE | R1, R2 | 4 | Basic | 9,970,146 | 6,869,400 |
| C48260 | TPD1E10B06DPYR | U8, U9, U13, U18, U19 | 10 | Extended | 15,733 | 15,760 |
| C2969755 | USBLC6-2SC6Y | U2 | 2 | Extended | 1,701 | 1,700 |
| C123790 | SMF6.0A | D4 | 2 | Extended | 65,450 | 65,440 |
| C19725033 | BQ25185DLHR | U3 | 2 | Extended | 5,591 | 5,367 |
| C52923 | CL05A105KA5NQNC | C1, C9, C10, C13, C28, C41 | 12 | Basic | 12,324,082 | 3,730,200 |
| C15850 | CL21A106KAYNNNE | C2, C3 | 4 | Basic | 8,974,952 | 1,805,680 |
| C25762 | 0402WGF1802TCE | R3 | 2 | Extended (preferred) | 435,216 | 259,000 |
| C25130 | 0402WGF6800TCE | R4 | 2 | Extended (preferred) | 723,463 | 519,200 |
| C25741 | 0402WGF1003TCE | R5, R11, R12, R19, R45, R49, R65, R66, R67 | 18 | Basic | 14,366,269 | 6,504,400 |
| C98099 | NCP15XV103J03RC | RT1 | 2 | Extended | 223 | 200 |
| C209896 | B57861S0103F040 | RT2 (by hand) | 2 | Extended | 10,607 | 10,607 |
| C17168 | 0402WGF0000TCE | R17, R40, R63, R64, R71 | 10 | Basic | 14,886,227 | 6,828,700 |
| C5219772 | TMP390A2DRLR | U14 (by hand) | 2 | Extended | 33,591 | 33,591 |
| C270633 | 0402WGF1871TCE | R41 | 2 | Extended | 42,404 | 42,200 |
| C26989 | 0402WGF9092TCE | R42 | 2 | Extended | 371,319 | 361,100 |
| C1525 | CL05B104KO5NNNC | C4, C12, C14, C16, C18, C20, C22, C27, C35–C39, C42, C43 | 30 | Basic | 35,973,724 | 5,484,000 |
| C25764 | 0402WGF2003TCE | R43, R44 | 4 | Basic | 2,675,251 | 1,787,200 |
| C20917 | AO3400A | Q2, Q4, Q6 | 6 | Basic | 1,418,435 | 851,995 |
| C11702 | 0402WGF1001TCE | R6, R48, R78 | 6 | Basic | 23,854,954 | 11,708,800 |
| C25744 | 0402WGF1002TCE | 20 resistors (BOM) | 40 | Basic | 34,472,586 | 12,499,100 |
| C25756 | 0402WGF1502TCE | R38, R51 | 4 | Basic | 1,527,308 | 735,100 |
| C125113 | LTST-S270KGKT | D2 | 2 | Extended | 44,430 | 44,420 |
| C131337 | B2B-PH-K-S(LF)(SN) | J3 (by hand) | 2 | Extended | 216,799 | 102,840 |
| C15127 | AO3401A | Q1, Q3 | 4 | Basic | 1,085,221 | 584,290 |
| C20526 | MMBT3904 | Q7 | 2 | Basic | 3,500,690 | 3,030,200 |
| C25900 | 0402WGF4701TCE | R75 | 2 | Basic | 11,877,773 | 3,830,600 |
| C25792 | 0402WGF4702TCE | R73 | 2 | Basic | 4,330,272 | 2,345,600 |
| C25794 | 0402WGF5102TCE | R74 | 2 | Basic | 1,343,728 | 666,800 |
| C37704 | BAT54C,215 | D3, D5, D6, D7, D8 | 10 | Extended (preferred) | 387,481 | 344,700 |
| C2682616 | MAX17048G+T10 | U4 | 2 | Extended | 43,000 | 43,525 |
| C2845237 | TPS63802DLAR | U5 | 2 | Extended | 28,178 | 28,288 |
| C59461 | CL10A226MQ8NRNC | C5, C6, C7, C11 | 8 | Basic | 3,927,814 | 977,100 |
| C703140 | DFE252012F-R47M=P2 | L1 | 2 | Extended | 1,148 | 1,145 |
| C64042 | 0402WGF5113TCE | R8 | 2 | Extended | 171,838 | 156,000 |
| C4147 | 0402WGF9102TCE | R9 | 2 | Extended | 264,074 | 230,300 |
| C1848416 | TPS3420DDRYR | U17 | 2 | Extended | 5 (minimum purchase 16) | 0 |
| C25076 | 0402WGF1000TCE | R29, R30, R39 | 6 | Basic | 7,314,713 | 2,481,500 |
| C45783 | CL21A226MAQNNNE | C8 | 2 | Basic | 4,208,038 | 466,220 |
| C14709 | BLM18PG121SN1D | FB1, FB2 | 4 | Basic | 3,188,628 | 2,599,050 |
| C2877863 | TLV75518PDBVR | U6 | 2 | Extended | 13,856 | 13,815 |
| C2913202 | ESP32-S3-WROOM-1-N16R8 | U1 | 2 | Extended | 31,967 | 26,665 |
| C32346 | Q13FC13500004 | Y1 | 2 | Basic | 569,672 | 429,600 |
| C1549 | 0402CG180J500NT | C33, C34 | 4 | Basic | 615,132 | 52,200 |
| C318884 | TS-1187A-B-A-B | S3, S4 | 4 | Basic | 383,006 | 101,820 |
| C25092 | 0402WGF220JTCE | R15, R16 | 4 | Basic | 8,355,157 | 3,992,400 |
| C25105 | 0402WGF330JTCE | R60, R61, R68, R69, R70, R72 | 12 | Basic | 4,933,053 | 1,967,200 |
| C179677 | TLV320DAC3100IRHBR | U7 | 2 | Extended | 558 | 558 |
| C19702 | CL10A106KP8NNNC | C15, C17, C19, C21, C40 | 10 | Basic | 10,282,358 | 1,159,480 |
| C412252 | GRM31CR60J227ME11L | C23, C24, C25, C26 | 8 | Extended | 19,349 | 16,550 |
| C76886 | BLM15AX601SN1D | FB3, FB4 | 4 | Extended (minimum purchase 1,962) | 6,478 | 6,400 |
| C25890 | 0402WGF3301TCE | R20 | 2 | Basic | 1,449,376 | 524,800 |
| C20182907 | SJ-3524-SMT-TR | J1 | 2 | Extended | 839 | 696 |
| C25879 | 0402WGF2201TCE | R23, R24 | 4 | Basic | 3,032,591 | 1,284,000 |
| C20344623 | MMICT5848-00-012 | U10 | 2 | Extended | 1,116 | 791 |
| C963430 | TPS7A2018PDBVR | U20 | 2 | Extended | 34,642 | 34,640 |
| C1849454 | SN74AXC4T774RSVR | U15 | 2 | Extended | 15,775 | 15,773 |
| C25118 | 0402WGF470JTCE | R76, R77 | 4 | Extended (preferred) | 947,425 | 428,300 |
| C25104 | 0402WGF3300TCE | R26, R28 | 4 | Basic | 2,425,322 | 1,503,200 |
| C458749 | LTST-C19HE1WT | D1 | 2 | Extended | 50,979 | 50,970 |
| C2799350 | JS203011SCQN | SW2 | 2 | Extended | 1,612 | 1,156 |
| C85364 | SRV05-4-P-T7 | U11, U12 | 4 | Extended (preferred) | 71,476 | 58,290 |
| C116648 | EC05E1220401 | E1, E2 | 4 | Extended | 7,468 | 7,468 |
| C15195 | CL05B103KB5NNNC | C29–C32 (not placed) | 0 | Basic | 5,227,033 | 513,600 |
| C182336 | TCA6416ARTWR | U16 | 2 | Extended | 24,607 | 24,607 |

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
