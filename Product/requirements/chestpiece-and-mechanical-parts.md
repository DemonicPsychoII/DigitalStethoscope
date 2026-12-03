# DigitalStethoscope: chestpiece and mechanical parts with dimensions

Research for the product housing and chestpiece adapter (Fusion). All sources accessed 2026-11-30.
Numbers in brackets point to the source list at the end. Marks used in tables:

- **[src]**: the dimension is printed by the cited source (datasheet, manufacturer page, or catalogue).
- **[drw]**: read from a datasheet drawing by me. Check it against the 3D model or a sample.
- **[dist]**: given by a distributor listing only, not by the manufacturer.
- **[unv]**: unverified, or no source gives it. **Measure it on a sample.**

LCSC prices are in USD from LCSC's product API on 2026-11-30.

---

## Chestpiece

### What the market offers

Stethoscope makers sell their chestpieces as spare parts. None of the sources found publishes
**stem dimensions, chestpiece height or a drawing/STEP model** for a chestpiece. The only
published stem figure is a typical conventional stem of 3/16 in (≈4.8 mm) outer diameter
from an electronic-stethoscope patent [9]. DIY and patent couplers use 5–6.35 mm inner-diameter
bores [10][11]. **For every candidate below, stem outer diameter, stem length, bore, overall
height and the tubing attachment must be measured on a sample.** Stems are press-fit into the
tubing ("the tubing slips over the stem" [12]). None of the sources describes a threaded stem
or a barb.

| # | Candidate | Head | Material | Diaphragm Ø | Bell Ø | Other dimensions | Weight | Docs | Price / MOQ | Where |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Riester 13231** double-head chest-piece for duplex® 2.0 (spare part) [1][2] | Dual | Stainless steel (13230 = aluminium, 13232 = black aluminium) [1] | 44 mm (catalogue spec and spare membrane 13236 Ø44 mm) [1]. riester.de gives 46 mm [2]. **Conflict: measure** | 34 mm [2] [src] | Non-chill rims: 13240 Ø52 mm on the membrane side, 13241 Ø38 mm on the bell side [1] [src]. Overall Ø ≈ 52 mm (my inference from the rim). Height, stem: [unv] | Complete stethoscope 151 g (steel) / 97 g (alu) [1][2]. Head alone [unv] | Latex-free [1]. CNC-machined, QM to ISO 9001, "Quality made in Germany" [1]. ISO 13485, CE, material declaration and ISO 10993: not found [unv] | 13231 alone: listed at Amazon.de as currently unavailable [3]. Complete duplex 2.0 with stainless-steel chestpiece: €56.27 (MBS) and €57.94 (Praxisdienst), net, in stock [4] | Riester dealers; in Germany as the complete duplex 2.0 [4]. Sold to "All except US" [2] |
| 2 | **ADC Adscope 603 chestpiece 603-01xx** (603-01BK black, 603-01G gray, …) [5][6] | Dual | Surgical stainless steel [5] | 1¾ in = 44.5 mm [5] [src]. ADC's 613 page says 1⅞ in for the same chestpiece [7]. **Conflict: measure** | 1⅜ in = 34.9 mm [5] [src] | Height, stem: [unv] | 3.1 oz = 87.9 g [6] [dist] | Not made with natural rubber latex [5]. ADC holds ISO 13485:2016 under MDSAP and states this supports its CE marking [8]. ADC makes OEM and private-label products [13]. Material declaration and ISO 10993: [unv] | US$39.95 (Medex Supply) and US$32.39 (MFI Medical) for 603-01BK [6] | US retailers (Medex Supply, MFI Medical). EU distributor: not found. OEM inquiry to ADC (Hauppauge NY; plants supervised in Taipei and Ningbo [13]) |
| 3 | **GIMA 32656** double head; **GIMA 32655** single head [14][15] | Dual / single | Not stated on the GIMA page [unv] | GIMA lists a 44 mm spare diaphragm in the same spare-part category [15] [dist] | [unv] | [unv] | 32655: 10 g per Amazon.de [15]. Implausible for a metal head [unv] | Product page has no material, dimension or certificate data; a data sheet is linked but was not retrievable (HTTP 500) [14] | Sold per piece, minimum order 10, stock 295 [14]. Price: login only [unv] | GIMA S.p.A., Italy (EU distributor) |
| 4 | **Spirit Medical** (Taiwan), OEM/ODM based on CK-S601PF [16][17][18] | Dual | Stainless steel per most listings; some list zinc alloy [16] | 47 mm (1.9 in) [16] [dist] | [unv] | [unv] | Complete stethoscope 150 g [16] | Spirit says it gained ISO 13485 in 2003 and Taiwan GMP in 2005 [17]. Current certificate: [unv]. Offers OEM/ODM/OBM [17] | On request | OEM inquiry: info@spiritmedical.com.tw [17] |
| 5 | **Chinese OEM factories** (Made-in-China) [19][20][21] | Single/dual | "Stainless steel" claimed; ALL PRO describes zinc alloy chrome-plated heads under a "stainless" title [19] | Adult ≈47 mm, child 37–38 mm (Ningbo Jumbo) [22] [dist] | [unv] | [unv] | [unv] | Claim CE + ISO 13485. Greetmed and Finermed cite ISO 13485:2003, an outdated edition [20][19] | Greetmed sells loose chest pieces as accessories, MOQ 5000 [20]. Complete stethoscopes US$0.66–6.80 with MOQs of 100–3000 [21][22] | Greetmed (Zhejiang), Caretek, Yangzhou Easier Way, Weheremedical (accepts samples/small orders) [21] |

