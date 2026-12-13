# Main board revision B: ordering at JLCPCB, step by step

This guide leads from the preparation to the payment of JLCPCB's order form. Each step names the file of this
folder to use and every option to set. The order options come from [README.md](README.md); where the form asks
something the README did not decide, the decision and its reason are given here and in the README.

## How to read this guide

The statements of this guide are of three kinds:

- **JLCPCB's public pages:** minimum quantities, the PCBA types and their limits, fees, process rails, and the
  rules of pre-order, global sourcing and consignment. Each names its page with the URL; all were read on
  2026-12-12. Prices can change.
- **Stock and minimum purchase** of a part: JLCPCB's public parts data and LCSC's product data on 2026-12-12.
  Check them again on the day of the order.
- **The screens:** the order form, Parts Manager, and the BOM, matching and placement screens are described from
  outside, from JLCPCB's public pages and the files of this folder, without a logged-in view. Names of options and
  buttons, their order and their defaults may read differently. Where a label differs, select the option with the
  value of the "Select" column; where that value is not offered, stop and ask JLCPCB support.

Whatever the form shows, the five written confirmations under "Before the order" decide: no payment without a
"yes" to all five.

## The smallest order

**5 bare boards, 2 of them assembled.** JLCPCB assembles at least 2 boards ("The minimum order quantity is 2
boards", JLCPCB, *PCB Prototype Assembly Service*, https://jlcpcb.com/solutions/pcb-prototype-assembly; the same
page and *PCB Assembly Capabilities*, https://jlcpcb.com/capabilities/pcb-assembly-capabilities, give the PCBA
quantity as 2–80,000 for Standard PCBA). The bare boards are quoted from 5 pieces: JLCPCB prices every rigid
board per 5 pieces and its quote starts at 5 (JLCPCB home page and quote form, https://jlcpcb.com). One assembled
board cannot be ordered. The first device is built from one assembled board; the second is a spare, and the three
bare boards remain for soldering practice and measurements.

## Step 0: U17 first

U17, TPS3420DDRYR (LCSC C1848416), is the forced switch-off: when Start/Stop is held for 10 to 15 s, it pulls the
converter's enable low, so a hung firmware cannot keep the device on. It must be fitted. JLCPCB cannot place it
from its stock: on 2026-12-12 JLCPCB held 5, LCSC 0, and JLCPCB's minimum purchase for C1848416 is 16 (parts data,
`minPurchaseNum`), more than the stock. U17's route decides when the board order can be placed, so it comes first.

### Route 1, recommended: U17 into your JLCPCB parts library before the board order

