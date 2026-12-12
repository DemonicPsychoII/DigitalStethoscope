# DigitalStethoscope: ordering list

These are the parts the owner buys directly to build the product device and three prototypes.
JLCPCB assembles the rigid 4-layer PCB and buys every part that sits on it through LCSC;
the PCB BOM lists those parts. This list adds the PCB parts that JLCPCB cannot place, so they
are soldered by hand after assembly.

Quantities: **per device** is what one device contains. **3 prototypes** is the quantity to
order for three devices, including the spares named in the notes. A pack counts as one.

Prices are per unit or per pack, as the shop showed them on 2026-12-01. "net" excludes and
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
| Heat-set insert M2.5, 5.7 mm, pack of 70 | ruthex RX-M2.5x5.7 (GE-M25x57-001) | battery cover and PCB | 1 pack | [ruthex](https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-5-70-stuck-rx-m2-5x5-7-messing-gewindebuchsen), [3DJake](https://www.3djake.de/ruthex/gewindeeinsatz-m25-70-stueck) | 8.99 € gross at both | In stock at both | 2026-12-01, browser |
| Heat-set insert M2, 4 mm, pack of 70 | ruthex RX-M2x4 (GE-M2x04-001) | small housing parts | 1 pack | [ruthex](https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-70-stuck-rx-m2x4-messing-gewindebuchsen), [3DJake](https://www.3djake.de/ruthex/gewindeeinsatz-m2-70-stueck) | 8.99 € gross at both | In stock at both | 2026-12-01, browser |
| Silicone sheet, 1.0 mm, 40 Shore A, transparent: acoustic gasket, cut as a Ø6.0 / Ø2.5 ring | KE 1744100001 | 1 ring | 1 m² (minimum order) | [Kahmann & Ellerbrock 1744100001](https://www.ke.de/SILIKONPLATTE-TRANSPARENT-QUAL.-40-SHORE-1-MM-DICK-1200-MM-BREIT/1744100001) | 46.30 € net per m² | 1 day, subject to prior sale | 2026-12-01, browser |
| Instant adhesive, ethyl cyanoacrylate for plastics and elastomers, 20 g: gasket into the adapter, support pad onto the housing | Loctite 406 | a drop each | 1 bottle | [Reichelt LOCTITE 406 20GR](https://www.reichelt.com/de/en/shop/product/loctite_406_instant_adhesive_20_g_for_plastics-94944) | 29.99 € gross | Limited stock, 1–2 business days | 2026-12-01, browser |
| Primer for instant adhesives on low-energy surfaces, 10 g: the silicone gasket before bonding | Loctite SF 770 (770, 10G) | a film on the gasket | 1 bottle | [RS 208-6163](https://de.rs-online.com/web/p/primer-aktivatoren-debonder/2086163) | 69.69 € net, 82.93 € gross | 59 in stock | 2026-12-01, browser |
| Polyimide film tape, one-sided, 18 mm × 33 m: pull tab under the cell | CELLCON PA-N163 | one strip | 1 roll | [Reichelt PMB 18-33](https://www.reichelt.com/de/en/shop/product/polyimide_film_tape_one-sided_18_mm_33_m-152967) | 28.90 € gross | In stock, 1–2 business days | 2026-12-01, browser |

- The distance from the status LED to the housing surface sets the light-pipe length. Three of
  each length cover the prototypes until the housing fixes one.
- The PLP2 has one verified source: TME and DigiKey did not load in the browser (bot check).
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

## PCB parts JLCPCB cannot place

| Item | MPN | Per device | 3 prototypes | Shop links (verified) | Price | Availability | Verified |
|---|---|---|---|---|---|---|---|
| Illuminated tactile switch, red LED, 6 × 6 mm, through hole: Start/Stop | E-Switch TL1240RQ | 1 | 5 | [Mouser 612-TL1240RQ](https://www.mouser.de/en/ProductDetail/E-Switch/TL1240RQ?qs=QtyuwXswaQjd0wNrraqViw%3D%3D) | 1.82 € (1.57 € from 10) | 925 in stock | 2026-12-01, Part-DB API |
| Rotary encoder, 12 detents, vertical, through-shaft: volume wheels E1 and E2 | Alps Alpine EC05E1220401 | 2 | 6 | [Mouser 688-EC05E1220401](https://www.mouser.de/en/ProductDetail/Alps-Alpine/EC05E1220401?qs=4nKZKRgDHlnz4tg9Nkc0sQ%3D%3D) | not reported by the Part-DB API | JLCPCB lists C116648 with stock 0 | 2026-12-01, Part-DB API (Mouser), JLCPCB parts API |

- JLCPCB's part library does not list TL1240RQ (LCSC C6881018), and the capped variant
  TL1240RQ1JCLR (C6284896) has stock 0. The switch is soldered by hand after assembly.
- Assemblable alternative: TL1240GQ, the same switch with a green LED, JLCPCB C6284894, 35 in
  stock, US$5.88, wave-soldered. It changes the button colour.
- The EC05E1220401 encoders are SMT parts. JLCPCB places them from consigned stock, or they are
  soldered by hand after assembly.

### Check of the other PCB parts

The main PCB parts of [component-assessment.md](../requirements/component-assessment.md) below are
in JLCPCB's part library with stock for the PCBA order (JLCPCB parts API, 2026-12-01; TMP390A2DRLR
and the round-2 parts 2026-12-03), except the encoders, listed above. All of them are surface-mount parts.

| MPN | JLCPCB part | Library | JLCPCB stock | Assembly |
|---|---|---|---|---|
| ESP32-S3-WROOM-1-N16R8 | C2913202 | extended | 26,766 | SMT |
| MMICT5848-00-012 (T5848) | C20344623 | extended | 254 | SMT |
| TPS7A2018PDBVR | C963430 | extended | 34,049 | SMT |
| SN74AXC4T774RSVR | C1849454 | extended | 4,736 | SMT |
| TCA6416ARTWR | C182336 | extended | 28,131 | SMT |
| TPS3420DDRYR | C1848416 | extended | 9 | SMT; confirm JLCPCB's allocation before the order |
| TLV320DAC3100IRHBR | C179677 | extended | 787 | SMT |
| BQ25185DLHR | C19725033 | extended | 4,675 | SMT |
| TPS63802DLAR | C2845237 | extended | 10,772 | SMT |
| MAX17048G+T10 | C2682616 | extended | 29,225 | SMT |
| USB4105-GF-A | C3020560 | extended | 2,095 | SMT |
| SJ-3524-SMT-TR | C20182907 | extended | 1,103 | SMT |
| EC05E1220401 (×2) | C116648 | extended | 0 | consigned or hand-soldered |
| JS203011SCQN | C2799350 | extended | 1,704 | SMT |
| TMP390A2DRLR | C5219772 | extended | 33,850 | hand, bottom side (U14) |

LCSC shows stock 0 for USB4105-GF-A, while JLCPCB's own stock of 2,095 covers the PCBA order.

These parts are soldered by hand after assembly and are bought separately; their distributors are
not checked here:

| Item | MPN | Per device | Use |
|---|---|---|---|
| JST PH header, 2 positions, vertical, through hole | B2B-PH-K-S(LF)(SN) | 1 | cell connector J3, body on the bottom side |
| Murata leaded NTC, 10 kΩ, B25/50 3380 K, 50 mm leads | NXFT15XH103FEAB050 | 1 | cell temperature sensor RT2, taped to the cell |
| Waveshare 1.28inch LCD Module with its PH2.0 8-pin cable | 1.28inch LCD Module | 1 | display; cable wires soldered to J5 |

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