**Littmann (Solventum/3M):** the brief assumed Littmann sells only diaphragms and rims. That is
**not confirmed**. Littmann's US store lists separate "Chestpiece Assembly" products, e.g.
LIT-CPA-CLSIISE-GRY and LIT-CPA-SLCT-BLK [23]. The category page returned 404 on 2026-11-30, so
price and availability are [unv]. EU availability is [unv]. Littmann spare-parts kits hold
diaphragms, rims, non-chill bell sleeves and eartips, e.g. kit 40016 for Classic III and
Cardiology IV [24]. Littmann's tunable diaphragm and Classic stem are proprietary. No source
shows Littmann supplying OEM device makers. Not recommended.

**MDF Instruments:** sells only complete stethoscopes. Its Free-Parts-for-Life programme covers
diaphragms, rims, non-chill rings and eartips, not the chestpiece [25]. No standalone
chestpiece part was found. Not a candidate.

**Heine, Kawe, Erka:** not researched in depth in this pass. No standalone chestpiece offer
came up in the searches.

### Spare diaphragms

| Candidate | Spare diaphragm | Source |
|---|---|---|
| Riester duplex 2.0 | Membrane 13236 Ø44 mm, printed, pack of 10. Non-chill rims 13240 / 13241 | [1] |
| ADC 603 | Diaphragm 600-03N(G), retaining ring 602-02GN, non-chill ring 603-04G | [5] |
| GIMA | 44 mm diaphragm in the spare-parts category | [15] |
| MDF | Free diaphragms and rims for life | [25] |

### Coupling to the MEMS microphone

- The TDK T5848 has a 0.375 mm acoustic port. TDK recommends a 0.5–1 mm PCB sound hole aligned
  with it [26]. The ICS-43434 is a bottom-port part of the same package size (port size [unv]:
  its datasheet download failed).
- The adapter collar must therefore narrow the stem bore (≈4–6 mm, to be measured) to a
  0.5–1 mm hole at the microphone PCB with an airtight seal. The air volume between the
  diaphragm and the microphone membrane changes the frequency response. The mechanical README
  already requires an acoustic test for each adapter revision.
- The concept fixes the head on a collar. A **rotating dual head** has an internal valve that
  selects the bell or the diaphragm. On the device, that valve must be locked in the diaphragm
  position, or a **single head** used, so that the user cannot switch to the closed side. For
  heart sounds, the standard adult diaphragm of ~44 mm covers the 20–500 Hz range. A bell adds
  nothing once the head is fixed.
- Biocompatibility: the diaphragm and the non-chill ring touch intact skin. ISO 10993-1 requires
  a biological evaluation for that contact category, normally with ISO 10993-5 cytotoxicity,
  ISO 10993-10 sensitisation and ISO 10993-23 irritation data or an equivalent rationale. None
  of the suppliers publishes those reports, so the series supplier must provide material
  declarations and test reports by contract.

### Recommendation

- **Prototyping: Riester 13231**, plus one **ADC 603-01** for comparison. German dealers stock the
  complete duplex 2.0 with this head, and Riester documents its spare membranes and rims. It is
  latex-free and machined in Germany. Its 44 mm adult diaphragm fits the heart-sound band. The
  ADC 603-01 costs under US$45 and documents its diaphragm and bell sizes. Measuring both
  settles the diaphragm-Ø conflicts and gives real stem dimensions for the adapter collar.
  Order the spare membranes (13236 / 600-03N) at the same time, because the adapter tests wear
  them out.