Try 1a, then 1b, then 1c, and take U17 from one of them only: for the same part, global-sourced and consigned
stock cannot be used together with pre-ordered and JLCPCB stock (JLCPCB, *Consignment Part Terms & Conditions*,
https://jlcpcb.com/help/article/consignment-part-terms-conditions).

**1a. Pre-order C1848416 from JLCPCB.** JLCPCB's parts pre-order buys a part into your library for your
assemblies (JLCPCB, *What is JLCPCB Parts Pre-order Service?*,
https://jlcpcb.com/help/article/what-is-jlcpcb-parts-pre-order-service). When the stock does not cover the
quantity, the part's page offers "Request a Quote" under "Pre-order"; JLCPCB sends the quote within 2 to 3
business days with price and lead time, and the quote can be paid only until it expires (JLCPCB, *How to Get a
Free Parts Quote*, https://jlcpcb.com/help/article/how-to-request-a-quote). The pre-order page says in-stock
Extended parts need no minimum quantity, but for C1848416 the parts data gives a pre-order minimum of 16
(`preMinPurchaseNum`), so ask for 16. A pre-order cannot be cancelled once its quotation is finished, and the minimum and attrition
quantities apply (JLCPCB, *Pre-Ordering Parts Terms & Conditions*,
https://jlcpcb.com/help/article/pre-ordering-parts-terms-conditions). Whether the page of C1848416 shows the
button can only be seen after login.

- Cost: 16 × $0.7087 = $11.34 at LCSC's unit price (LCSC product data for C1848416, 2026-12-12); JLCPCB's quote
  decides.
- Waiting time: 2 to 3 business days for the quote, then the lead time it states.
- The pre-ordered parts keep the number C1848416, so the BOM line matches them without a manual step.

**1b. Global sourcing of TPS3420DDRYR.** If 1a is not offered or its quote is not acceptable: in Parts Manager,
"Order Parts", "Global Sourcing Parts", search the manufacturer part number **TPS3420DDRYR** and order 10 pieces
(2 placed, the rest covers attrition and stays in the library). The quote list shows the supplier's stock and lead
time for the part (JLCPCB, *Global Sourcing Parts*, https://jlcpcb.com/features/global-sourcing-parts).

- Cost: the parts at the quoted price, no shipping charge; import duty of 3 to 30 % and a handling fee for loose
  parts may apply (*Global Sourcing Parts*).
- Waiting time: the review takes 1 to 3 business days after payment, the purchase 9 to 15 business days (JLCPCB's
  help article *How to use JLCPCB Global Sourcing Parts Service*,
  https://support.jlcpcb.com/article/192-how-to-use-jlcpcb-global-sourcing-parts-service, gives 9 to 20): 10 to 23
  business days, 2 to 5 weeks.
- The parts are for assembly at JLCPCB only and are not shipped to you (help article above). A part that fails
  the review is cancelled and refunded; then go on with 1c.

**1c. Consign TPS3420DDRYR from DigiKey.** If neither 1a nor 1b offers the part:

JLCPCB approves an overseas shipment and takes its fees before the parts are sent (JLCPCB, *How to Consign
Parts to JLCPCB*, https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb). So the parts come to you
first and go on to Hong Kong only after the approval:

1. Buy 10 TPS3420DDRYR, cut tape, at DigiKey for delivery to you: 2,644 in stock on 2026-12-12, €1.091 each from
   10, so €10.91 (DigiKey, https://www.digikey.de/en/products/detail/texas-instruments/TPS3420DDRYR/4134658).
   Keep the invoice.
2. In JLCPCB's consignment form, choose "Outside Mainland China"; it shows the address of JLCPCB's Hong Kong
   warehouse. Enter for the part: unit selling price from the invoice, manufacturer Texas Instruments,
   description, application, country of origin and country of diffusion (both required for an IC), unit weight
   and HS code; attach the invoice as the price record and accept JLCPCB's components sale and purchase agreement.
3. JLCPCB reviews the declared price within 2 business days; then the shipment reads "Awaiting Payment". Pay the
   handling fee, 2 % of the declared value and at least USD 10 per shipment, not refundable, and the import duty
   at JLCPCB's rate with the import VAT of 13 % as a deposit, refunded after the parts are used.
4. Only when the shipment reads "Awaiting shipment", send the parts to the Hong Kong address and enter the tracking
   number. JLCPCB counts them at the warehouse and settles a difference by refund or supplement.
5. Loose parts cost USD 0.142 each as separate components (JLCPCB, *Consignment Part Terms & Conditions*), $1.42
   for 10; whether JLCPCB handles a cut-tape strip of 10 as loose parts, ask before sending. Storage is free for
   3 years.
6. Waiting time: the delivery to you, the price review of up to 2 business days, the payment, the parcel to Hong
   Kong and the count at the warehouse. JLCPCB's pages give no total.

**When to order the board.** Each way ends in your parts library in Parts Manager. "Sourced parts must reach our
warehouse and enter your library before the SMT order can pick them up" (*Global Sourcing Parts*). Before you buy or
forward parts for 1b or 1c, have JLCPCB confirm in writing the package it accepts (a cut-tape strip or loose parts),
its loss allowance for U17 and the quantity it needs for 2 boards. Place the board order only when the library lists
that quantity available, and pay for the boards only when the quote allocates it to U17: 2 placed pieces plus
JLCPCB's loss allowance, not only 2 pieces in the library. While the parts are under review, being purchased or on
their way, wait.

**Matching rule.** Every BOM line is matched to the LCSC number the BOM names, with one exception: U17 is matched to
the item of your library whose manufacturer part number is exactly **TPS3420DDRYR** (Texas Instruments). After 1a
that item is C1848416 itself; after 1b or 1c it is matched by hand. Any other part number is refused, TPS3421 and
TPS3422 included: their push-button inputs read high, the released state, only above 0.7 × VCC, and they give
a fixed 400 ms pulse, so they do not work in this circuit (Texas Instruments, *TPS342x Low-Power, Push-Button Controllers With Configurable Delay*,
SBVS211B, April 2015, https://www.ti.com/lit/ds/symlink/tps3420.pdf).

### Route 2, fallback: U17 not placed, soldered by hand

Take it only when route 1 has not put U17 into the library by the time the board must be ordered.

- **Order:** in Step 5, set U17 to "do not place"; C36 beside it is still placed. The matching screen then shows
  60 matched lines (29 Basic, 31 Extended) and ten lines not placed (SW1, J3, RT2, U14, U17, R3 and C29 to C32),
  and JLCPCB places 156 parts per board with 520 SMD pads. Buy 6 TPS3420DDRYR at DigiKey for delivery to you
  (€1.50 each, €9.00; page above); the four spares cover parts lost in placing. U17's Extended feeder fee of
  $1.53 drops out of the assembly price.
- **How hard it is:** U17 is a SON-6 (DRY) of 1.45 × 1.00 mm with 0.5 mm pitch and no leads; its six pads, about
  0.30 × 0.52 mm, lie under the body. An iron alone does not reach the joints; they need hot air, and after
  soldering only their outer edges can be seen. It is work for someone who has reworked leadless parts of this
  size with hot air. Practise first on the U17 lands of one of the three bare boards.
- **Tools:** hot-air rework station with a small nozzle, fine tweezers, no-clean flux gel, solder paste or thin
  solder wire, a stereo microscope or a loupe of 10× to 20×, a multimeter, and isopropyl alcohol with a brush.
- **Method:**
  1. Flux the six lands and tin each thinly with the iron, or apply a thin even layer of paste, so that all six
     carry the same small amount of solder.
  2. Flux again and place U17 with pin 1 at (40.48, 22.92) as in Step 6 and the assembly drawing; check its
     position under the microscope.
  3. Heat from above with hot air at low flow until the solder melts and the part pulls itself onto its lands;
     stop as soon as it settles. Let it cool untouched.
  4. Remove the flux with isopropyl alcohol and the brush, away from the microphone port of U10 (README "After
     assembly").
- **Inspection** at 10× to 20×: the part sits square on its lands with pin 1 in place; every pad shows solder at
  its outer edge; no solder joins two pads or runs along the body; no solder balls. Joints under the body cannot
  be seen; the electrical checks decide.
- **Electrical check, unpowered:** against GND (TP29), VSYS (TP2), POWER_KILL (TP38) and the Start/Stop node
  (TP42) must not read a short. A short at TP2 is a bridge between TS and PB2 (pins 5 and 6), at TP38 between RST
  and GND (pins 1 and 2), at TP42 between PB1 and GND (pins 2 and 3).
- **Electrical check, powered, before the housing is closed:** the forced switch-off, README "Bring-up", item 12.
  It applies to every board, and here it proves the hand-soldered part.

### Which route

For an order placed once, route 1. JLCPCB then places U17 with the board's other leadless parts and checks the
paste (Standard PCBA, Step 3), so the board's smallest joint does not depend on a first hand rework on one of only
two assembled boards. Its cost is the waiting time before the board order; 1a is the cheapest and needs no manual
match. Route 2 lets the board order go at once and suits someone practised with hot air on leadless parts.

## Before the order

### Parts you buy yourself

JLCPCB does not place these parts, and they do not come with the boards: parts stored at JLCPCB are only for its
assembly orders (*What is JLCPCB Parts Pre-order Service?*, above).
Buy them from LCSC or a distributor that delivers to you; `Product/production/ordering-list.md` names the sources.
The quantities are for this order: two assembled boards and spares.

| Designator | Part | Quantity | Reason for the quantity |
|---|---|---|---|
| SW1 | E-Switch TL1240RQ | 3 | 2 boards, 1 spare |
| J3 | JST B2B-PH-K-S(LF)(SN) | 4 | 2 boards, 2 spares; where a shop sells only larger packs, buy the pack |
| RT2 | TDK B57861S0103F040 | 4 | 2 boards, 2 spares for a lead damaged while taping or soldering |
| U14 | TI TMP390A2DRLR | 6 | 2 boards, 4 spares: a SOT-563 soldered by hand on the bottom side |
| Cell cutoff in RT2's lead | Sensata Airpax 67L040 (second source Airpax 66L040) | 10 | the part check accepts an opening at a reading of 35.0 to 39.3 °C and a reset at 27.7 °C or above: the model of README, "Charge cut-off at the cell", Verification 1, estimates 34 to 43 % of the parts, or 15 to 18 % if the resets spread evenly over Sensata's bounds. Each device that charges needs its own accepted cutoff. At the model's ends of 15 % and 43 %, ten parts give at least one accepted part with an estimated 80.3 to 99.6 % and at least two with 45.6 to 96.9 %; five parts give at least one with an estimated 55.6 % at 15 %. At DigiKey's price for 5, €9.662 each on 2026-12-12, ten cost at most €96.62 |
| R3 | 18.0 kΩ 1 % 0402, UNI-ROYAL 0402WGF1802TCE (LCSC C25762) | the shop's smallest pack | JLCPCB does not place R3, so the boards arrive with charging disabled; it is soldered by hand at Bring-up item 3 (README, "Release states") |
| U17 | TI TPS3420DDRYR | 6, route 2 only | Step 0 |
| R8 fallback | 499 kΩ 1 % 0402, UNI-ROYAL 0402WGF4993TCE (LCSC C25793) | the shop's smallest pack | replaces R8 (511 kΩ) only on a board whose converter start-up peak exceeds 3.6 V (README, Bring-up item 11) |

Add the display module, its wires, the display screws, the thermal gel for U14 and the cell plug, which README
"Order options" and "After assembly" name.

### Written confirmations from JLCPCB

Ask JLCPCB support (chat or ticket, with the Gerber zip attached) before paying, with this text:

> Before I order a 6-layer PCBA (DigitalStethoscope main board, 114.3 × 36.0 mm, ENIG, Epoxy Filled & Capped
> vias), please confirm in writing:
> 1. U3 (BQ25185, WSON-10, 0.4 mm pitch) and U15 (SN74AXC4T774, UQFN-16, 0.4 mm pitch) have 0.20 mm wide
>    copper lands, below the 0.25 mm in your published capabilities. Will you build and assemble them as
>    drawn, without changing the lands?
> 2. U10 (TDK T5848 microphone) has a 0.60 mm non-plated hole under its sound port, a copper ring around it
>    and four arc-shaped paste openings on that ring in the top paste layer. Will you cut the stencil apertures
>    exactly as in the paste Gerber, without adding paste over the hole, with a 0.12 mm stencil?
> 3. Nine vias (0.30 mm hole, 0.6 mm pad) lie in or overlap SMD pads of their own net, at (u, v) in mm from the
>    lower left corner of the outline: five in the exposed pad of U7 at (46.575, 16.93), (48.05, 15.455),
>    (48.05, 16.93), (48.05, 18.405) and (49.525, 16.93); two in the exposed pad of U3 at (16.0, 27.6) and
>    (17.0, 27.6); and two on the edges of pins 2 and 3 of Q7 at (37.289, 9.673) and (37.554, 11.588). Another 56
>    vias end within 0.05 mm of a pad of their own net. They are to be filled with epoxy and capped (plated over),
>    so that no solder flows into them. Is that what "Epoxy Filled & Capped" gives for every via of the board?
> 4. Your Standard PCBA needs at least 70 × 70 mm, and the board is 114.3 × 36.0 mm. Please send the dimensioned
>    production panel you will use for it, as a single board with process rails on the two long edges only,
>    wide enough for 70 mm (about 17 mm each), tooling holes and fiducials on the rails, the board outline and our
>    Gerber unchanged. The short edges must stay free: the ESP32 module overhangs one of them by 6 mm, and the
>    USB-C receptacle sits at the other. Please confirm that you accept the order of 5 PCBs, 2 of them assembled
>    on the top side with Standard PCBA, in this panel.
> 5. Your capabilities page lists "Pad Hole-to-Hole Spacing 0.45mm" in its drilling table. At the USB-C receptacle
>    J2, two holes are closer than that to a component hole, measured wall to wall, at (u, v) in mm from the lower
>    left corner of the outline: the GND via (0.30 mm hole) at (8.15, 18.75) lies 0.339 mm from the plated slot of
>    J2 pad 2 (0.70 × 1.70 mm, at (6.93, 19.18)), which is on the same net, GND; the USB_CC2 via (0.30 mm hole) at
>    (5.65, 20.95) lies 0.395 mm from J2's non-plated locating hole (0.65 mm, at (6.45, 20.61)). Will you build
>    these two as designed?

**Go:** a "yes" to 1 to 3 and to 5 without conditions, and for 4 a dimensioned panel drawing that keeps both short
edges free, with the written acceptance of 5 PCBs, 2 of them assembled with Standard PCBA. **Stop and ask again:**
any answer that changes a land, an aperture, the via process or the outline, offers "plugged" or "tented" vias
instead of filled and capped, puts a rail on a short edge, or leaves a geometry default unstated. **Do not pay** on a
"no" to 5 or a request to change these holes: the two vias are moved first, which is a change of the board with
its own release.

**If JLCPCB does not take this board as Standard PCBA**, it takes it as Economic PCBA, which accepts single boards
from 10 × 10 mm without rails and covers 6 layers, 0402 parts, 0.4 mm pitch and one assembled side
(*PCB Assembly Capabilities*). Economic PCBA does not inspect the solder paste (SPI) before placement, and the
board then needs its own tooling holes or fiducials for placement (*Common PCBA After-Sales Issues & FAQs*); ask
JLCPCB whether the board's fiducials suffice. This is a decision for the owner before the order.

## Step 1: Upload the Gerber

Upload **`DigitalStethoscope-revB-gerber.zip`** in the quote form ("Add Gerber file"). The form reads the
board from it: it must show 6 layers and 114.3 × 36 mm, or 114.4 × 36.1 mm. Both are right: the outline is
drawn with a 0.1 mm line centred on the 114.3 × 36.0 mm edge, and the Gerber job file gives its outer size. Use
the zip as it is; do not upload the `gerber/` folder or the `altium-outputs/` files.

## Step 2: PCB options

| Form option | Select | Source or reason |
|---|---|---|
| Base material | FR-4 | README |
| Layers | 6 | README; read from the Gerber |
| Dimensions | 114.3 × 36 mm | README; read from the Gerber |
| PCB qty | 5 | the smallest order (above) |
| Product type | Industrial/Consumer electronics | JLCPCB's standard type; the prototype lot needs no other |
| Different design | 1 | one design |
| Delivery format | Single PCB | README "Panel": a single board; JLCPCB adds the process rails of confirmation 4 |
| PCB thickness | 1.6 mm | README; the housing assumes 1.6 ± 0.16 mm |
| PCB color | Green | not set by the design: the board sits inside the housing, so the colour has no function; green is JLCPCB's standard and adds no cost or time |
| Silkscreen | White | the standard on green |
| Material type | FR4 TG155 | README |
| Surface finish | ENIG, 1 µ" gold | README: flat pads for the 0.4 mm parts and the microphone land |
| Outer copper weight | 1 oz | README |
| Inner copper weight | 0.5 oz | README |
| Specify stackup / impedance control | No requirement (JLCPCB's default 6-layer stack-up) | README: no line needs a controlled impedance; a named stack-up costs $100.27 |
| Via covering | Epoxy Filled & Capped | README: required for the vias in the exposed pads of U3 and U7 |
| Min via hole size / diameter | 0.3 mm hole (the option with 0.3 mm) | README: all 566 vias have a 0.30 mm hole and a 0.6 mm pad |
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
| Edge rails | added by JLCPCB, on the two long edges, as in the panel drawing of confirmation 4 | Standard PCBA needs 70 × 70 mm, and for a smaller board JLCPCB adds process rails "to meet the assembly equipment requirements" (JLCPCB, *Common PCBA After-Sales Issues & FAQs*, https://jlcpcb.com/help/article/common-pcba-after-sales-issues-and-faq, accessed 2026-12-12); two rails of 5 mm give only 46 mm across, so the confirmed panel drawing fixes their width and edges |
| Confirm parts placement | Yes | README: the placement preview is checked (Step 6) |

Fees for this order from JLCPCB's public price table (*PCB Prototype Assembly Service*, accessed 2026-12-12):
Standard setup $25.56, stencil $8.21, $0.0016 per solder joint (2 boards × 526 joints ≈ $1.68; 520 on route 2), and $1.53 per
extended part line for loading its feeder (32 lines ≈ $48.96; 31 lines, $47.43, when U17 takes route 2). The
parts themselves come on top, U17 by its route (Step 0), and the bare boards: $52.80 for 5 with ENIG in the quote
of 2026-12-04 (README).

## Step 4: BOM and placement files

- BOM: **`DigitalStethoscope-revB-BOM-JLCPCB.csv`** (70 lines).
- Placement (CPL): **`DigitalStethoscope-revB-CPL-JLCPCB.csv`** (157 parts, top side, R3 not among them; coordinates from the
  lower left corner of the outline, rotations in JLCPCB's own convention).

Do not use the Altium BOM or pick-and-place; the two CSV files are the order set. Both ODB++ archives, the KiCad one
and the Altium one, are fabrication data only: they do not mark every part that is not placed (R3 and the other parts
soldered by hand carry no no-population attribute), so placement comes from the BOM and the CPL alone.

## Step 5: Parts matching

The BOM carries **61 lines with LCSC numbers**: 29 Basic and 32 Extended parts, 4 of the Extended ones in JLCPCB's
preferred list (C25130 R4, C37704 D3/D5–D8, C25118 R76/R77, C85364 U11/U12); the matching screen shows
**61 matched lines**. Nine lines carry no LCSC number and are not placed:

| Line | Why | Later |
|---|---|---|
| SW1 TL1240RQ | not in JLCPCB's library | soldered by hand (README "After assembly") |
| J3 B2B-PH-K-S(LF)(SN) | through-hole body on the bottom side | soldered by hand from the top |
| RT2 B57861S0103F040 | leaded NTC on the cell | soldered by hand to its wire pads |
| U14 TMP390A2DRLR | the only bottom-side SMT part | soldered by hand on the bottom side |
| C29, C30, C31, C32 | footprints only ("DO NOT PLACE") | stay empty |
| R3 0402WGF1802TCE | every board arrives with charging disabled (README, "Release states") | soldered by hand at Bring-up item 3 |

Set these nine to "do not place" where the screen asks. Check on the screen:

- **R3** shows as not placed.

- **U17 (C1848416)** follows its route of Step 0. Route 1: it shows U17 from your parts library, matched by the
  rule of Step 0 to TPS3420DDRYR, and not "out of stock" or "not placed". Route 2: set U17 to "do not place" as
  well; the screen then shows 60 matched lines, 31 of them Extended, and ten lines not placed.
- The lines with little stock still have enough for 2 boards plus loss: RT1 C98099 (223), U7 C179677 (558),
  J1 C20182907 (834), U10 C20344623 (1,106), L1 C703140 (1,148), J2 C5184243 (1,327; minimum purchase 8),
  SW2 C2799350 (1,612), U2 C2969755 (1,631). FB3/FB4 C76886 (6,378) has a minimum purchase of 1,962; at
  $0.0046 each the parts cost about $9, and the rest stays in the parts library.
- Every other line keeps the LCSC number the BOM names (Step 0, "Matching rule"); if the screen proposes a
  replacement, refuse it.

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
| U17 TPS3420 | route 1: pin 1 at (40.48, 22.92); route 2: the site stays empty |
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

Paste into the order remark the text for U17's route.

Route 1:

> 6-layer PCBA, top side only. Please keep the process rails on the two long edges only, as in the panel drawing confirmed by
> your support in writing before this order. Parts SW1, J3, RT2, U14, R3 and C29–C32 are deliberately not placed.
> U17 is TPS3420DDRYR from my parts library; please do not substitute it. Please do not change lands, paste
> apertures or the via process (Epoxy Filled & Capped) without asking.

Route 2:

> 6-layer PCBA, top side only. Please keep the process rails on the two long edges only, as in the panel drawing confirmed by
> your support in writing before this order. Parts SW1, J3, RT2, U14, U17, R3 and C29–C32 are deliberately not
> placed. Please do not change lands, paste apertures or the via process (Epoxy Filled & Capped) without
> asking.

Then pay. Keep the written confirmations of "Before the order" with the order.

## After the order: questions from JLCPCB's engineers

JLCPCB's engineers check the files and may hold the order with a question. Answer these:

| Question | Answer |
|---|---|
| Pads of U3 or U15 are narrower than 0.25 mm / spacing below the standard | Build as designed; confirmed by support before the order (quote the reply). |
| Vias in or beside pads (U3, U7, Q7 and the others of confirmation 3) | Keep them; Epoxy Filled & Capped as ordered. |
| Via holes close to each other | Build as designed. 44 pairs of vias of different nets lie 0.450 to 0.498 mm apart, hole wall to hole wall, and vias of the same net at least 0.289 mm, above the "Via Hole-to-Hole Spacing 0.2mm" of the capabilities page (JLCPCB, *PCB capabilities*, https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-13). |
| Holes close to a component hole at J2 | As confirmed before the order (confirmation 5; quote the reply). |
| The 0.6 mm hole at U10 is non-plated inside a copper ring / no paste over it | Correct: non-plated, ring and paste arcs as drawn. |
| The board is smaller than 70 × 70 mm, rails are needed | Yes, on the two long edges only, as in the confirmed panel drawing. |
| Parts not placed (SW1, J3, RT2, U14, R3, C29–C32; U17 on route 2) | Correct; they stay unplaced. |
| U17 shortage, substitute proposed | No substitute. Route 1: use TPS3420DDRYR from my parts library. Route 2: U17 is not placed. |
| Polarity or rotation of a part | Compare with Step 6 and the assembly drawing; give the pin-1 position. |
| Silkscreen over pads or too small | Clip it where needed; the silkscreen has no function. |
| Copper close to the board edge | 0.3 mm copper to edge is intended. |
| Impedance or stack-up | No requirement; JLCPCB's default 6-layer stack-up. |
| Plated slots of J2 | Plated as drawn. |

Answer anything else that would change copper, holes, paste or a part with "stop, please wait", and settle
it before the build continues.

## What arrives and the first checks

The order delivers the two assembled boards on their rails; the three boards that are not assembled come with
them as bare boards (check in the cart that the order reads 5 PCBs, 2 assembled). Before any hand soldering, and
without power:

1. Count the boards and compare each assembled board with the assembly drawing: every part of the CPL
   placed, no part on C29–C32, R3, SW1, J3, RT2 or U14, and none on U17 on route 2.
2. Look at U3, U15, U16, U10 and, on route 1, U17 under magnification for bridges and lifted pins; the
   microphone port hole must be free of solder and flux.
3. Measure with the board unpowered: VBUS (TP1), VSYS (TP2), VBAT (TP3) and 3V3 (TP5) against GND (TP29)
   must not read a short.
Then the hand work of README "After assembly", in its order: on route 2 U17 (Step 0), J3, the four shell stakes
of J2, U14 on the bottom side, RT2 with the cell cutoff, SW1 and the cell plug. A USB plug goes into J2 only after
its stakes are soldered, so the first power comes after the hand work, with R3 still not fitted: the boards are in
the bench state of README "Release states". README "Bring-up" item 1, then item 2 (USB only, no cell, and the proof
that no current flows into a cell), item 3 with R3 soldered, the TS paths of item 4 and the rest, including the
forced switch-off of item 12.

## Stock on 2026-12-12

Stock of the 61 lines with LCSC numbers, which JLCPCB places, and of R3, which is bought separately, from JLCPCB's parts data and LCSC's product data on 2026-12-12. "Need" is
for 2 boards.

| LCSC | Part | Designators | Need | Library | JLCPCB | LCSC |
|---|---|---|---|---|---|---|
| C5184243 | USB4105-GF-A-120 | J2 | 2 | Extended | 1,327 | 532 |
| C25905 | 0402WGF5101TCE | R1, R2 | 4 | Basic | 9,966,816 | 6,869,400 |
| C48260 | TPD1E10B06DPYR | U8, U9, U13, U18, U19 | 10 | Extended | 15,614 | 15,760 |
| C2969755 | USBLC6-2SC6Y | U2 | 2 | Extended | 1,631 | 1,700 |
| C123790 | SMF6.0A | D4 | 2 | Extended | 65,445 | 65,440 |
| C19725033 | BQ25185DLHR | U3 | 2 | Extended | 5,574 | 5,367 |
| C52923 | CL05A105KA5NQNC | C1, C9, C10, C13, C28, C41 | 12 | Basic | 12,313,870 | 3,730,200 |
| C15850 | CL21A106KAYNNNE | C2, C3 | 4 | Basic | 8,969,586 | 1,805,680 |
| C25762 | 0402WGF1802TCE | R3 (bought separately) | 0 | Extended (preferred) | 435,166 | 259,000 |
| C25130 | 0402WGF6800TCE | R4 | 2 | Extended (preferred) | 723,303 | 519,200 |
| C25741 | 0402WGF1003TCE | R5, R11, R12, R19, R45, R49, R65, R66, R67 | 18 | Basic | 14,352,979 | 6,504,400 |
| C98099 | NCP15XV103J03RC | RT1 | 2 | Extended | 223 | 200 |
| C17168 | 0402WGF0000TCE | R17, R40, R63, R64, R71 | 10 | Basic | 14,883,699 | 6,828,700 |
| C270633 | 0402WGF1871TCE | R41 | 2 | Extended | 42,364 | 42,200 |
| C26989 | 0402WGF9092TCE | R42 | 2 | Extended | 371,319 | 361,100 |
| C1525 | CL05B104KO5NNNC | C4, C12, C14, C16, C18, C20, C22, C27, C35–C39, C42, C43 | 30 | Basic | 35,944,034 | 5,484,000 |
| C25764 | 0402WGF2003TCE | R43, R44 | 4 | Basic | 2,674,695 | 1,787,200 |
| C20917 | AO3400A | Q2, Q4, Q6 | 6 | Basic | 1,417,491 | 851,995 |
| C11702 | 0402WGF1001TCE | R6, R48, R78, R79, R80 | 10 | Basic | 23,848,583 | 11,708,800 |
| C25744 | 0402WGF1002TCE | 20 resistors (BOM) | 40 | Basic | 34,457,517 | 12,499,100 |
| C25756 | 0402WGF1502TCE | R38, R51 | 4 | Basic | 1,526,430 | 735,100 |
| C125113 | LTST-S270KGKT | D2 | 2 | Extended | 44,430 | 44,420 |
| C15127 | AO3401A | Q1, Q3 | 4 | Basic | 1,084,494 | 584,290 |
| C20526 | MMBT3904 | Q7 | 2 | Basic | 3,500,351 | 3,030,200 |
| C25900 | 0402WGF4701TCE | R75 | 2 | Basic | 11,871,292 | 3,830,600 |
| C25792 | 0402WGF4702TCE | R73 | 2 | Basic | 4,329,839 | 2,345,600 |
| C25794 | 0402WGF5102TCE | R74 | 2 | Basic | 1,343,283 | 666,800 |
| C37704 | BAT54C,215 | D3, D5, D6, D7, D8 | 10 | Extended (preferred) | 387,390 | 344,700 |
| C2682616 | MAX17048G+T10 | U4 | 2 | Extended | 42,965 | 43,525 |
| C2845237 | TPS63802DLAR | U5 | 2 | Extended | 28,250 | 28,288 |
| C59461 | CL10A226MQ8NRNC | C5, C6, C7, C11 | 8 | Basic | 3,912,760 | 977,100 |
| C703140 | DFE252012F-R47M=P2 | L1 | 2 | Extended | 1,148 | 1,145 |
| C64042 | 0402WGF5113TCE | R8 | 2 | Extended | 171,858 | 156,000 |
| C4147 | 0402WGF9102TCE | R9 | 2 | Extended | 263,974 | 230,300 |
| C1848416 | TPS3420DDRYR | U17 | 2 | Extended | 5 (minimum purchase 16) | 0 |
| C25076 | 0402WGF1000TCE | R29, R30, R39 | 6 | Basic | 7,312,607 | 2,481,500 |
| C45783 | CL21A226MAQNNNE | C8 | 2 | Basic | 4,205,249 | 466,220 |
| C14709 | BLM18PG121SN1D | FB1, FB2 | 4 | Basic | 3,188,882 | 2,599,050 |
| C2877863 | TLV75518PDBVR | U6 | 2 | Extended | 13,824 | 13,815 |
| C2913202 | ESP32-S3-WROOM-1-N16R8 | U1 | 2 | Extended | 31,896 | 26,665 |
| C32346 | Q13FC13500004 | Y1 | 2 | Basic | 569,323 | 429,600 |
| C1549 | 0402CG180J500NT | C33, C34 | 4 | Basic | 614,153 | 52,200 |
| C318884 | TS-1187A-B-A-B | S3, S4 | 4 | Basic | 381,831 | 101,820 |
| C25092 | 0402WGF220JTCE | R15, R16 | 4 | Basic | 8,352,313 | 3,992,400 |
| C25105 | 0402WGF330JTCE | R60, R61, R68, R69, R70, R72 | 12 | Basic | 4,930,553 | 1,967,200 |
| C179677 | TLV320DAC3100IRHBR | U7 | 2 | Extended | 558 | 558 |
| C19702 | CL10A106KP8NNNC | C15, C17, C19, C21, C40 | 10 | Basic | 10,269,110 | 1,159,480 |
| C412252 | GRM31CR60J227ME11L | C23, C24, C25, C26 | 8 | Extended | 19,211 | 16,550 |
| C76886 | BLM15AX601SN1D | FB3, FB4 | 4 | Extended (minimum purchase 1,962) | 6,378 | 6,400 |
| C25890 | 0402WGF3301TCE | R20 | 2 | Basic | 1,447,960 | 524,800 |
| C20182907 | SJ-3524-SMT-TR | J1 | 2 | Extended | 834 | 696 |
| C25879 | 0402WGF2201TCE | R23, R24 | 4 | Basic | 3,029,854 | 1,284,000 |
| C20344623 | MMICT5848-00-012 | U10 | 2 | Extended | 1,106 | 791 |
| C963430 | TPS7A2018PDBVR | U20 | 2 | Extended | 34,622 | 34,640 |
| C1849454 | SN74AXC4T774RSVR | U15 | 2 | Extended | 15,717 | 15,773 |
| C25118 | 0402WGF470JTCE | R76, R77 | 4 | Extended (preferred) | 946,723 | 428,300 |
| C25104 | 0402WGF3300TCE | R26, R28 | 4 | Basic | 2,423,046 | 1,503,200 |
| C458749 | LTST-C19HE1WT | D1 | 2 | Extended | 50,973 | 50,970 |
| C2799350 | JS203011SCQN | SW2 | 2 | Extended | 1,612 | 1,156 |
| C85364 | SRV05-4-P-T7 | U11, U12 | 4 | Extended (preferred) | 71,391 | 58,290 |
| C116648 | EC05E1220401 | E1, E2 | 4 | Extended | 7,468 | 7,468 |
| C182336 | TCA6416ARTWR | U16 | 2 | Extended | 24,607 | 24,607 |

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
