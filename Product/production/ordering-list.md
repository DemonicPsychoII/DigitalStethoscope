# DigitalStethoscope: ordering list

These are the parts the owner buys directly to build the product device and three prototypes.
JLCPCB assembles the rigid 6-layer PCB and buys every part that sits on it through LCSC;
the PCB BOM of the release lists those parts. This list adds the PCB parts that JLCPCB does not
place, which are fitted by hand after assembly, and the material for that.

Quantities: **per device** is what one device contains. **3 prototypes** is the quantity to
order for three devices, including the spares named in the notes. A pack counts as one.

Prices are per unit or per pack, as the shop showed them on 2026-12-01; the lines marked
2026-12-12 were checked again on that day. "net" excludes and
"gross" includes German VAT; Mouser prices come from the Part-DB supplier API and include VAT.
Method: **browser** means the product page was read in a browser; **Part-DB API** means
Mouser's data through the Part-DB supplier search, because Mouser blocks browser automation.

The same lines are in Part-DB: project 6 "DigitalStethoscope Product samples" for the
chestpiece samples and their diaphragms, project 7 "DigitalStethoscope Product build" for
everything else.

## Chestpiece and acoustics

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| Riester duplex® 2.0 stethoscope, stainless-steel chestpiece; its 13231 head is the prototype chestpiece | MBS 101588, GTIN 4045396163546; Praxisdienst 133086 | 1 | 3 | [MBS Medizintechnik](https://www.mbs-medizintechnik.com/stethoskop-riester-duplex-2.0-edelstahl), [Praxisdienst](https://www.praxisdienst.com/de-de/produkt/riester-duplex-2.0-edelstahl-gruen/133086gruen) | MBS 56.27 € net; Praxisdienst 57.94 € net (68.95 € gross) | MBS in stock, 2–4 days; Praxisdienst in stock | 2026-12-01, browser |
| ADC Adscope 603 chestpiece, black, for comparison | 603-01BK | – | 1 | [Medex Supply](https://medexsupply.com/adc-stethoscope-replacement-chestpiece-for-adc603-black/), [MFI Medical](https://mfimedical.com/products/adc-chestpiece-for-adscope-603-clinician-stethoscope) | Medex US$39.95; MFI US$32.39, free shipping within the US | Medex 95 in stock, ships in 3–5 business days; MFI quotes delivery in 3–4 weeks. Both ship from the US; the recipient pays import duties | 2026-12-01, browser |
| Riester spare membrane Ø44 mm, pack of 10 | 13236, GTIN 4045396196179 | – | 1 pack | [Medisave UK](https://www.medisave.co.uk/products/riester-cardiophon-2-0-duplex-2-0-diaphragms-x-10), [Praxisdienst](https://www.praxisdienst.com/de-de/produkt/riester-ersatzmembran-45-mm/480229) | Medisave £28.99 net per pack; Praxisdienst 1.32 € net per membrane | Medisave 3 in stock, shipping to Germany not stated; Praxisdienst on backorder | 2026-12-01, browser |
| ADC spare diaphragm, black | 600-03N | – | 2 | [MFI Medical](https://mfimedical.com/products/adc-diaphragm-for-miscellaneous-adscope-stethoscopes), [Medex Supply](https://medexsupply.com/adc-stethoscope-replacement-diaphragm-adult-for-adc600-black/) | MFI US$7.79; Medex US$8.95 | MFI in stock; Medex ships in 3–5 business days | 2026-12-01, browser |

- The Riester 13231 head is not sold on its own in stock: Amazon.de lists it
  ([B06VV3VSWF](https://www.amazon.de/dp/B06VV3VSWF)) as currently unavailable. The complete
  duplex® 2.0 with the stainless-steel chestpiece carries the same head.
- Praxisdienst sells the duplex® 2.0 with a stainless-steel or an aluminium chestpiece on one page;
  the link opens the stainless-steel variant. MBS lists one spare membrane in each stethoscope box.
- Praxisdienst lists its Riester membrane as 45 mm; Riester gives 44 mm for 13236. Measure the
  sample's diaphragm before ordering single membranes there.
- Order the ADC diaphragms with the ADC chestpiece, so the import is shipped once.

## Power

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| Jauch Li-ion polymer pack, 3.7 V, 1900 mAh, protection circuit with a second protection IC (MATD 246520 Rev 1.1: "Second protection: Second IC"), 2 wires 70 mm | LP103450JH+PCM+PTC+2 WIRES 70MM (Jauch 246520) | 1 | 3 | [Endrich](https://www.endrich.com/en/product-categories/accus-batteries/lithium-ion-cells/lithium-polymer-batteries/lp103450jh) | No price shown; inquiry or sample request | Inquiry and sample request on the page | 2026-12-01, browser |
| JST PH receptacle housing, 2 positions, mates with the B2B-PH-K-S header J3 | PHR-2 | 1 | 10 | [Mouser 306-PHR-2PP](https://www.mouser.de/en/ProductDetail/JST-Commercial/PHR-2?qs=uQD7XCvsSCPbuNAeCaXSCg%3D%3D), [Reichelt JST PH2P BU](https://www.reichelt.de/de/de/shop/produkt/jst_-_buchsengehaeuse_1x2-polig_-_ph-185041) | Mouser 0.089 € (0.048 € from 10); Reichelt 0.06 € gross | Mouser 179,405 in stock; Reichelt in stock, 1–2 days | 2026-12-01, Part-DB API (Mouser), browser (Reichelt) |
| JST PH crimp contact, AWG 30–24 | SPH-002T-P0.5S | 2 | 20 | [Mouser 306-SPH-002T-P0.5S](https://www.mouser.de/en/ProductDetail/JST-Commercial/SPH-002T-P0.5S?qs=QpmGXVUTftFJKuym4Sxf3w%3D%3D), [Reichelt JST PH CKS](https://www.reichelt.de/de/de/shop/produkt/jst_-_crimpkontakt_buchse_-_ph-185072) | Mouser 0.098 € (0.037 € from 10); Reichelt 0.05 € gross | Mouser 1,334,841 in stock; Reichelt in stock, 1–2 days | 2026-12-01, Part-DB API (Mouser), browser (Reichelt) |

- Endrich in Nagold is the German distributor of the Jauch pack. Name the datasheet revision in
  the request: the revisions differ in their protection thresholds. Jauch's datasheet MATD 246520
  Rev 1.1 names a second protection IC and no PTC, while the distributors' part designation names a
  PTC; the request asks for written confirmation of the protection fitted to the shipped packs.
- DigiKey lists the pack too, but it ships no lithium cells by air. Its page did not load in the
  browser (bot check), and Part-DB has no DigiKey access, so DigiKey is not a verified source.
- The pack has bare leads; PHR-2 and two SPH-002T-P0.5S contacts make its plug. Crimping needs a
  tool for JST PH contacts.
- A spare cell reaches the user as a service part: the pack with its PHR-2 plug already crimped
  on, made like the cell in the device. The user cannot crimp a JST PH contact, and changing the
  cell then needs only the cover screwdriver. The 3-prototype quantities of PHR-2 and
  SPH-002T-P0.5S include the plugs of the spare cells.

## Mechanical hardware

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| Light pipe, 3 mm round lens, press-fit, 3.2 mm long | Bivar PLP2-125 | 1 (one length) | 3 | [Mouser 749-PLP2-125](https://www.mouser.de/en/ProductDetail/Bivar/PLP2-125?qs=6qR8IwHvvodoR2yuSMLqUA%3D%3D) | 0.613 € (0.427 € from 10) | 76,052 in stock | 2026-12-01, Part-DB API |
| Light pipe, as above, 6.4 mm long | Bivar PLP2-250 | (one length) | 3 | [Mouser 749-PLP2-250](https://www.mouser.de/en/ProductDetail/Bivar/PLP2-250?qs=6qR8IwHvvoem7RtZjeem%2FA%3D%3D) | 0.639 € (0.452 € from 10) | 208,989 in stock | 2026-12-01, Part-DB API |
| Light pipe, as above, 9.5 mm long | Bivar PLP2-375 | (one length) | 3 | [Mouser 749-PLP2-375](https://www.mouser.de/en/ProductDetail/Bivar/PLP2-375?qs=6qR8IwHvvodyTpQCS4DCvQ%3D%3D) | 0.613 € (0.427 € from 10) | 73,288 in stock | 2026-12-01, Part-DB API |
| Light pipe, 3 mm round diffused lens, press-fit, 2.5 mm long: charge light in the rear wall | Bivar PLP2-100-D | 1 | 5 | [Mouser 749-PLP2100D](https://www.mouser.de/en/ProductDetail/Bivar/PLP2-100-D?qs=bY1dm4K8r4UqklJPevRolA%3D%3D) | 0.702 € (0.485 € from 10) | Not reported by the Part-DB API | 2026-12-01, Part-DB API |
| Pan head screw, cross recess H, M2.5 × 6, stainless A2 | ISO 7045 M2.5×6 A2 | 1 for the battery cover | 1 pack | [Schraubenhimmel S2-7045025006K](https://www.schraubenhimmel.de/schrauben/linsenkopf/metrisch-kreuzschlitz/87294/iso-7045-edelstahl-a2-m-2-5x6-linsenschrauben-metrisch-mit-kreuzschlitz-h-kleinpaket), [Wegertseder 1122-042](https://www.wegertseder.com/ISO-7045-Linsen-Schrauben-mit-Phillips-Kreuzschlitz-H-ROSTFREI-A2) | Schraubenhimmel 4.81 € gross per 200; Wegertseder 5.02 € per 100 | Schraubenhimmel 3–5 working days; Wegertseder not stated | 2026-12-01, browser |
| Pan head screw, cross recess H, M2.5 × 16, stainless A2: housing screws through the PCB | ISO 7045 M2.5×16 A2 | 5 | 1 pack | [Schraubenhimmel S2-7045025016](https://www.schraubenhimmel.de/schrauben/linsenkopf/metrisch-kreuzschlitz/87181/iso-7045-edelstahl-a2-m-2-5x16-linsenschrauben-metrisch-mit-kreuzschlitz-h) | 12.35 € gross per 1000 | 3–5 working days | 2026-12-01, browser |
| Pan head screw, cross recess H, M2 × 6, stainless A2: chestpiece adapter | ISO 7045 M2×6 A2 | 2 | 1 pack | [Schraubenhimmel S2-704502006K](https://www.schraubenhimmel.de/schrauben/linsenkopf/metrisch-kreuzschlitz/87286/iso-7045-edelstahl-a2-m-2x6-linsenschrauben-metrisch-mit-kreuzschlitz-h-kleinpaket) | 4.72 € gross per 200 | 3–5 working days | 2026-12-01, browser |
| Display screw, M2 × 6, hexalobular socket, super ultra low head 0.5 mm, head Ø4.0, stainless (SUSXM7, equivalent to SUS304): through the plain holes H6–H9 of the PCB from the bottom | NBK SETS-M2-6 | 4 | 1 pack of 20 | [NBK SETS-M2](https://www.nbk1560.com/en-US/products/specialscrew/nedzicom/lowsmallheadscrew/SETS/SETS-M2/) | not shown: the NBK site was in maintenance; NBK's listing gives US$21.67 per pack of 20 | not shown | 2026-12-12, browser (site in maintenance), search listing |
| Thermal gap pad, 1.0 mm (0.040 in), 1.0 W/(m·K), Shore 00 5, 6 kV, one side tacky, sheet 8 × 16 in: a 4 × 4 mm piece between U14 and the cell | Bergquist GAP PAD TGP 1000VOUS, GPVOUS-0.040-01-0816 | 1 piece | 1 sheet | [Mouser 951-GPVOUS-40-01-816](https://www.mouser.de/en/ProductDetail/Bergquist-Company/GPVOUS-0.040-01-0816?qs=N2Tevpb%252Bvob8evOH0LOBdA%3D%3D) | 28.08 € per sheet | not reported by the Part-DB API | 2026-12-12, Part-DB API |
| Heat-set insert M2.5, 5.7 mm, pack of 70 | ruthex RX-M2.5x5.7 (GE-M25x57-001) | battery cover and PCB | 1 pack | [ruthex](https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-5-70-stuck-rx-m2-5x5-7-messing-gewindebuchsen), [3DJake](https://www.3djake.de/ruthex/gewindeeinsatz-m25-70-stueck) | 8.99 € gross at both | In stock at both | 2026-12-01, browser |
| Heat-set insert M2, 4 mm, pack of 70 | ruthex RX-M2x4 (GE-M2x04-001) | small housing parts | 1 pack | [ruthex](https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-70-stuck-rx-m2x4-messing-gewindebuchsen), [3DJake](https://www.3djake.de/ruthex/gewindeeinsatz-m2-70-stueck) | 8.99 € gross at both | In stock at both | 2026-12-01, browser |
| Silicone sheet, 1.0 mm, 40 Shore A, transparent: acoustic gasket, cut as a Ø6.0 / Ø2.5 ring | KE 1744100001 | 1 ring | 1 m² (minimum order) | [Kahmann & Ellerbrock 1744100001](https://www.ke.de/SILIKONPLATTE-TRANSPARENT-QUAL.-40-SHORE-1-MM-DICK-1200-MM-BREIT/1744100001) | 46.30 € net per m² | 1 day, subject to prior sale | 2026-12-01, browser |
| Instant adhesive, ethyl cyanoacrylate for plastics and elastomers, 20 g: gasket into the adapter, support pad onto the housing | Loctite 406 | a drop each | 1 bottle | [Reichelt LOCTITE 406 20GR](https://www.reichelt.com/de/en/shop/product/loctite_406_instant_adhesive_20_g_for_plastics-94944) | 29.99 € gross | Limited stock, 1–2 business days | 2026-12-01, browser |
| Primer for instant adhesives on low-energy surfaces, 10 g: the silicone gasket before bonding | Loctite SF 770 (770, 10G) | a film on the gasket | 1 bottle | [RS 208-6163](https://de.rs-online.com/web/p/primer-aktivatoren-debonder/2086163) | 69.69 € net, 82.93 € gross | 59 in stock | 2026-12-01, browser |
| Polyimide film tape, one-sided, 18 mm × 33 m: pull tab under the cell | CELLCON PA-N163 | one strip | 1 roll | [Reichelt PMB 18-33](https://www.reichelt.com/de/en/shop/product/polyimide_film_tape_one-sided_18_mm_33_m-152967) | 28.90 € gross | In stock, 1–2 business days | 2026-12-01, browser |

- The distance from the status LED to the housing surface sets the light-pipe length. Three of
  each length cover the prototypes until the housing fixes one.
- The PLP2 has one verified source: TME and DigiKey did not load in the browser (bot check).
- The display screws replace the ISO 7046-1 countersunk screws: the PCB has plain Ø2.2 holes at H6–H9
  without countersink, and the 0.5 mm head stays inside the space under the board. The screw is
  NBK's catalogue part; its page did not load on 2026-12-12, so price and stock are to be confirmed
  with NBK or a distributor of NBK before the order.
- The gap pad (Henkel, *Technical Data Sheet BERGQUIST GAP PAD TGP 1000VOUS*, July 2020,
  https://www.mouser.com/datasheet/2/48/TGP_1000VOUS_EN-1534519.pdf) fills the 0.70 to 1.0 mm between
  the temperature switch U14 on the bottom of the PCB and the cell. One sheet covers every device.
- The polyimide tape of this table also relieves the display harness at the J4 pads: a strip over
  the wires beside the pads.
- Loctite 406 bonds the TPU pad and the PETG directly. On the silicone gasket it needs the SF 770
  primer: for Loctite 401 on silicone rubber, Henkel measures about three times the shear strength
  with the primer, and rates primed instant adhesives high on silicone ([Henkel LT-2662A](https://dm.henkel-dam.com/is/content/henkel/lt-2662a-brochure-design-guide-for-bonding-rubber-and-thermoplastic-elastomers-volume-3-2011), pp. 62–63).

## Printing

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| PETG filament, 1.75 mm, gray, 1 kg on a spool | Bambu Lab PETG Basic Gray (30107); 3DJake BL-G00-D00-1.75-1000-SPL, GTIN 6937285509734 | housing, battery cover, adapter | 1 spool | [Bambu Lab EU Store](https://eu.store.bambulab.com/products/petg-basic?id=703100873995440170), [3DJake](https://www.3djake.de/bambu-lab/petg-basic-gray-1) | 18.99 € gross at both (refill without spool 15.99 €) | In stock at both | 2026-12-01, browser |
| PETG filament, 1.75 mm, translucent, 1 kg on a spool: Start/Stop cap with its ring light guide | Bambu Lab PETG Translucent | Start/Stop cap | 1 spool | [Bambu Lab EU Store](https://eu.store.bambulab.com/products/petg-translucent) | 16.99 € (list price) | Ships from the DE warehouse in 1–3 business days | 2026-12-01, browser |
| TPU filament, 95A, 1.75 mm, 1 kg on a reusable spool: chestpiece support pad | Bambu Lab TPU 95A HF | support pad | 1 spool | [Bambu Lab EU Store](https://eu.store.bambulab.com/products/tpu-95a-hf) | 20.99 € (was 34.99 €) | Ships from the DE warehouse in 1–3 business days | 2026-12-01, browser |

- The TPU 95A of the chestpiece pad feeds from the external spool holder, because the AMS does not feed TPU.
- The resistance of PETG to the disinfectants in the instructions for use is checked in
  verification.

## Test equipment

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| USB 2.0 cable, USB-C to USB-C, 1 m | StarTech USB2CC1M | – | 1 | [Reichelt ST USB2CC1M](https://www.reichelt.de/de/de/shop/produkt/usb_2_0_kabel_usb-c_auf_usb-c_1_m-280354), [Mouser 16-USB2CC1M](https://www.mouser.de/en/ProductDetail/StarTech/USB2CC1M?qs=PBDs2xEllI%2FqJouZ9nfp0Q%3D%3D) | Reichelt 16.00 € gross; Mouser 15.52 € | Reichelt in stock, 1–2 days; Mouser 7 in stock | 2026-12-01, browser (Reichelt), Part-DB API (Mouser) |
| USB 2.0 cable, USB-A to USB-C, 1 m | Delock 83600; StarTech USB2AC1M at Mouser | – | 1 | [Reichelt DELOCK 83600](https://www.reichelt.de/de/de/shop/produkt/usb_2_0_kabel_c_stecker_auf_a_stecker_1_m-155778), [Mouser 16-USB2AC1M](https://www.mouser.de/en/ProductDetail/StarTech/USB2AC1M?qs=PBDs2xEllI9tX08wAjyuEw%3D%3D) | Reichelt 4.49 € gross; Mouser 15.21 € | Reichelt in stock, 1–2 days; Mouser 64 in stock | 2026-12-01, browser (Reichelt), Part-DB API (Mouser) |
| Closed headphones, 32 Ω, 3.5 mm plug | Sennheiser HD 200 PRO (507182) | – | 1 | [Thomann 467697](https://www.thomann.de/de/sennheiser_hd_200_pro.htm) | 65 € gross | In stock, 1–3 working days | 2026-12-01, browser |
| Digital caliper, 150 mm, outside, inside and depth, only if none is at hand | Toolland 3472B | – | 0 or 1 | [Reichelt VEL 3472B](https://www.reichelt.de/de/de/shop/produkt/messschieber_analog_digital_150_mm_edelstahl-295641) | 33.69 € gross | Remaining stock, 1–2 days | 2026-12-01, browser |

- A USB-C host supplies VBUS only when the device's CC pull-downs are present, so the C-to-C cable
  checks them; the A-to-C cable powers and flashes the device from any USB-A port.
- The headphones put a 32 Ω load on the jack; the TLV320DAC3100 is rated down to 16 Ω.
- The caliper measures the chestpiece stem for the adapter collar.

## PCB parts JLCPCB does not place

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| Illuminated tactile switch, red LED, 6 × 6 mm, through hole: Start/Stop SW1 | E-Switch TL1240RQ | 1 | 5 | [Mouser 612-TL1240RQ](https://www.mouser.de/en/ProductDetail/E-Switch/TL1240RQ?qs=QtyuwXswaQjd0wNrraqViw%3D%3D) | 1.82 € (1.57 € from 10) | not reported by the Part-DB API | 2026-12-12, Part-DB API |
| Cell temperature sensor RT2, primary source: leaded NTC, 10 kΩ ±1 %, B25/100 3988 K ±1 % (R/T characteristic 8016), epoxy bead Ø2.41 × 6.5 mm, PTFE-insulated AWG 30 leads, 50 ± 2 mm | TDK B57861S0103F040 | 1 | 5 | [LCSC C209896](https://www.lcsc.com/product-detail/C209896.html), [DigiKey 495-2142-ND](https://www.digikey.de/en/products/detail/tdk/B57861S0103F040/739889), [Mouser 871-B57861S103F40](https://www.mouser.de/en/ProductDetail/TDK/B57861S103F40?qs=0ZUpllj3bsYBsLazG4nl4A%3D%3D) | LCSC US$0.48 (US$0.38 from 10); DigiKey 1.81 € (1.53 € from 10); Mouser 1.55 € (1.48 € from 10) | LCSC 10,607 in stock; DigiKey 10,492 in stock, active; Mouser not reported by the Part-DB API | 2026-12-12, LCSC API, browser (DigiKey), Part-DB API (Mouser) |
| Cell temperature sensor RT2, second source: leaded NTC, 10 kΩ ±1 %, B25/50 3936 K ±1 %, bead Ø1.2, 50 mm | Murata NXFT15XV103FEAB050 | (1) | (5) | [Mouser 81-NXFT15XV103FEAB50](https://www.mouser.de/en/ProductDetail/Murata-Electronics/NXFT15XV103FEAB050?qs=xZ%2FP%252Ba9zWqbQfamskXKgcw%3D%3D), [LCSC C3153928](https://www.lcsc.com/product-detail/C3153928.html) | Mouser 0.462 € (0.350 € from 10); LCSC US$0.21 | Murata ended production (DigiKey: obsolete, end-of-life notice of 2025-09-01, none in stock); LCSC 0; Mouser not reported by the Part-DB API | 2026-12-12, Part-DB API (Mouser), LCSC API, browser (DigiKey) |
| JST PH header, 2 positions, vertical, through hole: cell connector J3, body on the bottom side | JST B2B-PH-K-S(LF)(SN) | 1 | 5 | [LCSC C131337](https://www.lcsc.com/product-detail/C131337.html), [Mouser 306-B2BPHKSLFSNPP](https://www.mouser.de/en/ProductDetail/JST-Commercial/B2B-PH-K-SLFSN?qs=cdbOS8ANM9AlozzPlOt72g%3D%3D) | LCSC US$0.032 from 20; Mouser 0.107 € (0.089 € from 10) | LCSC 102,920 in stock; Mouser not reported by the Part-DB API | 2026-12-12, LCSC API, Part-DB API (Mouser) |
| Temperature switch U14, SOT-563, bottom side, soldered by hand | TI TMP390A2DRLR | 1 | 5 | [LCSC C5219772](https://www.lcsc.com/product-detail/C5219772.html), [Mouser 595-TMP390A2DRLR](https://www.mouser.de/en/ProductDetail/Texas-Instruments/TMP390A2DRLR?qs=T3oQrply3y%252BRdjD88wD%252Bdw%3D%3D) | LCSC US$0.42 (US$0.33 from 10); Mouser 0.764 € (0.595 € from 10) | LCSC 33,591 in stock; Mouser not reported by the Part-DB API | 2026-12-12, LCSC API, Part-DB API (Mouser) |
| Display: 1.28 inch round LCD module, 240 × 240, GC9A01A, with its PH2.0 8-pin cable; the wires are soldered to the pads J4 | Waveshare 1.28inch LCD Module (SKU 19192) | 1 | 3 | [Waveshare](https://www.waveshare.com/1.28inch-lcd-module.htm) | US$14.99 (US$14.59 from 10) | not stated on the page | 2026-12-12, browser |
| Display harness wire, 30 AWG, silver-plated copper, silicone insulation Ø0.81 mm: eight single wires of 16.0 ± 0.3 mm between the joints | Cooner Wire AS155-30 | 8 × 16 mm | 1 length | [Cooner Wire AS155](https://www.coonerwire.com/as155-silicone-wire/) | by quotation | by quotation | 2026-12-12, browser |

- RT2 decides the charge temperature limits on the charger's TS input. Both sources follow the same
  resistance-temperature curve: TDK's characteristic 8016 gives R(0 °C) / R25 = 3.265, R(50 °C) / R25 =
  0.3603 and R(60 °C) / R25 = 0.2488 (TDK, *B57861S* data sheet, March 2013, p. 7), Murata's XV table
  32.747 kΩ, 3.601 kΩ and 2.488 kΩ at 10 kΩ (Murata, *NTC Thermistors*, Cat. No. R44C-6, 2015-04-30,
  NXFT15XV103 table, https://datasheet.lcsc.com/datasheet/pdf/b9c7b6519a004e1695126648bb954e45.pdf?productCode=C98099,
  accessed 2026-12-12; the same values as the NXRT15XV103 table of Cat. No. R44E-15, p. 30). With the charger's TS thresholds and both tolerances of ±1 %, TS stops charging between 1.9
  and 6.3 °C and between 50.8 and 58.8 °C with the TDK part, and between 2.0 and 6.4 °C and between
  50.8 and 58.8 °C with the Murata part. NTCs with B25/50 = 3380 K (Murata NXFT15XH103) move the limits to −1.7…3.3 °C and 55.4…65.0 °C and do not fit.
- The TDK bead is Ø2.41 × 6.5 mm, twice the Murata bead's diameter; it is taped flat to the cell in
  the same place. Its AWG 30 leads end in 6 ± 1 mm stripped wire, which the 1.5 × 3.0 mm wire pads take
  as they take the Murata leads; the bare ends are shortened to the 3 mm of the pads. The BOM names the TDK
  part; the Murata part replaces it one for one.
- SW1 is not in JLCPCB's part library (LCSC C6881018), and the capped variant TL1240RQ1JCLR (C6284896)
  has no stock. The assemblable TL1240GQ (C6284894) has a green LED and changes the button colour.
- U14 is the one surface-mount part on the bottom side; it is soldered by hand so that the order needs
  no second assembly side. LCSC ships it with the JLCPCB order.

### Parts of the JLCPCB order

Every LCSC number of the release BOM is checked against JLCPCB's part library for the manufacturer
part and stock (`Product/hardware/kicad/generator/jlcpcb_parts.py`, result in
`Product/hardware/kicad/jlcpcb-parts.json`). The parts that changed in the board's review and the
ones with little stock, checked on 2026-12-12 (JLCPCB parts API):

| Designators | MPN | JLCPCB part | Library | JLCPCB stock | Note |
|---|---|---|---|---|---|
| U17 | TPS3420DDRYR | C1848416 | extended | 5 | LCSC 0. Five boards need five parts plus JLCPCB's attrition spares; confirm the allocation or consign the part before the order |
| E1, E2 | Alps Alpine EC05E1220401 | C116648 | extended | 7,468 | placed by JLCPCB |
| RT1 | Murata NCP15XV103J03RC | C98099 | extended | 223 | board NTC, alternative to RT2 |
| D4 | MDD SMF6.0A | C123790 | extended | 65,450 | VBUS surge clamp |
| U2 | ST USBLC6-2SC6Y | C2969755 | extended | 1,766 | USB ESD protection |
| FB3, FB4 | Murata BLM15AX601SN1D | C76886 | extended | 6,568 | headphone output beads |
| R23, R24 | UNI-ROYAL 0402WGF2201TCE, 2.2 kΩ | C25879 | basic | 3,041,931 | I2C pull-ups |
| R76, R77 | UNI-ROYAL 0402WGF470JTCE, 47 Ω | C25118 | extended | 949,961 | microphone clock and word-select series resistors |
| R78 | UNI-ROYAL 0402WGF1001TCE, 1 kΩ | C11702 | basic | 23,892,428 | in series with C13 |
| R17, R40 | UNI-ROYAL 0402WGF0000TCE, 0 Ω | C17168 | basic | 14,902,430 | links |
| C29 to C32 | — | — | — | — | footprints only, not placed |

The main parts of [component-assessment.md](../requirements/component-assessment.md) are all in
JLCPCB's part library with stock for the order (2026-12-12), U17 with the limit above.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