- **Series: OEM agreement with ADC** (ISO 13485:2016 under MDSAP, existing OEM and private-label
  business, documented part numbers for every chestpiece part). Ask ADC for a drawing or STEP
  model, the materials, an ISO 10993 biological evaluation of the diaphragm and non-chill ring,
  REACH/RoHS declarations and a single-head or locked-valve variant. Second source: Spirit
  Medical (OEM/ODM, Taiwan). Chinese factories only after an ISO 13485:2016 certificate check
  and a supplier audit; their "stainless steel" claims conflict with the listings.

---

## Other parts

| Function | Part (MPN) | Supplier, order no., price | Key data | Source |
|---|---|---|---|---|
| **Cell, option A: protected LiPo pack** | Jauch **LP103450JH+PCM+PTC+2 WIRES 70MM** (Jauch no. 246520) | DigiKey; Endrich (EU). Price [unv] | 3.7 V, 1900 mAh min. Built-in PCM (overcharge 4.28 V, overdischarge 3.00 V in the current revision). UN 38.3: yes. IEC 62133-2:2017: compliant. 35 g. Three datasheet revisions with different PCM thresholds exist, so order a fixed revision | [27][28][29] |
| **Cell, option B: 18650** | Molicel **INR-18650-P28A** | NKON (NL), Akkuteile (DE). Mouser and LCSC do not list bare 18650 cells | 2800 mAh typ., 3.6 V. NKON provides the datasheet, MSDS, UL 1642 certificate and UN 38.3 report. IEC 62133-2: [unv]. **Unprotected**: protection needs to be on the PCB | [30][31] |
| Battery holder (option B) | Keystone **1042** (SMD) / **1043** (THT) | Mouser 534-1042, 534-1043; Reichelt | Nylon 46, UL 94V-0. Length 86 mm (1042) vs 77 mm (1043), which likely includes the SMD tabs [dist] | [32][33] |
| Pack connector (option A) | JST **B2B-PH-SM4-TB(LF)(SN)** | LCSC C160352 | 2-pin, 2 mm pitch, vertical SMD top entry on the PCB bottom, mates with the PHR-2 plug of the pack | [34] |
| **3.5 mm jack with tip switch** | Same Sky (CUI) **SJ-3524-SMT-TR** | LCSC C20182907, $0.84 @ 10, stock 1106. Mouser 490-SJ-3524-SMT-TR | Stereo, right angle SMT, tip switch on pin 4, 1 A 12 V, 5000 cycles | [35][36] |
| (not recommended) | SHOU HAN **PJ-313D** | LCSC C668608, $0.08 @ 50 | **Its drawing shows only 3 terminals (A, B, C) and no detect switch.** | [37] |
| **USB-C 16-position receptacle** | GCT **USB4105-GF-A** | Mouser 640-USB4105-GF-A. LCSC C3020560 (stock 0) | USB 2.0, SMT top mount, 5 A VBUS, 20,000 cycles | [38] |
| USB-C alternative | HRO **TYPE-C-31-M-12** | LCSC C165948, $0.149 @ 50, stock 356440 | 16 contacts, SMD, 5 A, 20 V, 10,000 cycles | [39] |
| **DP3T slide switch, top actuated** | C&K **JS203011SCQN** | LCSC C2799350 | DP3T, three positions with a positive detent, travel 2.0 per position, SMT gull-wing terminals, no part below the PCB | [53] |
| (not recommended) | C&K OS103011MS8QP1 | LCSC C221831, Mouser 611-OS103011MS8QP1 | SP3T on-on-on, 0.1 A 12 V DC, 10,000 cycles. Its vertical PC pins reach through the PCB into the cell bay below the switch | [40][41] |
| **Start/Stop, illuminated tactile** | E-Switch **TL1240RQ** (red LED; cap options 1J/2J) | Mouser 612-TL1240RQ. LCSC C6881018 (stock 0) | 160 ± 50 gf, travel 0.25 mm, 100,000 cycles, separate LED leads | [42][43] |
| Light pipes (status, charge) | Bivar **PLP2-xxx** (3 mm, e.g. PLP2-125; -xxx = length in thousandths of an inch) | Mouser 749-PLP2-125 and other lengths | Clear polycarbonate, press-fit panel mount | [44][45] |
| **BOOT / RESET** | XKB **TS-1187A-B-A-B** | LCSC C318884, $0.015 @ 200, stock 269180 | SMD, 1.6 N, 100,000 cycles | [46] |
| Battery-door screw | ISO 7045 **M2.5 × 6** pan head, PH1, A2 stainless | Any fastener distributor (commodity, standard-defined) | — | [47] |
| Heat-set inserts | ruthex **RX-M2.5x5.7** (door, PCB); **RX-M2x4** (small parts) | Reichelt, ruthex.de, 3DJake | Lead-free brass, for thermoplastics. CAD data on ruthex.de | [48][49] |

