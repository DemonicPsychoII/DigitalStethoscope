# DigitalStethoscope: ordering list

Everything to buy for one device besides the assembled main board. JLCPCB assembles the 6-layer
PCB of revision B and buys the parts it places through LCSC, U17 through its global sourcing or from
consigned stock (order guide of the board release, step 0); the release bill of materials lists those
parts. This list carries the board parts that JLCPCB does not place, the display, the cell,
the housing hardware, the chestpiece, the filament and the tools.

**Per device** is what one device takes. **Buy** is the quantity or pack to order. The board
parts are bought for the two assembled boards of the smallest JLCPCB order with spares, as the
order guide of the board release names them.

Prices are per unit or per pack, as the shop showed them on the date in the last column. "net"
excludes and "gross" includes German VAT; Mouser prices come from the Part-DB supplier API and
include VAT. Method: **browser** means the product page was read in a browser; **page fetch** means its
text was fetched without a browser; **search listing** means a search engine's listing of the page;
**Part-DB API** means Mouser's data through the Part-DB supplier search.

## Board parts JLCPCB does not place

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| Illuminated tactile switch, red LED, 6 × 6 mm, through hole: Start/Stop SW1 | E-Switch TL1240RQ | 1 | 3 | [DigiKey EG4612-ND](https://www.digikey.de/de/products/detail/e-switch/TL1240RQ/378805), [Mouser 612-TL1240RQ](https://www.mouser.de/en/ProductDetail/E-Switch/TL1240RQ?qs=QtyuwXswaQjd0wNrraqViw%3D%3D) | DigiKey 1.92 € net each, 909 in stock; Mouser 1.82 € | 2026-12-12, browser (DigiKey), Part-DB API (Mouser) |
| JST PH header, 2 positions, vertical, through hole: cell connector J3, body on the bottom side | JST B2B-PH-K-S(LF)(SN) | 1 | 4 | [DigiKey 455-1704-ND](https://www.digikey.de/de/products/result?keywords=B2B-PH-K-S(LF)(SN)), [LCSC C131337](https://www.lcsc.com/product-detail/C131337.html) | DigiKey 0.11 € net each, 290,388 in stock; LCSC US$0.032 from 20 | 2026-12-12, browser |
| Cell temperature sensor RT2: leaded NTC, 10 kΩ ±1 %, B25/100 3988 K ±1 %, bead Ø2.41 × 6.5 mm, AWG 30 leads 50 mm | TDK B57861S0103F040 | 1 | 4 | [DigiKey 495-2142-ND](https://www.digikey.de/en/products/detail/tdk/B57861S0103F040/739889), [LCSC C209896](https://www.lcsc.com/product-detail/C209896.html) | DigiKey 1.81 € net each, 10,492 in stock; LCSC US$0.48, 10,607 in stock | 2026-12-12, browser |
| Temperature switch U14, SOT-563, bottom side | TI TMP390A2DRLR | 1 | 6 | [DigiKey 296-TMP390A2DRLRCT-ND](https://www.digikey.de/de/products/result?keywords=TMP390A2DRLR), [LCSC C5219772](https://www.lcsc.com/product-detail/C5219772.html) | DigiKey 0.692 € net each from 5, 7,590 in stock; LCSC US$0.42 | 2026-12-12, browser |
| Timer U17 for the forced switch-off, SON-6: only when the board is ordered by the fallback of the order guide, step 0, which solders U17 by hand | TI TPS3420DDRYR | 1 (JLCPCB places it otherwise) | 6, conditional | [DigiKey 296-TPS3420DDRYRCT-ND](https://www.digikey.de/en/products/detail/texas-instruments/TPS3420DDRYR/4134658) | 1.50 € net each (1.091 € from 10), 2,644 in stock | 2026-12-12, browser |
| Cell cutoff in RT2's lead: bimetal thermostat, TO-220-2 with copper bracket, normally closed, opens on rise at 40 ± 5 °C | Sensata Airpax 67L040 | 1 | 10 | [DigiKey 67L040](https://www.digikey.de/en/products/detail/sensata-airpax/67L040/5082088) | 9.287 € net each from 10, 92.87 € net for ten (9.662 € from 5, 10.67 € for one) | 2026-12-13, page fetch |
| Charge setting resistor R3, 18.0 kΩ 1 %, 0402: the charger's ILIM/VSET, soldered by hand in bring-up item 3, when the board leaves the bench state | UNI-ROYAL 0402WGF1802TCE | 1 | the smallest pack, 100 | [LCSC C25762](https://www.lcsc.com/product-detail/Chip-Resistor-Surface-Mount_Uniroyal-Elec-0402WGF1802TCE_C25762.html) | US$0.0014 each from 100 | 2026-12-12, search listing |
| Fallback resistor for R8, 499 kΩ 1 %, 0402: fitted only on a board whose converter start-up peak at TP41 exceeds 3.6 V (bring-up item 11) | UNI-ROYAL 0402WGF4993TCE | 0 | the smallest pack, 100 | [LCSC C25793](https://www.lcsc.com/product-detail/C25793.html) | about US$0.0014 each from 100 | 2026-12-13, search listing; part number from the LCSC page |

- RT2 sets the charger's temperature limits on its TS input. TDK's characteristic 8016 gives
  R(0 °C) / R25 = 3.265, R(50 °C) / R25 = 0.3603 and R(60 °C) / R25 = 0.2488 (TDK, *NTC thermistors for
  temperature measurement, Miniature sensors with bendable wires, Series B57861S*, data sheet, January
  2018, https://www.tdk-electronics.tdk.com/inf/50/db/ntc/NTC_Mini_sensors_S861.pdf, accessed
  2026-12-12); with the charger's thresholds and both tolerances of ±1 %, charging stops between 1.9 and
  6.3 °C and between 50.8 and 58.8 °C. The leads are soldered with the iron at most 360 °C for at most
  2 s, at least 6 mm from the bead (same data sheet, mounting instructions, p. 7). The Murata
  NXFT15XV103FEAB050 follows the same curve; Murata ended its production. NTCs with B25/50 = 3380 K
  (Murata NXFT15XH103) do not fit.
- The cell cutoff (board release README, "Charge cut-off at the cell") takes RT2 off the charger's TS
  input above 35 to 45 °C at the cell. Every part goes through the part check on arrival, which takes only
  a part that opens at a reading of 35.0 to 39.3 °C and closes again at a reading of 27.7 °C or above: 45 °C
  less 2.7 K for a class 1 thermocouple read with the UT320D and 3.0 K for the difference between the hottest
  point of the cell and the cutoff, and 25.0 °C plus 2.7 K for the reset. The check accepts 34 to 43 % of the
  parts if their openings spread normally or evenly over Sensata's band of 35 to 45 °C, and 15 to 18 % if
  their resets spread evenly between Sensata's bounds; neither spread is published (board release README,
  "Charge cut-off at the cell", Verification 1). Ten give at least one accepted part with a probability of
  0.81 or more in either case, five only of 0.57 in the second; the parts left over serve the second board. The smaller Airpax 66L040 (8-DIP, 10.16 × 6.35 × 3.30)
  would fit on the cell's rear face, but DigiKey has none in stock and its marketplace sells it only from
  100 pieces (11.98 € each, 2026-12-12).
- JLCPCB does not place R3: the BOM lists it as hand-soldered and the placement file leaves it out, so every
  board arrives with charging disabled (board release README, Release states).
- The R8 fallback lowers the 3.3 V setpoint from 3.31 V to 3.24 V (board release README, Bring-up item 11). The
  two 1 kΩ resistors R79 and R80 at the programming pads J5 are placed by JLCPCB and need no row here.
- SW1 is not in JLCPCB's part library, and the capped variant TL1240RQ1JCLR has no stock; the
  assemblable TL1240GQ has a green LED.
- U14 is the one surface-mount part on the bottom side and is soldered by hand, so that the order
  needs no second assembly side.

## Display

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| Display: 1.28 inch round LCD module, 240 × 240, GC9A01 controller; its PH2.0 connector is unsoldered | Waveshare 1.28inch LCD Module (SKU 19192) | 1 | 1 | [Welectron WS3-019192](https://www.welectron.com/Waveshare-19192-128inch-LCD-Module_1), [Waveshare](https://www.waveshare.com/1.28inch-lcd-module.htm) | Welectron 15.90 € gross, in stock; Waveshare US$14.99 plus shipping and import VAT | 2026-12-12, browser |
| Wire 30 AWG, 11 × 0.08 mm tinned copper, silicone, Ø0.8, 600 V: the eight harness wires, 17.5 to 27.0 mm each | LightingWill 30 AWG silicone set, 8 colours × 10 m (ASIN B0DMSP9RR1) | 8 pieces, about 175 mm in all | 1 set | [Amazon.de](https://www.amazon.de/dp/B0DMSP9RR1) | 22.99 € gross | 2026-12-12, browser |
| Display screw M2 × 6, ultra-low head Ø4.0 × 0.5, hexalobular socket No. 4 (Torx T4), stainless, length +0/−0.4 | MISUMI CBSTSE2-6 | 4 | 8 | [MISUMI DE](https://de.misumi-ec.com/vona2/detail/110300244240/?HissuCode=CBSTSE2-6) | 0.66 € net each from 1 piece, ships the same day | 2026-12-12, browser |
| Hex nut M2, stainless A2: holds the thread while a display screw is filed | ISO 4032 / DIN 934 M2 A2 | 1 | 1 pack of 100 | [Der Schraubenladen SW11410.10](https://shop.der-schraubenladen.de/DIN-934-ISO-4032-Sechskantmutter-Edelstahl-A2/SW11410.10) | 6.08 € gross per 100 | 2026-12-12, browser |
| Cover lens: flat mineral watch glass Ø36.00 ± 0.1 mm × 1 mm | Master Watch Parts mineral glass 1 mm, variant 36.00 | 1 | 2 | [Master Watch Parts](https://master-watch-parts.com/produkt/mineralglas-fuer-armbanduhren-1mm/) | 3.99 € gross each, 5 in stock | 2026-12-12, browser |
| Transfer adhesive 0.06 (2.3 mil, 3M data sheet; the shop lists it as 0.05), 12 mm × 55 m: the ring under the lens | 3M 467MP | one ring | 1 roll | [SKS 24287](https://www.shop-sks.com/en/3M-Transfer-adhesive-tape-467MP-transparent-12-mm-x-55-m-0.05-mm) | 7.54 € (6.34 € net) | 2026-12-12, browser |

- The eight wires are cut to the lengths of the table in the mechanics README (Display) for the
  measured pad row of the module. Cooner Wire AS155-30 (41 × 46 AWG, Ø0.81) fits the same route; Cooner
  sells it on quotation only (https://www.coonerwire.com/silicone-wire-as/).
- The screws are chosen or filed after measuring the standoffs; the eight include longer screws to
  choose from and spares. MISUMI's length table gives +0/−0.4 for M2 and M2.6 up to 10 mm long; its
  general note "less than 20 mm: 0–0.6 mm" covers the larger sizes.
- 3M gives 467MP as 0.06 mm (2.3 mil) thick (3M, *Adhesive Transfer Tape 467MP*, technical data sheet,
  June 2024); the CAD uses that value.

## Power

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| Jauch Li-ion polymer pack, 3.7 V, 1900 mAh, protection circuit with a second protection IC (MATD 246520 Rev 1.1), 2 wires 70 mm | LP103450JH+PCM+PTC+2 WIRES 70MM (Jauch 246520) | 1 | 1 | [Endrich](https://www.endrich.com/en/product-categories/accus-batteries/lithium-ion-cells/lithium-polymer-batteries/lp103450jh) | no price shown; inquiry or sample request | 2026-12-01, browser |
| JST PH receptacle housing, 2 positions, mates with J3 | JST PHR-2 | 1 | 3 | [Reichelt JST PH2P BU](https://www.reichelt.de/de/de/shop/produkt/jst_-_buchsengehaeuse_1x2-polig_-_ph-185041), [Mouser 306-PHR-2](https://www.mouser.de/en/ProductDetail/JST-Commercial/PHR-2?qs=uQD7XCvsSCPbuNAeCaXSCg%3D%3D) | Reichelt 0.06 € gross; Mouser 0.089 € | 2026-12-12, browser (Reichelt); 2026-12-01, Part-DB API (Mouser) |
| JST PH crimp contact, AWG 30–24 | JST SPH-002T-P0.5S | 2 | 6 | [Reichelt JST PH CKS](https://www.reichelt.de/de/de/shop/produkt/jst_-_crimpkontakt_buchse_-_ph-185072), [Mouser 306-SPH-002T-P0.5S](https://www.mouser.de/en/ProductDetail/JST-Commercial/SPH-002T-P0.5S?qs=QpmGXVUTftFJKuym4Sxf3w%3D%3D) | Reichelt 0.05 € gross; Mouser 0.098 € | 2026-12-12, browser (Reichelt); 2026-12-01, Part-DB API (Mouser) |
| Thermal gel, "fully cured", "no secondary curing required", 3.5 W/(m·K), 10 cc Luer-lock syringe: the U14 dose | Parker Chomerics THERM-A-GAP GEL 35VT, 65-00-GEL35VT-0010 | 0.06 to 0.22 cc | 1 syringe | [DigiKey 1944-65-00-GEL35VT-0010-ND](https://www.digikey.de/de/products/detail/parker-chomerics/65-00-GEL35VT-0010/22535470) | 30.74 € net, 64 in stock | 2026-12-12, browser |
| Dispensing tip 14 GA, 12.7 mm, Luer lock, for the gel syringe | Nordson EFD 7018043 | 1 | 2 | [Weidinger WL11680](https://www.weidinger.eu/en/wl11680) | 1.32 € net each | 2026-12-12, browser |

- Endrich in Nagold is the German distributor of the Jauch pack. Name the datasheet revision in
  the request; Jauch's datasheet MATD 246520 Rev 1.1 names a second protection IC and no PTC, while
  the distributors' designation names a PTC, so the request asks for written confirmation of the
  protection fitted.
- The pack has bare leads; the PHR-2 and two SPH-002T-P0.5S make its plug, crimped with a JST PH
  tool. A spare cell reaches the user as a service part with its plug crimped on; the second housing
  and contacts make that plug. The third housing and two contacts, with a spare J3 header and two 30 AWG
  wires, make the adapter lead of the charge cut-off checks, which puts a multimeter into the cell lead.
- The 10 cc syringe is the smallest pack Parker makes (data sheet CHODS1061, November 2026); the
  data sheet shelf life is 12 months from manufacture.

## Mechanical hardware

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| Light pipe, 3 mm round lens, press fit, 9.5 mm: status light LP1 | Bivar PLP2-375 | 1 | 1 | [Mouser 749-PLP2-375](https://www.mouser.de/en/ProductDetail/Bivar/PLP2-375?qs=6qR8IwHvvodyTpQCS4DCvQ%3D%3D) | 0.613 € | 2026-12-01, Part-DB API |
| Light pipe, 3 mm round diffused lens, press fit, 2.5 mm: charge light LP2 in the rear wall | Bivar PLP2-100-D | 1 | 1 | [Mouser 749-PLP2100D](https://www.mouser.de/en/ProductDetail/Bivar/PLP2-100-D?qs=bY1dm4K8r4UqklJPevRolA%3D%3D) | 0.702 € | 2026-12-01, Part-DB API |
| Pan head screw, cross recess H, M2.5 × 16, stainless A2: H1 | ISO 7045 M2.5×16 A2 | 1 | 1 pack | [Schraubenhimmel S2-7045025016](https://www.schraubenhimmel.de/schrauben/linsenkopf/metrisch-kreuzschlitz/87181/iso-7045-edelstahl-a2-m-2-5x16-linsenschrauben-metrisch-mit-kreuzschlitz-h) | 12.35 € gross per 1000 | 2026-12-01, browser |
| Pan head screw, cross recess, M2.5 × 16, polyamide 66: H2 to H5 | DIN 7985 M2.5×16 PA66 | 4 | 1 pack of 50 | [eBay.de, Screws&More 401481998306](https://www.ebay.de/itm/401481998306) | 33.59 € per 50 | 2026-12-12, browser |
| Pan head screw, cross recess H, M2.5 × 6, stainless A2: battery cover | ISO 7045 M2.5×6 A2 | 1 | 1 pack | [Schraubenhimmel S2-7045025006K](https://www.schraubenhimmel.de/schrauben/linsenkopf/metrisch-kreuzschlitz/87294/iso-7045-edelstahl-a2-m-2-5x6-linsenschrauben-metrisch-mit-kreuzschlitz-h-kleinpaket) | 4.81 € gross per 200 | 2026-12-01, browser |
| Pan head screw, cross recess H, M2 × 6, stainless A2: chestpiece adapter | ISO 7045 M2×6 A2 | 2 | 1 pack | [Schraubenhimmel S2-704502006K](https://www.schraubenhimmel.de/schrauben/linsenkopf/metrisch-kreuzschlitz/87286/iso-7045-edelstahl-a2-m-2x6-linsenschrauben-metrisch-mit-kreuzschlitz-h-kleinpaket) | 4.72 € gross per 200 | 2026-12-01, browser |
| Heat-set insert M2.5, 5.7 mm | ruthex RX-M2.5x5.7 | 6 | 1 pack of 70 | [ruthex](https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-5-70-stuck-rx-m2-5x5-7-messing-gewindebuchsen), [3DJake](https://www.3djake.de/ruthex/gewindeeinsatz-m25-70-stueck) | 8.99 € gross per 70 | 2026-12-01, browser |
| Heat-set insert M2, 4 mm | ruthex RX-M2x4 | 2 | 1 pack of 70 | [ruthex](https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-70-stuck-rx-m2x4-messing-gewindebuchsen), [3DJake](https://www.3djake.de/ruthex/gewindeeinsatz-m2-70-stueck) | 8.99 € gross per 70 | 2026-12-01, browser |
| Instant adhesive, ethyl cyanoacrylate, 20 g: gasket into the adapter, support pad onto the housing | Loctite 406 | a drop each | 1 bottle | [Reichelt LOCTITE 406 20GR](https://www.reichelt.com/de/en/shop/product/loctite_406_instant_adhesive_20_g_for_plastics-94944) | 29.99 € gross | 2026-12-01, browser |
| Primer for instant adhesives on low-energy surfaces, 10 g: the silicone gasket | Loctite SF 770 | a film | 1 bottle | [RS 208-6163](https://de.rs-online.com/web/p/primer-aktivatoren-debonder/2086163) | 69.69 € net | 2026-12-01, browser |
| Polyimide film tape, 18 mm × 33 m: display harness, NTC and cutoff on the cell and their wires, pull tab under the cell | CELLCON PA-N163 | four strips | 1 roll | [Reichelt PMB 18-33](https://www.reichelt.com/de/en/shop/product/polyimide_film_tape_one-sided_18_mm_33_m-152967) | 28.90 € gross | 2026-12-01, browser |
| Heat-shrink sleeve, polyolefin, 2:1, 2.4 → 1.2 mm, black, ten pieces of 200 mm: each joint of the cell cutoff in its own sleeve | SDH 2,4 SW | 2 pieces of 6 mm | 1 pack | [Reichelt SDH 2,4 SW](https://www.reichelt.de/de/de/shop/produkt/10er_pack_2_1_schrumpfschlauch_2_4_mm_schwarz-17402) | 2.15 € gross | 2026-12-12, browser |

- Fastenright lists the PA66 M2.5 × 16 (PNFS14) on enquiry only, with minimum order quantities.
- Loctite 406 bonds the TPU pad and the PETG directly; the silicone gasket takes the SF 770 primer
  first, which for Loctite 401 on silicone rubber raises the shear strength about threefold
  ([Henkel LT-2662A](https://dm.henkel-dam.com/is/content/henkel/lt-2662a-brochure-design-guide-for-bonding-rubber-and-thermoplastic-elastomers-volume-3-2011), pp. 62–63).

## Chestpiece and acoustics

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| Riester duplex® 2.0 stethoscope, stainless-steel chestpiece; its 13231 head is the chestpiece | MBS 101588, GTIN 4045396163546; Praxisdienst 133086 | 1 | 1 | [MBS Medizintechnik](https://www.mbs-medizintechnik.com/stethoskop-riester-duplex-2.0-edelstahl), [Praxisdienst](https://www.praxisdienst.com/de-de/produkt/riester-duplex-2.0-edelstahl-gruen/133086gruen) | MBS 56.27 € net; Praxisdienst 57.94 € net | 2026-12-01, browser |
| Silicone sheet, 1.0 mm, 40 Shore A, transparent: acoustic gasket, cut as a Ø6.0 / Ø2.5 ring | KE 1744100001 | 1 ring | 1 m² (minimum order) | [Kahmann & Ellerbrock 1744100001](https://www.ke.de/SILIKONPLATTE-TRANSPARENT-QUAL.-40-SHORE-1-MM-DICK-1200-MM-BREIT/1744100001) | 46.30 € net per m² | 2026-12-01, browser |

- The Riester 13231 head is not sold on its own in stock; the complete duplex® 2.0 with the
  stainless-steel chestpiece carries it.

## Printing

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| PETG filament, 1.75 mm, gray, 1 kg: shells, cover, wheels, knob, adapter, display spacer frame, assembly nest, gel gauge, test sections, validation cover | Bambu Lab PETG Basic Gray (30107) | plates 1, 2, 5 and 6 | 1 spool | [Bambu Lab EU Store](https://eu.store.bambulab.com/products/petg-basic?id=703100873995440170), [3DJake](https://www.3djake.de/bambu-lab/petg-basic-gray-1) | 18.99 € gross | 2026-12-01, browser |
| PETG filament, 1.75 mm, translucent, 1 kg: Start/Stop cap | Bambu Lab PETG Translucent | plate 3 | 1 spool | [Bambu Lab EU Store](https://eu.store.bambulab.com/products/petg-translucent) | 16.99 € | 2026-12-01, browser |
| TPU filament, 95A, 1.75 mm, 1 kg: chestpiece support pad | Bambu Lab TPU 95A HF | plate 4 | 1 spool | [Bambu Lab EU Store](https://eu.store.bambulab.com/products/tpu-95a-hf) | 20.99 € | 2026-12-01, browser |

- The print files, plates and settings are listed in the
  [print file index](../mechanical/exports/rev-B/print/README.md). TPU feeds from the external spool
  holder, not through the AMS.

## Tools and test equipment

| Item | MPN | Per device | Buy | Shop link | Price | Checked |
|---|---|---|---|---|---|---|
| Digital caliper, 150 mm, outside, inside and depth, reading to within 0.03: pad row, standoff bores, screws, frame, cell | Toolland 3472B | – | 1, only if none is at hand | [Reichelt VEL 3472B](https://www.reichelt.de/de/de/shop/produkt/messschieber_analog_digital_150_mm_edelstahl-295641) | 33.69 € gross | 2026-12-01, browser |
| Precision screwdriver Torx T4 (TX 4 × 40 mm): display screws | Wera 2067 Kraftform Micro TX 4, 05118180001 | – | 1 | [Amazon.de](https://www.amazon.de/dp/B003ES5M4E) | 12.61 € gross | 2026-12-12, browser |
| Needle file, flat blunt, 160 mm, cut 2: shortening a display screw | Glardon Vallorbe 244200.3 | – | 1 | [feines-werkzeug.de](https://www.feines-werkzeug.de/nadelfeile-flachstumpf/244200.3) | 8.31 € gross | 2026-12-12, browser |
| Two-channel thermometer, type K, two probes included: the cutoff's part check, RT2's hot limit in bring-up item 4, and the four temperatures of the validation | UNI-T UT320D | – | 2, needed; buy only if not at hand | [Reichelt UT 320D](https://www.reichelt.com/de/de/shop/produkt/digital-thermometer_-40_bis_260_c_2_kanal-228124) | 19.99 € gross each | 2026-12-12, browser; that its sockets take the miniature type K plug is inferred from a UNI-T accessory listing, not stated by Reichelt or UNI-T |
| Fine-wire thermocouple, type K, tolerance class 1, Ø0.076 mm wire, welded exposed tip, PFA, 1 m: one in the part check, four in the validation (the cell's underside and top face, the cutoff's bracket, the board) | RS PRO, RS 397-1589 | – | 4, needed; buy only if not at hand | [RS 397-1589](https://de.rs-online.com/web/p/thermoelemente/3971589) | 26.28 € net (31.27 € gross) each | 2026-12-12, search listing (page blocked); class 1 from the RS range data sheet, docs.rs-online.com/63f7/A700000007817927.pdf |
| Miniature type K plug for the fine-wire thermocouple | RS PRO, RS 455-9764 | – | 4, with the thermocouples | [RS 455-9764](https://de.rs-online.com/web/p/sensor-zubehor/4559764) | 4.72 € net (5.62 € gross) each | 2026-12-12, search listing (page blocked) |
| Digital multimeter, DC current to 10 A, resistance: one in the cell lead for the signed cell current, one on TP36, TP37, TP33 and TP34; one on ohms in the part check | UNI-T UT131D | – | 2, needed; buy only if not at hand | [Reichelt UT 131D](https://www.reichelt.de/de/de/shop/produkt/multimeter_digital_2000_counts_palm_size-224313) | 14.95 € gross each | 2026-12-12, browser |
| Test lead, SMD hook clip to 4 mm, 10 cm: the multimeters on the test points and the adapter lead | ELECTRO PJP 6035-PRO-M10 (red PJP 6035-M10-R, black PJP 6035-M10-SW) | – | 4, two of each colour; buy only if not at hand | [Reichelt PJP 6035-M10-SW](https://www.reichelt.com/de/en/shop/product/measuring_lead_smd_terminal_to_4_mm_slot_10_cm_black-347022) | 4.40 € gross each | 2026-12-12, browser |
| SMD hook clip with solder terminal, and a normally open tactile switch: the push-button lead for the U14 trip test (TP35 to TP2) and the short of RT2's wire pads, at most 3 s | ELECTRO PJP 6012-PRO-SW and -R; DIP DTS-63R | – | 1 lead of 2 clips and 1 switch; buy only if not at hand | [Reichelt PJP 6012-PRO-SW](https://www.reichelt.de/de/de/shop/produkt/klemmpruefspitze_1_mm_loetanschluss_schwarz-347020), [Reichelt DTS-63R](https://www.reichelt.de/de/de/shop/produkt/kurzhubtaster_printmontage_1_schliesser_6_x_6_x_7_mm-424578) | 2.10 € gross each, switch 0.25 € | 2026-12-12, browser |
| Inline USB current meter, USB-C plug in and socket out, 0.05 to 5 A at 0.01 A: the input current in bring-up item 5 and in the closing check after the validation | UNI-T UT658D (UT658DUAL) | – | 1, needed; buy only if not at hand | [Reichelt UT 658D](https://www.reichelt.com/de/en/shop/product/usb_measuring_device_usb_type-a_c-263184) | 14.95 € gross | 2026-12-12, browser |
| Aluminium flat bar 20 × 5 mm, 1 m: a 20 mm piece as the thermal mass of the cutoff's part check | Hornbach 6069565 | – | 1, needed; buy only if a small aluminium block is not at hand | [Hornbach](https://www.hornbach.de/shop/Flachstange-Aluminium-silber-20x5-mm-1-m/6069565/artikel.html) | 7.95 € gross | 2026-12-12, browser |
| Hair dryer: warms the cutoff alone in the part check, after wiring and in bring-up item 4, and the cover in the validation; a card as shield | – | – | at hand | – | – | – |
| Ice water in a sealed bag: RT2's cold limit in bring-up item 4 | – | – | at hand | – | – | – |
| Hot-air rework station, 150 to 500 °C, adjustable air flow: U17 soldered by hand on a board ordered by the order guide's step 0, route 2; RT2's hot limit in bring-up item 4 where the hair dryer does not bring the bead to 60 °C | ZHONGDI ZD-939L | – | 1, conditional; buy only if needed and none is at hand | [Reichelt STATION ZD-939L](https://www.reichelt.com/de/en/shop/product/digital_hot_air_smd_rework_station_320w_esd-161632) | 64.99 € gross | 2026-12-12, browser |
| Laboratory power supply, 0 to 30 V, 0 to 5 A, with current limit: a cell below 3.6 V brought into range (4.20 V, 0.20 A), the start-up at 4.20 V with a 1.0 A limit (bring-up items 2 and 11) | KORAD KD3005D | – | 1, needed; buy only if not at hand | [Reichelt KD3005D](https://www.reichelt.de/de/de/shop/produkt/labornetzgeraet_0_-_30_v_0_-_5_a_stabilisiert-148149) | 74.00 € gross | 2026-12-13, search listing |
| Steel ball Ø50, solid, 511 g: the knock test of the cover's pocket (assembly plan, Q1) | stainless solid ball Ø50, 1.4305 | – | 1, needed; buy only if not at hand | [hoerr-edelstahl.de](https://www.hoerr-edelstahl.de/Gelaender-Zubehoer-Kleinteile/Kugeln-Wuerfel-Zierteile/Kugel-VOLL-50-mm-Edelstahl-OHNE-BOHRUNG-Vollkugel-Massiv-V2A-gedreht-50-mm.html) | 11.98 € gross | 2026-12-13, search listing |
| Room thermometer, a 100 g mass or 1 N spring scale, a Ø3 steel pin (a drill shank) and a Ø12 rod: run C of the validation, the harness check and the access check (assembly plan, V1, S1 and Q3) | – | – | at hand | – | – | – |
| A flat glass plate, a 10× loupe, a torch, kitchen foil and a tape measure: the pocket's test section and its knock (assembly plan, Q1); a kitchen scale to 5 kg reading 1 g: the pull test of the cover's hooks (Q2) | – | – | at hand | – | – | – |
| Oscilloscope, 100 MHz, 2 channels, with a short ground spring for the probe: the converter's start-up peak and ripple at TP41, ground at TP7 (bring-up item 11) | UNI-T UTD2102CL+ | – | 1, needed; buy only if not at hand | [Reichelt UT UTD2102CL+](https://www.reichelt.de/de/de/shop/produkt/digital-speicher-oszilloskop_100_mhz_2_kanaele-389275) | 272.99 € gross | 2026-12-13, search listing |
| Tag-Connect cable, no legs, to a 6-pin 0.1 in IDC socket: the programming pads J5 (bring-up item 13) | Tag-Connect TC2030-IDC-NL | – | 1, needed; buy only if not at hand | [Tag-Connect](https://www.tag-connect.com/product/tc2030-idc-nl) | 32.23 € | 2026-12-13, browser |
| USB-UART adapter, FT232RL, 3.3 V logic, open cable ends: the UART check through J5 (bring-up item 13), TX, RX and GND only | Delock 83117 | – | 1, needed; buy only if not at hand | [Reichelt DELOCK 83117](https://www.reichelt.de/de/de/shop/produkt/usb_2_0_konverter_seriell-ttl_6_offene_kabelenden_1_8m_3_3v_-120578) | 19.70 € gross | 2026-12-13, search listing |
| HSS twist drill Ø1.0 mm, three: its shank is the depth pin for the standoff bores | HELLER 17790 | – | 1 pack | [Reichelt BOHRER S1,0MM](https://www.reichelt.com/de/en/hss-steel-drill-bit-din-338rn-1-0-mm-three-piece-set-bohrer-s1-0mm-p44061.html) | 1.85 € gross | 2026-12-12, browser |
| USB 2.0 cable, USB-A to USB-C, 1 m | Delock 83600 | – | 1 | [Reichelt DELOCK 83600](https://www.reichelt.de/de/de/shop/produkt/usb_2_0_kabel_c_stecker_auf_a_stecker_1_m-155778) | 4.49 € gross | 2026-12-01, browser |
| USB 2.0 cable, USB-C to USB-C, 1 m: checks the CC pull-downs | StarTech USB2CC1M | – | 1 | [Reichelt ST USB2CC1M](https://www.reichelt.de/de/de/shop/produkt/usb_2_0_kabel_usb-c_auf_usb-c_1_m-280354) | 16.00 € gross | 2026-12-01, browser |
| Closed headphones, 32 Ω, 3.5 mm plug | Sennheiser HD 200 PRO (507182) | – | 1 | [Thomann 467697](https://www.thomann.de/de/sennheiser_hd_200_pro.htm) | 65 € gross | 2026-12-01, browser |

- The cutoff's part check, its check after wiring, bring-up items 2 to 5 and the validation of one device
  (board release README, "Charge cut-off at the cell" and "Bring-up") need the two thermometers, the four
  fine-wire thermocouples with their plugs, the two multimeters with the four hook leads, the push-button
  lead, the USB current meter, the aluminium piece, a hair dryer, a card and ice water; the validation runs
  in a room at 20 to 25 °C with the validation cover FIX3, printed on plate 6. Bought new, these and the
  drill come to 264.24 € gross (2 × 19.99 + 4 × 31.27 + 4 × 5.62 + 2 × 14.95 + 4 × 4.40 + 2 × 2.10 + 0.25 +
  14.95 + 7.95 + 1.85), before the shipping of RS and Reichelt; the hot-air station adds 64.99 € only where
  it is needed and not at hand. The knock test adds the steel ball, 11.98 €. The dielectric-strength and
  leakage tests before use on a patient with USB connected are done by a test laboratory. The part check takes the class 1 fine-wire thermocouple; the UT320D's own
  probes serve RT2's hot limit and the cover's outside in the validation.
- Bring-up items 11 and 13 and a low cell need the oscilloscope, the laboratory supply, the Tag-Connect cable
  and the USB-UART adapter: 398.92 € gross bought new (272.99 + 74.00 + 32.23 + 19.70), before shipping.
- The hair dryer warms the battery cover in the validation from a distance at most 1 K per minute at the
  cell; the cover stays below 60 °C, under the 68 °C heat deflection temperature of PETG Basic (Bambu
  Lab, *PETG Basic Technical Data Sheet* V3.0, ISO 75 at 1.8 MPa,
  https://store.bblcdn.com/s1/default/cb94589bf7994fdcbfa833badefae9cd/Bambu_PETG_Basic_Technical_Data_Sheet.pdf,
  accessed 2026-12-12).
- A JST PH crimp tool for 28–30 AWG, such as the JST WC-240
  ([RS 688-0877](https://uk.rs-online.com/web/p/crimp-tools/6880877)), crimps the cell plug; its price
  was not read.
- The headphones put a 32 Ω load on the jack; the TLV320DAC3100 is rated down to 16 Ω.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