### Recommendations per item

- **Cell: option A, Jauch LP103450JH with PCM**, ordered as a fixed revision with a JST PH
  connector on its leads. It is a defined spare part with its own protection, UN 38.3 and
  IEC 62133-2 statements from the maker. The user unplugs it after removing the battery cover
  without special tools, which the EU Battery Regulation requires. An 18650 in a Keystone 1042
  is easier to swap. But any 18650 the user buys would fit, the cell has no protection of its
  own, and the IEC 62133-2 status of the P28A is not confirmed.
- **Jack: SJ-3524-SMT-TR.** It has the tip switch the TLV320DAC3100 headphone detect needs.
  The PJ-313D found at LCSC has none.
- **USB-C: USB4105-GF-A** for the EU/Mouser supply chain and its full drawing. TYPE-C-31-M-12
  is an LCSC alternative with the same 8.94 × 7.35 mm outline and large stock. Its footprint
  is not checked against the USB4105's.
- **Slide switch: JS203011SCQN.** Its actuator stands on top of the body, so the knob comes
  through the top of the housing, and each of its three positions has a detent. It is
  reflow-soldered and has no part below the PCB, which lies over the cell bay there.
- **Start/Stop: TL1240RQ** under a housing button. A *ring* LED around the button is not
  available as a purchased part. Every ring light guide found is a custom housing part, e.g. a
  clear PC or PMMA ring fed by the PCB LED. Concern for the usability file: the thumb presses
  the chestpiece onto the patient through this button, so the button needs a defined force
  and travel that the contact pressure does not trigger.
- **Light pipes: Bivar PLP2** with the length chosen from the LED-to-surface distance in Fusion.
  The rear charge LED needs a right-angle light pipe or a side-view LED at the board edge,
  chosen after the PCB edge layout. No part was verified for that position.
- **BOOT/RESET: TS-1187A-B-A-B**, on the PCB inside the housing. Whether they need a housing
  opening depends on the flashing procedure; not checked here.
- **Screw and inserts: ISO 7045 M2.5 × 6 into a ruthex RX-M2.5x5.7.** A Phillips head opens
  with a commercially available tool. A captive screw or washer in the door stops the end user
  from losing it (follow-up).

---

## Housing-relevant dimensions

| Part | L × W × H or Ø × H (mm) | Mounting, actuator, keep-outs | Source |
|---|---|---|---|
| ESP32-S3-WROOM-1-N16R8 | 25.5 × 18.0 × 3.1 [src] | SMD castellated. PCB antenna past the board edge with ≥15 mm clearance (component assessment) | [50] |
| Alps EC10E1220501 encoder (×2) | Body 9.8 wide × 6.1 deep [drw]. Shaft axis 9.0 mm above the mounting surface [src] | THT horizontal, hollow shaft for an insert shaft (hole Ø2.98 hex form [drw]). 24 detents, 12 pulses | [51][52] |
| TDK T5848 microphone | 3.5 × 2.65 × 0.98 [src] | Bottom port 0.375 mm. PCB sound hole Ø0.5–1 mm | [26] |
| TDK ICS-43434 microphone | 3.5 × 2.65 × 0.98 [unv] | Bottom port | datasheet not retrieved |
| Lite-On LTST-C19HE1WT RGB LED | 1.6 × 1.6 (height [unv]) | SMD | component assessment (LCSC) |
| Chestpiece Riester 13231 | Diaphragm Ø44 [src] (46 per [2]), bell Ø34 [src], rim Ø52 [src]. Height, stem [unv] | Press-fit stem [unv]. **Measure sample** | [1][2] |
| Chestpiece ADC 603-01 | Diaphragm Ø44.5 [src] (47.6 per [7]), bell Ø34.9 [src]. Height, stem [unv] | Press-fit stem [unv]. **Measure sample** | [5][7] |
| Typical stem (reference only) | Ø4.8 OD | Tube or coupler over the stem | [9] |
| Jauch LP103450JH+PCM pack | 52.0 max × 34.5 max × 10.0 max as delivered, 11.0 max after cycling [src]. Lead length 70 mm (name) | Pouch: the housing leaves room for the 11.0 thickness after cycling | [27] |
| Molicel INR-18650-P28A | Ø18.6 max × 65.2 max [src]. Nominal Ø18.30 ± 0.30 × 65.05 ± 0.15 | — | [30][31] |
| Keystone 1042 holder (18650) | 86 × 20.65 × 14.86 [dist] (1043 THT: 77 × 20.65 × 14.86) | SMD tabs; height 14.86 above board | [32][33] |
| JST B2B-PH-SM4-TB | 7.95 wide × 5.0 deep × 6.6 high; 8.6 mated height; footprint 7.5 deep [src] | SMD top entry, 2 mm pitch; the plug enters from below the PCB | [34] |
| SJ-3524-SMT-TR jack | 14.5 body + 2.5 nose (17.0 total) × 6.0 × 5.0 [src]. Plug opening Ø3.6, nose Ø5.0 [src] | SMT, plug axis parallel to the PCB at the board edge | [35] |
| GCT USB4105-GF-A | 8.94 × 7.35 × 3.31 [src]. Opening 8.34 × 2.56 [src] | SMT top mount. Mating plug overmould up to 6.5 high, needs 1.85 min insertion [src] | [38] |
| HRO TYPE-C-31-M-12 | 8.94 × 7.35 × 3.26 [src] | SMD; check offset to PCB in drawing | [39] |
| C&K JS203011SCQN slide | 13.0 × 3.6 × 3.5 body [src]. Actuator 1.5 × 1.5, top 5.5 above PCB (3.5 body + 2.0 actuator) [src]. Travel 2.0 per position (4.0 total) [src] | SMT gull wing, nothing below the PCB | [53] |
| E-Switch TL1240RQ | 6.0 × 6.0 × 4.8 body [dist]. Plunger 7.2 above PCB (no cap), 8.2 with 1J cap [dist] | THT. Travel 0.25 | [42][43] |
| XKB TS-1187A-B-A-B | 5.1 × 5.1 × 1.5 [src] | SMD | [46] |
| Bivar PLP2-125 light pipe | Pipe Ø2.8, flange Ø3.3, length 3.2 (other lengths -250, -375 …) [src] | Panel hole Ø2.92 (0.115 +0.003/−0.002 in) in a 1.19–2.36 mm wall [src] | [44][45] |
| ISO 7045 M2.5 screw | Head Ø5.0 max × 2.1 max [src] | PH1 | [47] |
| ruthex RX-M2.5x5.7 insert | Ø4.6 knurl × 5.7 [src] | Hole Ø4.0, wall ≥1.6, hole depth ≥ L + 1 | [48][49] |
| ruthex RX-M2x4 insert | Outer Ø [unv] × 4.0 [src] | Hole Ø3.2, wall ≥1.3, hole depth ≥5.0 | [49] |

---

## Open points for Nico

1. Order samples of Riester 13231 and ADC 603-01 and measure: overall Ø and height, diaphragm Ø,
   stem OD, stem length, bore Ø and depth, valve rotation, mass. Without these the adapter collar
   cannot be drawn.
2. Decide between the protected pouch pack and the 18650 + holder. The housing thickness
   follows: 11.0 mm pouch after cycling vs 14.86 mm holder + PCB.
3. Ask ADC (and Spirit) for an OEM quote, a drawing or STEP model, and ISO 10993 / material
   declarations.

---

## Sources

1. Rudolf Riester GmbH, *Stethoscopes: cardiophon 2.0, duplex® 2.0, Perfect auscultation through research* (catalogue incl. accessories and spare parts), distributor copy by Ecomed Australia. https://www.ecomed.com.au/wp-content/uploads/wpallimport/files/documents/riester-stethoscopes.pdf, accessed 2026-11-30. Also at https://riester.bg/wp-content/uploads/2022/06/Stethoscopes_e_RevF.pdf.
2. Rudolf Riester GmbH, "Classic Stethoscopes", product page (duplex® 2.0, spare chest-pieces 13230/13231). https://riester.de/products/stethoscopes/classic-stethoscopes, accessed 2026-11-30.
3. Amazon.de, "Riester Duplex 2.0 13231 Dual Chest Piece, Stainless Steel" (ASIN B06VV3VSWF), product page. https://www.amazon.de/dp/B06VV3VSWF, accessed 2026-12-01.
4. MBS Medizintechnik, "Stethoskop Riester duplex® 2.0 Edelstahl" (item 101588). https://www.mbs-medizintechnik.com/stethoskop-riester-duplex-2.0-edelstahl. Praxisdienst, "Riester duplex 2.0", stainless-steel chestpiece (item 133086). https://www.praxisdienst.com/de-de/produkt/riester-duplex-2.0-edelstahl-gruen/133086gruen. Both accessed 2026-12-01.
5. American Diagnostic Corporation, "Adscope® 603", product page with replacement parts. https://www.adctoday.com/products/603, accessed 2026-11-30.
6. Medex Supply, "ADC Stethoscope Replacement Chestpiece for ADC603". https://medexsupply.com/adc-stethoscope-replacement-chestpiece-for-adc603-black/. MFI Medical, "ADC Chestpiece for Adscope 603 Clinician Stethoscope". https://mfimedical.com/products/adc-chestpiece-for-adscope-603-clinician-stethoscope. Both accessed 2026-12-01.
7. American Diagnostic Corporation, "Adscope® 613", product page. https://www.adctoday.com/products/613, accessed 2026-11-30 (search snippet).
8. American Diagnostic Corporation, "ISO Certification". https://www.adctoday.com/about-adc/iso-certification, accessed 2026-11-30.
9. Research Corporation, *Electronic stethoscope*, US Patent 4,598,417. https://patents.google.com/patent/US4598417A/en, accessed 2026-11-30.
10. *Electronic stethoscope and diagnostic algorithm*, WO 2023/205059 A1. https://patents.google.com/patent/WO2023205059A1/en, accessed 2026-11-30.
11. "A simple electronic stethoscope for recording and playback of heart sounds", *Advances in Physiology Education*, doi:10.1152/advan.00073.2012. https://journals.physiology.org/doi/pdf/10.1152/advan.00073.2012, accessed 2026-11-30 (search snippet; authors not retrieved).
12. Nurse Money Talk, "The 8 Parts of a Stethoscope". https://nursemoneytalk.com/blog/parts-of-a-stethoscope, accessed 2026-11-30 (search snippet; non-authoritative).
13. American Diagnostic Corporation, "Company Overview". https://www.adctoday.com/company-overview, accessed 2026-11-30 (search snippet).
14. Gima S.p.A., "Double head for stethoscope 32656". https://www.gimaitaly.com/Prodotti/stethoscopes-sphygmos-1262/spare-parts-for-stethoscopes-1438/double-head-for-stethoscope-32656, accessed 2026-11-30.
15. Amazon.de, "GIMA 32655 Single Stethoscope Head" (https://www.amazon.de/GIMA-32655-GiMa-32655-Single-Stethoskop/dp/B00F377K6W) and the GIMA spare-parts category via search, accessed 2026-11-30 (search snippets; pages returned HTTP 503/500).
16. Amazon.co.jp, "Spirit Medical Stethoscope Classical CK-S601PF" (https://www.amazon.co.jp/-/en/dp/B00TGXN59A). Normedica, "CK-S601PF Spirit Professional Stethoscope" (https://normedica.co.uk/product/ck-s601pf-spirit-professional-stethoscope/). Both accessed 2026-11-30 (search snippets).
17. Spirit Medical Co., Ltd., "About us". http://www.spiritmedical.com.tw/about-us/, accessed 2026-11-30 (search snippet).
18. Spirit Medical, *SPIRIT Catalogue* Dec 2023, distributor copy. https://surgisupplies.com.au/wp-content/uploads/2024/01/Spirit-Catalogue-Dec-2023.pdf, accessed 2026-11-30 (search snippet).
19. Made-in-China listings: ALL PRO (https://allpromed.en.made-in-china.com/product/sfLRPvjraQpc/), Finermed (https://finermed.en.made-in-china.com/product/MKOxsoZuSeWE/), Yangzhou Easier Way (https://easierwaymed.en.made-in-china.com/product/uQxYBtSwqfrI/), accessed 2026-11-30 (search snippets).
20. Greetmed, "Best Selling Medical Earplug Chest Piece Stethoscope Accessories". https://greetmed.en.made-in-china.com/product/inkUmIKPHjcq/, accessed 2026-11-30 (search snippet).
21. Caretek CM-2026 (https://caretek.en.made-in-china.com/product/gxmpVPvrIQkB/). Weheremedical (https://www.weheremedical.com/oem-stainless-steel-cardiology-head-stethoscope-for-hospital-use-for-child-and-adult.html). Both accessed 2026-11-30 (search snippets).
22. Ningbo Jumbo Medical Instruments, JB110A/JB112B on Alibaba. http://jumbomed.en.alibaba.com/product/362599765-215487045/, accessed 2026-11-30 (search snippet).
23. Solventum/3M Littmann, "Chestpiece Assembly" category and product pages, e.g. https://www.littmann.com/en-us/home/v/v000097647/, accessed 2026-11-30 (search snippets; category page https://www.littmann.com/en-us/home/f/b10195564/ returned HTTP 404).
24. Bound Tree, "3M Littmann Stethoscope Spare Parts Kit" (40016). https://www.boundtree.com/monitoring-diagnostics/stethoscope-accessories/3m-littmann-stethoscope-spare-parts-kit/p/2622-40016, accessed 2026-11-30 (search snippet).
25. Amazon.com, "MDF Instruments MD One … MDF777BO" (Free-Parts-for-Life text). https://www.amazon.com/MDF-Instruments-MDF777-32-Stethoscope-Free-Parts/dp/B00EVDGJVQ. INFINITE MedStyle, "MDF spare parts". https://www.infinitemedstyle.com/en/cases-accessories/mdf-spare-parts/. Both accessed 2026-11-30 (search snippets).
26. TDK InvenSense, *T5848 Bottom Port I2S Digital Output Multi-Mode Microphone*, DS-000479 Rev 1.0, LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/d238399e4bf2efa674db85db7a27f06b.pdf?productCode=C20344623, accessed 2026-11-30.
27. Jauch Quartz GmbH, *LP103450JH+PCM 2 wires 70 mm*, MATD 246520 Rev. 1.1, 2024-08 (thickness 10.0 max as delivered, 11.0 max after cycling). https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2026-12-01.
28. DigiKey, "LP103450JH+PCM+PTC+2 WIRES 70MM". https://www.digikey.com/en/products/detail/jauch-quartz/LP103450JH-PCM-WIRES-70MM/9560994, accessed 2026-11-30 (search snippet).
29. Endrich Bauelemente, "LP103450JH". https://www.endrich.com/en/product-categories/accus-batteries/lithium-ion-cells/lithium-polymer-batteries/lp103450jh, accessed 2026-11-30 (search snippet).
30. NKON, "Molicel INR18650-P28A 2800mAh - 35A" (datasheet, MSDS, UL 1642, UN 38.3 downloads). https://www.nkon.nl/novat/rechargeable/li-ion/18650-size/molicel-inr18650-p28a-2800mah-35a.html, accessed 2026-11-30 (search snippet).
31. 18650 Battery Store, "Molicel P28A" (quotes Molicel product data sheet v1.3). https://www.18650batterystore.com/products/molicel-p28a, accessed 2026-11-30 (search snippet).
32. Conrad, "Keystone Electronics 1042 battery tray 1x 18650 SMD (L x W x H) 86 x 20.65 x 14.86 mm". https://www.conrad.com/en/p/keystone-electronics-1042-battery-tray-1x-18650-smd-l-x-w-x-h-86-x-20-65-x-14-86-mm-651326.html, accessed 2026-11-30 (search snippet).
33. Mouser, Keystone 1042 / 1042P / 1043 search results via Part-DB `searchSuppliers`, accessed 2026-11-30. Future Electronics, "1042P". https://www.futureelectronics.com/p/electromechanical--battery-holders-accessories/1042p-keystone-6068466 (search snippet).
34. J.S.T. Mfg., *PH connector* catalogue, p. 1 (SM4 top entry: 8.6 mated height, footprint depth 7.5) and p. 3 (B2B-PH-SM4-TB: B 7.95, height 6.6, depth 5.0), LCSC copy; LCSC C160352. https://datasheet.lcsc.com/datasheet/pdf/2474e9261ed7c5f86b55d373e724589d.pdf?productCode=C295747, accessed 2026-12-01.
35. Same Sky (CUI Devices), *SJ-352X-SMT Audio Jack*, datasheet dated 2025-04-15. https://www.sameskydevices.com/product/resource/sj-352x-smt.pdf, accessed 2026-11-30.
36. LCSC, "SJ-3524-SMT-TR", C20182907, product API. https://www.lcsc.com/product-detail/C20182907.html, accessed 2026-11-30.
37. Shenzhen Shouhan Technology, *PJ-313D* drawing (2020-08-24), LCSC copy, and LCSC product API C668608. https://datasheet.lcsc.com/datasheet/pdf/4db06f4710100142f95009097243e291.pdf?productCode=C668608, accessed 2026-11-30.
38. Global Connector Technology, *USB4105 USB Type C Receptacle for USB 2.0, SMT Type, PCB Top Mount*, drawing rev B4. https://gct.co/files/drawings/usb4105.pdf, accessed 2026-11-30.
39. HRO Electronics, *TYPE-C-31-M-12* drawing (2020-12-08), LCSC copy, and LCSC product API C165948. https://datasheet.lcsc.com/datasheet/pdf/9e56b777c022540fcce7c7f67825f55e.pdf?productCode=C165948, accessed 2026-11-30.
40. C&K, *OS Series Miniature Slide Switches*, catalogue pages I-37 to I-43, 2017-08-08, LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/9e68893bade4341f8dc17b91bf8fc979.pdf?productCode=C221831, accessed 2026-11-30.
41. LCSC, "OS103011MS8QP1", C221831, product API, and Mouser 611-OS103011MS8QP1 via Part-DB, accessed 2026-11-30.
42. E-Switch, *Series TL1240 Tact Switches Illuminated*, catalogue p. 42. https://www.e-switch.com/wp-content/uploads/2022/06/TL1240.pdf, accessed 2026-11-30.
43. DigiKey, "TL1240GQ" / "TL1240BQ1JCLR" (https://www.digikey.com/en/products/detail/e-switch/TL1240GQ/378806), and TME, "TL1240GQ" (https://www.tme.com/us/en-us/details/tl1240gq/microswitches-tact/e-switch/), accessed 2026-11-30 (search snippets).
44. Bivar, *PLP2-XXX-D* datasheet. https://www.bivar.com/parts_content/Datasheets/PLP2-XXX-D.pdf, accessed 2026-11-30 (search snippet).
45. Mouser, "PLP2-500 Bivar". https://www.mouser.com/ProductDetail/Bivar/PLP2-500?qs=6qR8IwHvvocD4jwawKfITw%3D%3D. Bossard, "PLP2-125". https://americas.bossard.com/products/plp2-125-by-bivar.html. Both accessed 2026-11-30 (search snippets).
46. LCSC, "XKB TS-1187A-B-A-B", C318884, product API. https://www.lcsc.com/product-detail/C318884.html, accessed 2026-11-30.
47. Fuller Fasteners, "ISO 7045 Specifications: pan head screws with cross recess". https://fullerfasteners.com/tech/iso-7045-specifications-pan-head-screws-with-cross-recess/, accessed 2026-11-30 (search snippet). Standard: ISO 7045:2011.
48. ruthex, "ruthex M2.5 threaded insert RX-M2.5x5.7". https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-5-70-stuck-rx-m2-5x5-7-messing-gewindebuchsen. 3DJake, "ruthex Threaded Insert M2.5" (spec table). https://www.3djake.com/ruthex/threaded-insert-m25-70-pieces. Both accessed 2026-11-30 (search snippets).
49. 3dprintgeek, "Best Heat Set Inserts for 3D Printing (2026)" (reproduces the ruthex RX-series sheet of 2022-08-15). https://3dprintgeek.com/blog/best-heat-set-inserts, accessed 2026-11-30 (search snippet; secondary source, confirm with ruthex CAD).
50. Espressif Systems, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, section 10.1. https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf, accessed 2026-11-30.
51. Alps Alpine, *EC10E series* datasheet (Chinese catalogue p. 301), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/71f9ec2580d34b0fb945e182408ca223.pdf?productCode=C160889, accessed 2026-11-30.
52. Alps Alpine, "EC10E1220501", product page (3D CAD download). https://tech.alpsalpine.com/e/products/detail/EC10E1220501/, accessed 2026-11-30.
53. C&K, *JS Series Sub-Miniature Slide Switches*, catalogue pp. I-49 to I-60, 2019-11-11, p. I-51 (JS203011SCQN: DP3T, body 13 × 3.6 × 3.5, actuator 1.5 × 1.5 × 2.0 above the body, travel 2 per position, positive detent, SMT), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/6b3e64be1d585daee883fec39a25dec7.pdf?productCode=C2799350; LCSC C2799350, https://www.lcsc.com/product-detail/C2799350.html; both accessed 2026-12-01.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
