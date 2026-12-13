# Electromechanical interface

This file is the interface between the PCB design and the housing design. It fixes the coordinate
system, the housing envelope, the PCB outline, the fastening, the stack-up and the position of every
part that the housing touches, covers or opens. The PCB engineer and the housing engineer both work
to these numbers. A change to any number here changes both designs and is made here first.

The [envelope model](interface/README.md) holds the same numbers as solids: the housing shells,
the battery cover, the PCB outline, simple bodies for the parts, and the keep-out volumes.

Source marks: a number in brackets, such as [3], points to the source list at the end. **[der]**
marks a number derived in this file, with the derivation next to it. **[est]** marks a number
estimated from the catalogue drawing; the parts that depend on it are parametric.

## 1. Coordinate system

| Axis | Origin and direction |
|---|---|
| x | 0 on the rear outer face (jack and USB-C end); positive towards the front (chestpiece end) |
| y | 0 on the long centre plane; positive to the left, seen from above with the front ahead |
| z | 0 on the housing underside (outer face of the bottom wall and battery cover); positive up |

All values are millimetres. The system is right-handed. "Left" and "right" are the operator's left
and right when the front points away from them.

**PCB coordinates** (u, v) for Altium: origin at the lower left corner of the PCB outline's bounding
box, seen from the top side: u = x − 1.7, v = y + 18.0. The PCB top side faces +z.

## 2. Housing

### Outer envelope

| Item | Value | Source |
|---|---|---|
| Length × width × height | 125.0 × 44.0 × 27.0 | [der]: length and width of the concept; height from the stack-up in section 5 |
| Plan corners (vertical edges) | R8 | [der] |
| All other outer edges | R3 | [der]: the side wall stays flat from z 3 to 24, so the wheel slots (z 17.7 to 22.2) and the lower guard ribs lie in the flat; over the length of each wheel window the upper guard rib replaces the R3 edge with a 45° face |
| Side, top, bottom and front walls | 2.0 | [der]: ≥ 1.6 around the ruthex inserts [16]; 1.2 remains under the light pipe counterbore, inside the 1.19 to 2.36 panel range [12] |
| Rear wall | 1.5 | [der]: puts the USB-C receptacle face (x 1.85) 1.45 behind the floor of the 0.4 recess, inside the 1.85 the plug allows [9] |
| PCB edge relief | walls along the PCB outline, z 13.7…15.9: 0.4 outside the outline, which cuts 0.2 into the rear wall | [der]: a board 0.2 larger on every edge [21], shifted 0.1 towards the wall by the play of the M2.5 screws in the Ø2.7 holes, keeps 0.1 to the wall |
| Inner cavity | x 1.5…123.0, y −20.0…+20.0, z 2.0…25.0 | from the walls |
| Shell split | horizontal plane z = 12.0; the bottom shell ends at z 11.5 | [der]: the screws clamp the PCB between the bosses of both shells, and the split stays open 0.5 for a 1.6 board and nominal bosses; with the board at 1.6 ± 0.16 [21] and both printed boss heights ± 0.15 it stays open 0.04 to 0.96. Every opening of the rear, top and sides lies in the top shell; the bottom shell carries the PCB bosses, the bulkhead, the adapter and the battery cover. The jack opening and the wheel slots stay open down to the split, because the jack nose and the wheel rims stand in the wall when the PCB goes in; a tongue of the bottom shell closes each of them up to its lower edge, 0.15 inside its edges |

The body keeps the 125 × 44 × 27 mm of the concept. The flat side wall needs smaller edge
radii than the concept's soft edges; a hand still grips a 44 × 27 mm section with R3 edges
comfortably.

### Openings

| Opening | Position (centre) | Size | Source |
|---|---|---|---|
| 3.5 mm jack | rear wall, y −11.0, z 18.1 | U-notch: Ø5.4 through, open 5.4 wide down to the split; the bottom-shell tongue closes it up to z 15.4. Outside counterbore Ø10.0 × 0.4 with a 0.4 chamfer. The jack nose (Ø5.0) reaches x 0.2, behind the counterbore floor at x 0.4, so a plug body up to Ø9.9 seats on the nose | [8] nose Ø5.0, plug axis 2.5 above the PCB |
| USB-C | rear wall, y +5.5, z 17.33 | stadium 8.8 × 3.0, R1.5, through; outside recess 13.2 × 7.4 × 0.4 deep | [9] opening 8.34 × 2.56 plus 0.2 per side. The plug overmould is at most 12.85 × 7.0 [25]; with the plug mated its front stays at least 1.85 in front of the receptacle face [9], at x 0 or further out. The recess clears that overmould by 0.175 and 0.2 per side, more than the 0.05 recommended in [25], and 0.4 in depth |
| Charge light pipe | rear wall, y −3.0, z 15.9 | Ø2.92 through, flange outside | [12] |
| Start/Stop cap | top, x 80.0, y 0 | Ø10.6 | [der]: Ø10.0 cap with 0.3 clearance |
| Status light pipe | top, x 12.0, y 0 | Ø2.92 through, counterbore Ø3.6 × 0.8 for the flange | [12] |
| Filter slide | top, x 24.0, y 0 | slot 8.5 (x) × 4.0 (y) | [der]: 4.0 extender stem + 4.0 travel [22] + 0.5 |
| Display window | top, x 51.0, y 0 | Ø33.6 through; lens pocket Ø36.3 × 0.76 from the top face | [der]: active area Ø32.4 [31] and 0.6 per side for the lateral tolerance of the module on the PCB; the Ø36.0 ± 0.1 × 1.0 glass lens [39] on a 0.06 adhesive ring [33] stands 0.30 proud, so that 1.24 of top wall remains around the window |
| Thumb rest | top, x 103.0, y 0 (over the chestpiece axis) | dish Ø20, 0.8 deep, no opening | [der] |
| Volume wheel slots | both side walls, x 75.25…92.75, z 12.0…22.2; the bottom-shell tongue closes z 12.0…17.7 | 17.5 × 4.5 open window above the tongue | [der]: wheel chord at the inner wall face (2 × 8.25) + 0.5 per end; 0.5 above the wheel; below it 1.0: the wheel sags 0.5 on its hex until the shaft end meets the PCB, the thinnest board (−0.16) and the lowest printed boss (−0.15) lower it further against the bottom shell, and 0.2 remain |
| Wheel guard ribs | both side walls, along the upper and lower edge of each wheel window, x 75.25…92.75 | 3.1 beyond the side wall, 0.2 beyond the wheel rim. Upper rib of the top shell: underside z 22.2, tip face up to z 23.4, outer face at 45° up to the top face at y ±21.5. Lower rib of the bottom-shell tongue: top face z 17.7, tip face down to z 16.5, underside at 45° back to the wall | [der]: a flat object or the palm against the side wall rests on the ribs and does not reach the rim; the thumb reaches the rim between them |
| Adapter column | bottom wall, x 69.0, y 0 | Ø9.4 | [der]: Ø9.0 column + 0.2 per side |
| Adapter screws | bottom wall, x 79.0, y ±10.5 | insert hole Ø3.2 × 5.0 from the underside, through the 2.0 wall into a Ø5.8 boss (z 2.0…7.0) | [16] |
| Battery bay | bottom, under the cover | x 0…64.0, y −19.0…+19.0; at the rear the cover forms the lower 1.6 of the R3 edge; the cell lies on the cover's flat inner face, 0.4 below the bottom wall's inner face, x 9.5…62.5, y ±17.75 | section 8 |

## 3. PCB

| Item | Value | Source |
|---|---|---|
| Layers, material, thickness | 6 layers, FR4, 1.6 ± 0.16 | JLCPCB FR4 thicknesses include 1.6, thickness tolerance ±10 % [21] |
| Outline tolerance | ±0.2 on every edge | JLCPCB regular outline tolerance [21] |
| Outline | x 1.7…116.0, y −18.0…+18.0 (114.3 × 36.0; u 0…114.3, v 0…36.0) | [der]: 0.4 from the rear-wall relief, 2.0 from the side walls; front edge set by the antenna (section 6) |
| Corner radii | rear corners R5, front corners R2 | [der]: R5 stays inside the R6 inner corners of the cavity and the rear-wall relief |
| Notch for the charge light pipe | rear edge, x 1.7…3.0, y −4.9…−1.1 (u 0…1.3, v 13.1…16.9) | [der]: pipe Ø2.8 [12] + 0.5 per side |
| Acoustic hole | x 69.0, y 0 (u 67.3, v 18.0), Ø0.6 | within the 0.5…1 the maker recommends and larger than the Ø0.375 port [5] |
| Mounting holes | Ø2.7, see section 4 | M2.5 clearance |
| Assembly | all parts on the top side except J3 and U14 on the bottom side, and the wire pads of the NTC RT2, with the cell cutoff in its lead, on the bottom side (sections 7 and 8) | [der] |

The front 6.0 of the module, its antenna area, overhangs the front PCB edge. The PCB panel needs
a free zone of at least 7 mm in front of that edge.

## 4. Fastening

Five M2.5 screws clamp the PCB between the bottom-shell and top-shell bosses and join the shells.
H1, at the rear end and outside every path from the chestpiece, is steel; H2 to H5, near the
chestpiece and the adapter, are polyamide 66, so that no screw bridges a path from the chestpiece to
the PCB (section 9). The mounting holes are non-plated.
Each screw enters from below through a bottom-shell boss and the PCB into a ruthex RX-M2.5x5.7
insert in a top-shell boss.

| Ref | Position x, y (u, v) | Bottom-shell boss | Top-shell boss | Screw | Source |
|---|---|---|---|---|---|
| H1 | 5.5, +14.5 (3.8, 32.5) | Ø7.2, z 3.0…14.0, under the battery cover, counterbore Ø5.6 × 2.4 from below (head at z 5.4) | Ø7.2, z 15.6…25.0, insert hole Ø4.0 × 6.7 | ISO 7045 M2.5 × 16, 5.7 engaged | [16][17], [der] |
| H2 | 70.0, +13.5 (68.3, 31.5) | Ø7.2, z 2.0…14.0, counterbore Ø5.6 × 4.4 from the underside | as H1 | M2.5 × 16 pan head, polyamide 66, 4.8 engaged | [16][28], [der] |
| H3 | 70.0, −13.5 (68.3, 4.5) | as H2 | as H1 | as H2 | |
| H4 | 97.5, +13.5 (95.8, 31.5) | as H2 | as H1 | M2.5 × 16 pan head, polyamide 66 | [28] |
| H5 | 97.5, −13.5 (95.8, 4.5) | as H2 | as H1 | as H4 | |
| BC | 5.5, −12.0 (3.8, 6.0) | Ø7.2, z 3.5…14.0, insert RX-M2.5x5.7 from below (z 3.5…9.2); top face supports the PCB | — | ISO 7045 M2.5 × 6, battery cover, 4.8 engaged | [16][17], [der] |

The H1 and BC bottom-shell bosses stand above the battery cover and are carried by 2.0 ribs from
the rear wall and the nearer side wall, clear of the cell and the plug path.

PCB keep-out at H1…H5: Ø7.4, both sides, no parts. At H2…H5 no copper on any layer within Ø8.0
of the hole axis (section 9); at H1 no copper within Ø7.4 on either side other than a ground ring
the PCB engineer chooses. The BC boss touches only the PCB bottom; the PCB has no hole there, and its
Ø7.4 keep-out applies to the bottom side only, so J1 stands on the top side above it.

Insert boss rule: hole Ø4.0, wall ≥ 1.6, hole depth ≥ insert length + 1 [16]. The Ø7.2 boss gives
a 1.6 wall around the Ø4.0 hole.

## 5. Z stack-up

| z | Surface | Source |
|---|---|---|
| −23.0 | Chestpiece diaphragm plane (contact with the patient) | [est] head height 22.0 |
| −10.5 | Chestpiece stem axis | [est] |
| −1.0 | Chestpiece bell-side face on the 1.0 support pad | [der] |
| −3.6…−2.0 | Adapter screw heads under the adapter flange | ISO 7045 M2 head 1.6 high [17] |
| 0.0 | Housing underside, battery cover outside | origin |
| 0.0…4.0 | Adapter inserts, flush with the underside | RX-M2x4, 4.0 long [16] |
| 1.6 | Cell bottom, on the cover's flat inner face, 0.4 below the bottom wall's inner face | section 8 |
| 2.0 | Bottom wall and cover inside | wall 2.0 |
| 11.6 | Cell top as delivered | 1.6 + 10.0, the maximum thickness as delivered [18] |
| 11.6…12.6 | Cell swelling space | 1.6 + 11.0, the maximum thickness after cycling [18] |
| 11.5 | Top of the bottom shell | section 2 |
| 12.0 | Shell split plane, underside of the top shell | section 2 |
| 12.6…13.3 | Free space between the cell after cycling and U14 under the PCB, 0.40 at the worst case of the printed heights; the U14 gel fills it at U14 | section 7 |
| 13.3 | Lowest point over the cell bay: U14 in its zone | 14.0 − 0.7, part with solder (section 7) |
| 13.25 | Adapter column top | 14.0 − 0.75 compressed gasket |
| 14.0 | PCB bottom | |
| 15.6 | PCB top | 14.0 + 1.6 |
| 15.95 | Status LED top | +0.35 [10] |
| 16.2 | Charge LED top; lens centre z 15.9 | +0.6 [11] |
| 16.67 | Status light pipe lower end | 27.0 − 0.8 − 9.53 [13] |
| 17.1 | Display connection J4, top of the joints | 15.6 + 1.5 [der] |
| 17.33 | USB-C opening centre | +1.73 [9] |
| 16.99…18.19 | Display spacer frame, side and front bars | 18.19 − 1.2 [der] |
| 18.1 | Jack plug axis | +2.5 [8] |
| 18.4 | Encoder top | +2.8: body 2.7 and a 0.1 step beyond it [3] |
| 18.85 | Module top (3.1 + 0.15) | [1] |
| 15.6…18.19 | Display spacers, 2.59 long; the standoff ends at 18.19 | 24.29 − 2.0 − 1.6 − 2.5 [31] |
| 20.69…22.29 | Display module board | [31] |
| 22.29…24.29 | Display glass, its face 0.71 below the top wall | 25.0 − 0.71 [der]: top boss and spacers ±0.15 each, module stack ±0.36 and 0.1 |
| 26.24…27.3 | Lens pocket and lens, the lens 0.30 proud of the top face | [der] |
| 18.7…21.7 | Volume wheels | [der] 0.3 above the encoder top, 3.0 thick; the underside relief over the encoder starts at 19.0 |
| 19.1 | Filter slide body top | +3.5 [22] |
| 21.1 | Filter slide actuator top | +5.5 [22] |
| 22.76 | Start/Stop plunger top | +7.16, within the 7.20 ± 0.25 of the drawing [26] |
| 25.0 | Top wall inside | |
| 27.0 | Top outside | |
| 28.0 | Start/Stop cap top (1.0 proud) | [der] |
| 29.0 | Filter knob extender top (2.0 proud) | [der] |

Free height above the PCB top: 9.4 (15.6 to 25.0). General parts stay ≤ 6.0 high (z ≤ 21.6);
under the wheels ≤ 2.5 (section 6).

## 6. Part positions

Positions are centres unless a range is given. Orientation names the direction of the functional
face. All top-side parts sit on z 15.6, the bottom-side part hangs from z 14.0.

| Ref | Part | Side | x | y | z | Size (x × y × z) | Orientation | PCB u, v | Source |
|---|---|---|---|---|---|---|---|---|---|
| MK1 | Microphone TDK T5848, bottom port | top | 69.0 (port) | 0 (port) | 15.6…16.58 | 3.50 × 2.65 × 0.98; port Ø0.375, 0.71 from the package centre along its length | sound port down over the acoustic hole, inside the GND seal ring of pin 3 (Ø1.025…Ø1.625) | 67.3, 18.0 (port) | [5] |
| — | Acoustic hole | through | 69.0 | 0 | 14.0…15.6 | Ø0.6 | | 67.3, 18.0 | [5] |
| GASKET1 | Acoustic seal ring, silicone, 1.0 free, 0.75 compressed | under the PCB | 69.0 | 0 | 13.25…14.0 | Ø6.0 / Ø2.5 | seals the adapter column to the PCB bottom | 67.3, 18.0 | [der] |
| SW1 | Start/Stop TL1240RQ | top, through hole | 80.0 | 0 | 15.6…22.8; leads cut to 12.5…14.0 | body 6.0 × 6.0 × 4.8; plunger 4.5 (x) across two prongs, 6.0 (y) over their snap hooks | plunger up, travel 0.25, 160 gf; outside the cell bay | 78.3, 18.0 | [6], [26] |
| CAP1 | Start/Stop cap with red ring light guide | — | 80.0 | 0 | 21.66…28.0 | Ø10.0 in a Ø10.7 opening; retaining flange Ø13.0 with a flat top at z 24.25, 0.75 below the top wall, and a 45° cone under it down to the socket walls; socket 4.9 × 6.4 × 1.1 on the plunger | lit by the TL1240RQ red LED; the rectangular socket keeps the cap from turning; the gap over the flange takes the tallest plunger (7.45), the lowest top boss and a cap 0.15 tall with 0.16 to spare, whatever the cap's sideways position | — | [6], [der] |
| D1 | Status RGB LED LTST-C19HE1WT (LCSC C458749) | top | 12.0 | 0 | 15.6…15.95 | 1.6 × 1.6 × 0.35 | emits up | 10.3, 18.0 | [10] |
| LP1 | Status light pipe Bivar PLP2-375 | — | 12.0 | 0 | 16.67…27.0 | pipe Ø2.8 × 9.53, flange Ø3.3 × 0.8 | 0.72 above D1 | — | [12][13] |
| SW2 | Filter slide C&K JS203011SCQN, DP3T (LCSC C2799350) | top, SMT | 24.0 | 0 | 15.6…21.1 | body 13.0 × 3.6 × 3.5 (x 17.5…30.5); actuator 1.5 × 1.5 × 2.0, positions x 22.0 / 24.0 / 26.0; gull-wing terminals 7.5 across y | slides along x; terminal 1 towards −x; nothing below the PCB | 22.3, 18.0 | [22] |
| KNOB1 | Filter knob extender | — | 24.0 (centre position) | 0 | 19.6…29.0 | stem 4.0 × 3.6 through the slot, 2.0 proud; below the top wall 5.0 × 4.2 with a socket over the top 1.5 of the actuator; skirt 13.0 × 6.0, its top at z 24.7 and its underside at 45° | clips on the actuator, moves ±2.0; the slot guides the stem, so the actuator takes only the push along x; the skirt covers the slot in every position with 0.25 overlap | — | [der] |
| E1 | Encoder EC05E1220401, left | top | 84.0 (shaft) | +15.5 (shaft) | 15.6…18.4 | body 5.7 × 6.2 (y 11.8…18.0) | shaft vertical; terminals towards y = 0 | 82.3, 33.5 | [3] |
| E2 | Encoder EC05E1220401, right | top | 84.0 (shaft) | −15.5 (shaft) | 15.6…18.4 | body 5.7 × 6.2 (y −18.0…−11.8) | as E1, turned 180° about its shaft | 82.3, 2.5 | [3] |
| W1, W2 | Volume wheels | — | 84.0 | ±15.5 | 18.7…21.7 | Ø18.8 × 3.0, knurled rim | parallel to the PCB; rim 2.9 beyond the side wall | — | [der] |
| J1 | 3.5 mm jack SJ-3524-SMT-TR | top | body 2.7…17.2, nose 0.2…2.7 | −11.0 | 15.6…20.6, axis 18.1 | body 14.5 × 6.0 × 5.0, nose Ø5.0 × 2.5 | opening −x; body front face (nose root) at x 2.7 (u 1.0), nose 1.5 beyond the PCB edge | 8.25, 7.0 (body) | [8] |
| J2 | USB-C USB4105-GF-A-120 | top | 1.85…9.2 | +5.5 | 15.6…18.91, opening centre 17.33 | 8.94 × 7.35 × 3.31; shell stakes 1.20 ± 0.15 long, ending inside the PCB | opening −x; shell front 0.15 behind the PCB edge, 0.35 from the rear wall | footprint origin 5.12, 23.5 (shell centre 3.83, 23.5) | [9] |
| D2 | Charge LED LTST-S270KGKT, side view (LCSC C125113) | top | 3.0…4.15 | −3.0 | 15.6…16.2 | 1.15 × 1.6 × 0.6 | emits −x into LP2; lens face at x 3.00 (u 1.30) | footprint origin u 2.12, v 15.0 (x 3.82) | [11] |
| LP2 | Charge light pipe Bivar PLP2-100-D | — | −0.8…2.5 | −3.0 | axis 15.9 | pipe Ø2.8 × 2.5, flange Ø3.3 × 0.8 outside | horizontal through the rear wall, 0.5 in front of D2 | — | [12] |
| S3 | BOOT TS-1187A-B-A-B | top | 28.0 | −13.0 | 15.6…17.1 | 5.1 × 5.1 × 1.5 | inside, no housing opening | 26.3, 5.0 | [15] |
| S4 | RESET TS-1187A-B-A-B | top | 36.6 | −13.2 | 15.6…17.1 | 5.1 × 5.1 × 1.5 | inside, no housing opening | 34.9, 4.8 | [15] |
| U1 | ESP32-S3-WROOM-1-N16R8 | top | 96.5…122.0 | 0 | 15.6…18.85 | 25.5 × 18.0 × 3.25 | antenna end +x; antenna area x 116.0…122.0 beyond the PCB edge | 107.55, 18.0 | [1] |
| J3 | Cell connector JST B2B-PH-K-S, through hole, hand-soldered | **bottom** | body 4.3…8.8; pins at 6.0 | body −6.88…−0.98; pins at −4.93 and −2.93 | 6.0…14.0 mated; pins with solder to 17.4 | body 5.9 × 4.5 × 6.0, pin row 1.7 from one face; 0.5 square pins 3.4 below the seating plane; 8.0 mated height with PHR-2 | plug enters from below | pins 4.3, 13.07 and 4.3, 15.07 | [14] |
| U14 | Overheat switch TMP390 | **bottom** | 53.2 in the zone 20.0…55.0 | −11.5 in the zone −15.0…+15.0 | 13.3…14.0 | SOT-563 | towards the cell | u 51.5, v 6.5; zone u 18.3…53.3, v 3.0…33.0 | [der] |
| GEL-U14 | Thermal gel on U14, Parker Chomerics THERM-A-GAP GEL 35VT, "fully cured", "no secondary curing required": a dome inside the Ø8.0 window of the gauge FIX2, drawn off flat 4.3 above the PCB bottom | **bottom** | on U14 at 53.2 | on U14 at −11.5 | 9.7…14.0 as dispensed | about 60 to 220 mm³ | reaches cells of 9.0 to 10.0 at the widest printed heights; squeezed by the cell after cycling it flows aside over the PCB bottom, Ø16.1 at the most | — | [38] |
| DSP1 | Display Waveshare 1.28inch LCD Module (SKU 19192), its PH2.0 connector removed | — | centre 51.0; board 32.25…72.7 | 0; board ±18.75, tab ±8.5 | 18.19…24.29 | board Ø37.5 × 1.6 with a tab to +21.7; glass Ø35.5 × 2.0; four M2 standoffs 3.5 × 2.5 at ±9.3, ±13.35 | screwed to the PCB on four spacers, display face up and 0.71 below the top wall, tab towards +x; nothing of the housing touches it | — | [31] |
| DSPF | Display spacers, PETG, two | — | 60.3 | ±13.35 | 15.6…18.19 | Ø4.6, bore Ø2.2; half rings from the PCB up to z 16.99 on the side towards y 0 | between the PCB and the front standoffs, on the screws | — | [der] |
| DSPS1…4 | Display screws M2 × 6, ultra-low head, Misumi CBSTSE2-6 (length +0/−0.4), Torx T4 | through the PCB from the bottom | 41.7, 60.3 | ±13.35 | 13.4…20.0 | head Ø4.0 × 0.5 (at most 0.6) on the PCB bottom; length under the head 5.6 to 6.0 | through plain Ø2.2 holes and the spacer frame into the standoffs; each screw goes in as it is, filed shorter or replaced by a longer one of the lot after measuring the standoff bore, the PCB, the frame column and the screw (section 12, display screws), so that its tip stays 0.2 or more short of the bore bottom and it goes in 1.0 or more | — | [37] |
| DSPF | Display spacer frame, PETG: four spacer columns joined by a bar along each side and a cross bar at the front posts | — | columns at 41.7 and 60.3; front bar 59.55…61.05 | columns ±13.35; side bars ±(12.6…14.1) | columns 15.6…18.19; bars 16.99…18.19 | columns Ø4.6, bore Ø2.2; the rear column at −13.35 a half ring open towards S4 (−x); at the foot of each column, up to z 16.6, the quadrants towards C10, R10, R59 and the board centre line stay open | between the PCB and the standoffs; one part on four screws, so it cannot turn; shifted 0.49 by the screw and print play and printed 0.15 low it keeps 0.2 to every PCB part and 0.5 to S4 | — | [der] |
| HRN1 | Display harness: eight single wires, 30 AWG, silicone, Ø0.80 to 0.81 [34], each cut to the length for its pad and the measured pad row (section 12, display wires) | — | along the module back 41.0…50.5; drop 32.1…41.0; fan 30.8…32.1 | along −8.0…+8.0; drop −6.0…+7.0 | along 18.19…20.69; drop 15.6…20.69 | conductive with its joints | J4 pad k to module pin 9 − k: a flat band along the module back, taped to it, gathered into a round bundle (Ø2.67) in the drop, where the bundle turns down in two arcs of 2.73 and the order reverses, and fanned out onto the pads; bends at 1.8 or more | — | [34] |
| LENS1 | Cover lens, flat mineral watch glass | — | 51.0 | 0 | 26.3…27.3 | Ø36.0 ± 0.1 × 1.0 | bonded into its pocket with a ring of 3M 467MP outside the window, 0.30 proud of the top face | — | [33], [39] |
| J4 | Display connection: eight wire pads at 1.5 pitch in a row along y, with the harness soldered on | top | 30.8…32.1, centres 31.45 | −6.25…+5.15, pad 1 at +4.70, pad 8 at −5.80 | 15.6…17.1 with the joints | pads and joints inside the zone, behind the module board | wires arrive from +x | u 29.1…30.4, v 11.75…23.15 | [der] |
| BT1 | Cell Jauch LP103450JH+PCM+PTC, 2 wires 70 mm | — | 10.0…62.0 | −17.25…+17.25 | 1.6…11.6, 1.6…12.6 after cycling | 52.0 × 34.5 × 10.0, 11.0 after cycling | flat, leads at the rear end | — | [18] |
| BC1 | Battery cover, PETG, one piece with the pocket of the cell cutoff | — | 0…65.3 | −19.0…+19.0 | −5.49…1.6 | 64.0 × 38.0 plate 1.6 thick, R3 corners; its inner face flat at z 1.6, the cell seat; forms the rear R3 edge up to z 1.6; screw boss Ø7.6, 1.9 proud of the outer face; cutoff pocket below the outer face: inside x 11.70…30.78, y −1.32…+11.82, ceiling at −4.29 with 45° chamfers 0.69 wide, and its lead room x 4.40…12.70, y +0.21…+10.29, ceiling at −2.94 with chamfers 0.3 wide; walls and floor 1.2, outer edges chamfered 0.8 to 1.0; outside x 3.20…31.98, y −2.52…+13.02, down to −5.49; hooks at y ±10.5…18.0 reaching x 65.3, underside at z 0.8 | screw at x 5.5, y −12.0 | — | section 8 |
| CUT1 | Cell cutoff Sensata Airpax 67L040, bimetal thermostat in RT2's lead, normally closed, opens at 40 ± 5 °C | **cell** | 13.0…28.24 | +0.42…+10.58 | −3.1…1.6 | 15.24 ± 0.74 (lead exit to bracket end) × 10.16 ± 0.13 × 4.70 ± 0.25; two leads at 5.08 pitch towards −x, cut to 4, each with its joint in a heat-shrink sleeve Ø2.4 reaching to x 7.0 | copper bracket flat on the cell's underside under a strip of polyimide tape across the body, placed within 0.3; inside the battery cover's pocket | — | [40] |
| AD1 | Chestpiece adapter | — | column 69.0; flange 64.5…81.5; neck 64.5…79.0 | column 0; flange ±10.0, ±13.0 at x 75.5…81.5; neck ±6.0 | column 0…13.25; flange −2.0…0; neck −14.5…−2.0 | column Ø9.0 | section 9 | — | [der] |
| PAD1 | Chestpiece support pad, elastomer | — | 103.0 | 0 | −1.8…0 | Ø39.0 × 1.0, widened to Ø42.0 over the rear half; half ring 0.8 high around the rear half of the bell, 0.2 from its flank; all of it trimmed to the flat underside, 0.1 inside the start of the R3 edge (\|y\| ≤ 18.9, x ≤ 121.9) | bonded to the housing underside; the Ø38 bell rim rests on it; the half ring takes side and rearward loads on the head, and the open front half lets the head slide on along its stem | — | [der] |
| CP1 | Chestpiece Riester 13231 | — | axis 103.0 | 0 | −23.0…−1.0 | rim Ø52.0, bell rim Ø38.0 | diaphragm down, stem radial towards −x, tip at x 70.0 | — | [19]; height and stem [est] |

### Volume wheels

| Item | Value | Source |
|---|---|---|
| Diameter × thickness | 18.8 × 3.0; 36 grooves R0.45 in the rim, 1.64 pitch | [der]: the largest diameter that keeps 0.5 to the H4 and H5 top bosses |
| Rim protrusion beyond the side wall | 2.9 (wheel edge at y ±24.9, wall at ±22.0); guard ribs 3.1 | [der] |
| Exposed rim beyond the outer face | arc 15.2 (93°), chord 13.6 at y ±22.0 | [der] |
| Rim travel per detent | 4.9 (π × 18.8 / 12 detents) | [der] from [3] |
| Rim force per detent | 0.17 N nominal (1.6 mN·m / 9.4 mm), 0.03 to 0.31 N over the tolerance | [der] from [3] |
| Shaft | hex 1.70 across flats, 2.6 long, into the encoder hole (hex 1.72 to 1.73 across flats, 2.7 long), inserted from the top face; ends 0.5 above the PCB; no PCB hole | [3] |
| Upper bearing | Ø5.0 collar of the top shell, z 20.5…25.0; its lower end runs in a Ø5.1 × 1.4 bore in the wheel's top face, 1.2 engaged; 0.2 axial play between the collar end and the bore floor | [der] |
| Underside relief | Ø11.0 × 0.3 around the shaft, over the 5.7 × 6.2 encoder body | [der] from [3] |
| Clearances | 0.6 to the encoder top under the relief, 0.44 to the ends of the window, 0.5 to its upper edge and the upper rib, 1.0 to the bottom-shell tongue and the lower rib, 0.65 to the H4/H5 top bosses. Sagged 0.5 on its hex with the thinnest board on the lowest boss: 0.2 to the tongue and the lower rib, 0.1 to the encoder | envelope check |

## 7. Keep-outs

| Keep-out | Volume | Rule | Source |
|---|---|---|---|
| Antenna | antenna area x 116.0…122.0, y ±9.0, z 15.6…16.4, plus 15.0 in every direction | no metal part, screw, insert, copper or cell inside; the plastic front wall and top are allowed. Espressif asks for at least 15 mm between the antenna and metal in the housing [2]; the radiated RF test of the assembled device in its housing verifies the antenna in place | [2] |
| Antenna below | the steel chestpiece lies 16.6 below the antenna area | ≥ 15.0 | [2], [der] |
| Cell swelling | x 9.5…62.5, y ±17.75, z 11.6…12.6 | nothing but the cell | [18] |
| Under the PCB over the cell bay | x 9.5…62.5, y ±17.75, z 12.6…14.0 | nothing below the PCB bottom: no part, lead, peg, screw head, test point or label. The exceptions: U14 inside its zone x 20.0…55.0, y ±15.0, at most 0.7 below the PCB bottom with its solder (z ≥ 13.3), at least 0.25 from the display screw heads, with its gel to the cell; the display screw heads, at most 0.6 below the PCB bottom (z ≥ 13.4) | [der] |
| PCB bottom side | whole board | only J3 and U14 as parts, and the display screw heads; the through-hole leads of SW1 (≤ 1.5), the J3 pins and the USB-C stakes with their bottom-side joints (the stakes end inside the board [9]; joints up to 1.0 below it over the four stake lands keep 0.53 to the bottom shell at the nearest land) lie outside the cell bay | [der] |
| Adapter seal land | Ø10.0 around the acoustic hole on the PCB bottom | flat solder mask, no vias, no parts, no silkscreen | [der] |
| Cell NTC and its wires | NTC bead Ø2.41 × 6.5 taped upright to the rear face of the cell beside its leads, x 7.4…10.0, y +3.0…+8.0, z 3.0…10.0; wires in x 2.5…10.0, y +3.0…+8.0, z 2.3…14.0, with the wires of the cell cutoff, which come up out of the pocket's lead room at x 6.1, y +2.96 and +8.04, are taped to the cell's rear face beside the NTC at y +2.36 and +8.64 up to z 10.5 and fold with RT2's second lead in x 2.5…7.0, y +2.5…+8.5, z 4.0…13.4 | free; nothing presses on the cell, so the NTC touches every cell whatever its thickness | [der] |
| Wheel footprints | circles R9.5 around x 84.0, y ±15.5 | top-side parts ≤ 2.5 high, except E1 and E2 | [der] |
| Top general | whole top side | parts ≤ 6.0 high, except the fixed parts of section 6 | [der] |
| Bosses | Ø7.4 at H1…H5, both sides; Ø7.4 at BC, bottom side only | no parts; at H2…H5 also no copper on any layer within Ø8.0 | section 4 |
| Status light shroud | annulus Ø3.6…Ø6.4 around D1 (x 12.0, y 0), from z 19.3 up | top-side parts in the annulus ≤ 3.5 high; the shroud of the top shell keeps the status light out of the cavity and ends 0.4 above J2 | [der] |
| Under the display | the board Ø37.5 at x 51.0, y 0 and its tab to x 72.7, y ±8.5 | top-side parts ≤ 4.5 high; under the harness, x 41.0…50.5, y ±8.0, ≤ 2.2; the harness drop, x 32.1…41.0, y −6.0…+7.0, free of parts; under the bars of the spacer frame, x 41.7…60.3 at y ±(12.6…14.1) and x 59.55…61.05 at y −13.35…+13.35, ≤ 1.0; free of parts: pads Ø5.0 around the four screw holes at x 41.7 and 60.3, y ±13.35 | [der] |
| Display connection and harness drop | J4 x 30.8…32.1, y −6.25…+5.15, z 15.6…17.1; drop and fan x 30.8…36.2, y −7.0…+6.0, from the PCB top | J4 only in its zone; the drop free of parts | [der] |

**Gap between the cell and U14.** The PCB bottom rests on the boss tops of the
bottom shell, so the PCB thickness tolerance acts upwards and does not reduce the gap. The cell
rests on the battery cover. The gap therefore depends on two printed heights, each held to ±0.15:

| Item | Value |
|---|---|
| PCB bottom, on the boss tops | z 14.0 ± 0.15 |
| Lowest point of U14 with solder | 0.7 below the PCB bottom |
| Cell top after cycling, on the floor of the cover recess | z 1.6 ± 0.15 + 11.0 max [18] |
| Gap, nominal | 14.0 − 0.7 − 12.6 = 0.70 |
| Gap, worst case | 0.70 − 0.15 − 0.15 = 0.40 |

U14 lies in its zone over the middle of the cell, at x 53.2, y −11.5. The rest of
the cell bay has 1.4 between the cell after cycling and the PCB bottom, 1.1 at the worst case of the
printed heights.

**Thermal gel on U14.** Parker Chomerics THERM-A-GAP GEL 35VT [38] couples U14 to the face of the
cell. The gel is "fully cured" and needs "no secondary curing" [38]; it is tacky, insulating (8 kV/mm, 10¹³ Ω·cm),
conducts 3.5 W/(m·K), resists slump in vertical application and is reworkable [38]. A printed gauge,
FIX2, sets the dose: it lies on the PCB bottom around U14, located on the two display screw heads at
y −13.35, and its top face stands 4.3 above the PCB bottom around a Ø8.0 window. Gel dispensed onto
U14 inside the window, clear of its wall, and drawn off flat along the gauge top forms a dome of
about 60 to 220 mm³. Jauch gives only a maximum thickness for a new cell [18]; the assembly measures
each cell and takes cells of 9.0 to 10.0. Between the PCB bottom and a 9.0 cell lie 3.70 with both
printed heights 0.15 off, 0.45 less than the dome on the shortest printed gauge. After cycling, with
the heights the other way round, 0.40 remain under U14 and 1.10 under the PCB around it; the largest
dose then spreads over Ø16.1, onto the nearer display screw head and the PCB bottom, where no other
part lies within 12. The gel flows aside as the gap closes; its data sheet calls the compression
force very low and gives no figure [38]. A trial closing shows the contact before the final one
(section 12, U14 gel).

## 8. Cell, connector, wire path and battery cover

- **Cell bay:** x 9.5…62.5, y ±17.75, z 1.6…14.0. The cell lies flat on the cover's inner
  face, 0.4 below the bottom wall's inner face, which leaves 1.6 of cover under it, with its leads at the rear end; after
  cycling it reaches z 12.6 [18]. Ribs of the bottom shell locate it in x
  and y with 0.5 play.
- **Connector:** J3 is a through-hole PH header, JST B2B-PH-K-S, hand-soldered on the PCB bottom in
  the rear zone, body x 4.3…8.8, y −6.88…−0.98, mated plug down to z 6.0 [14]. Its pins come through
  to the PCB top at x 6.0, clear of D2. The cell's PHR-2 plug enters
  from below; with the cover off the operator lifts the cell out and pulls the plug down without
  tools, gripping it from the +y and +x sides, which stay free down to the cover opening.
- **Wire path:** from the cell's rear end (x 10.0) the two wires run up into the plug at z 6.0.
  The plug lies 2 to 8 mm behind the cell's rear end, so the 70 mm leads leave slack, folded in the
  rear zone (x 2.0…9.5, y −8.0…+10.0, z 2.0…6.0), which lets the cell come out before the plug
  is pulled.
- **Battery cover:** a 1.6 plate that forms the rear underside, x 0…64.0, y ±19.0, R3 corners, its inner face flat at the cell seat, z 1.6; at the rear it forms the R3 edge up to z 1.6, and the rear wall of the bottom shell comes down to 0.15 above it, so it ends at its full thickness. The cover prints with its inner face on the plate, so all it carries stands out of its outer face.
- **Cell cutoff and its pocket:** the cell cutoff in RT2's lead, Sensata Airpax 67L040 (TO-220, 10.16 × 4.70, 15.24 from the leads to the bracket end [40]), does not fit on the cell's rear face beside J3 or between the cell and the PCB. Its copper bracket lies flat on the cell's underside, x 13.0…28.24, y +0.42…+10.58, the face that a warm surface or the sun on the battery cover heats first, its leads towards the cell's rear face. The battery cover carries a pocket for it, printed in one piece with the cover; the cell rests on the cover's inner face around the pocket, so nothing presses the cutoff against the pouch at any cell thickness. Cells are measured and taken at 51.5 to 52.0 long and 34.0 to 34.5 wide; the cutoff, placed from the cell's rear face and +y side within 0.3, then sits 0.8 to 1.3 from its nominal place. The pocket leaves 0.25 around the largest part under its tape, and around its sleeved joints, wherever they sit, for a printed wall 0.15 off and 0.1; 0.55 or more below them, for a printed height 0.15, a sag of 0.3 of the bridged ceiling and 0.1; and 0.31 to its 45° ceiling chamfers, for a printed wall and height together. Its end walls stand 0.25 further back, so that the cover's swing keeps those 0.25. Its walls and floor are 1.2 thick, without a seam, and it stands 5.49 below the cover's outer face over the body and 4.14 over the lead room. Along any path the cutoff keeps 8.0 or more to the cover's edge gap, to the gaps round the rear feet, to the seam under the rear wall and to the cover screw. The cutoff moves to a new cell with the NTC.
  Two tabs at its front edge, at y ±10.5…18.0 beside the adapter flange, end in hooks 1.3 in front of
  the edge, 0.8 thick, whose flat underside lies over a lip of the bottom wall 0.65 thick, 0.15 below
  it; with the cover at its rear stop, 0.15 back, and the hook and lip tips each printed 0.15 short,
  0.40 of hook remains over the lip, and 0.10 with both rear stops at their limits as well (feet faces,
  clearance hole and insert hole 0.15 each, the insert's seat 0.1). One ISO 7045 M2.5 × 6 screw at x 5.5, y −12.0 holds its rear
  end. The cover has no opening aid: with the screw out, the pocket gives the grip that swings its rear
  down about the hooks. A boss Ø7.6, 1.9 proud of the outer face, takes a counterbore Ø5.6 × 2.3, so the head
  (Ø5.0 × 2.1 [17]) sits flush on 1.2 of material with the captive ring at the inner face; the
  bottom-shell boss stands on the inner face, and 4.8 of thread engages its insert. The front
  edge has a notch R6.05 around the adapter opening, so 1.2 of bottom wall stays between them.
- **Opening:** the cover opening passes the cell (52.0 × 34.5) with 0.5 per side and exposes J3.
  The H1 and BC bosses and their ribs stay clear of the cell's path.

## 9. Acoustic path and chestpiece adapter

The Riester 13231 is a double chest-piece [19]. A double chest-piece selects bell or diaphragm by
turning the head on its stem [est], so the stem lies horizontal when the
diaphragm faces the patient. The adapter is therefore an elbow: it takes the stem in a horizontal
bore and turns the sound path up to the microphone.

**Fixed interface** (the PCB and the housing depend on it):

| Item | Value |
|---|---|
| Acoustic hole and microphone port | x 69.0, y 0 |
| Seal | gasket Ø6.0 / Ø2.5, 1.0 thick, compressed to 0.75 between the column top (z 13.25) and the PCB bottom |
| Column | Ø9.0 through the Ø9.4 bottom-wall opening, z 0…13.25, with a Ø2.0 channel up to the gasket |
| Flange | x 64.5…81.5, y ±10.0, widened to ±13.0 at x 75.5…81.5 around the screws, with a 45° widening from x 73.0, z −2.0…0, against the housing underside |
| Fixing | 2 × ISO 7045 M2 × 6 from below through Ø2.4 holes in the flange into ruthex RX-M2x4 inserts at x 79.0, y ±10.5. The inserts are pressed in flush from the underside into Ø3.2 × 5.0 holes through the bottom wall into Ø5.8 bosses (z 2.0…7.0) [16], so they sit at z 0…4.0 and the screw, from its head under the flange at z −2.0 to its end at z 4.0, engages their full 4.0. The heads (Ø4.0 × 1.6 [17]) sit in Ø4.4 recesses under the flange |
| Chestpiece axis | x 103.0, y 0; Ø38 bell rim on a Ø39 × 1.0 elastomer support pad under the housing, with a half ring around the rear half of the bell |
| Load path | thumb force → top shell → H4/H5 and walls → bottom shell → pad → head; the stem only locates the head |

**Patient protection, design target.** The metal chestpiece is the only part that touches the
patient; it is a type BF applied part. The housing is designed so that two means of patient
protection (2 × MOPP) for a working voltage of 250 V rms separate the chestpiece from every
conductor of the electronics while a USB-C supply charges the device, with the values of IEC 60601-1
as quoted in [27][29][30].

| Item | Target | Design |
|---|---|---|
| Creepage | 8.0 (Table 12 as quoted [29][30]) | 9.8 at the shortest, adapter insert to SW1; 9.41 with every gap 0.35 shorter for the screw play in the PCB holes (0.1), the print tolerance (0.15) and the seat of an insert in its hole (0.1). The adapter screws and inserts count with the chestpiece, the inserts at their knurl diameter |
| Air clearance | 5.0 (Table 12 as quoted) | as creepage: the distances are straight lines between conductors, which no air or surface path undercuts |
| Metal parts on no net | the gaps on either side of a part, and along a chain of parts, add; a gap under 1.5 counts as zero, which is not smaller than the narrow-gap widths quoted for the standard | the H1 screw and all inserts sit in non-plated holes; the H2 to H5 screws are polyamide 66 |
| Board copper | no copper on any layer within Ø8.0 around H2, H3, H4 and H5 | section 13; it keeps the target if a steel screw replaces a polyamide one |
| Display, harness and controls | as creepage | the display module, its screws, the harness with its solder joints, J4 and the SW2 terminals count as conductors of the electronics; 13.0 counted at the shortest, through the H2 insert |
| Acoustic bore and shell seam, dry | as creepage | 25.5 along the centre line of the channel from the stem tip to the PCB, 23.4 along its wall round the inner corner of the elbow; 10.7 + 0.9 through the shell seam |
| Wet paths after cleaning or condensation, solid insulation, dielectric strength 4000 V for 1 min (Table 6 as quoted), patient leakage 100 µA in normal condition and 500 µA in single fault (Table 3 as quoted) | — | a test on the assembled device; the geometry does not cover them |

**Chestpiece geometry** (from the catalogue and the patent):

| Parameter | Value | Source |
|---|---|---|
| Diaphragm, rim, bell rim | Ø44, Ø52, Ø38 | [19] |
| Head height (diaphragm plane to bell face) | 22.0 | [est] |
| Head body diameter | 47.0 | [est] |
| Stem outer diameter | 4.8, press fit | [20] |
| Stem axis above the diaphragm plane | 12.5 (z −10.5) | [est] |
| Stem tip | x 70.0 (10.0 beyond the head body) | [est] |
| Neck | x 64.5…79.0, y ±6.0, z −14.5…−2.0, bore Ø4.8 along the stem | [der] from the values above |

The adapter locks the head's rotation in the diaphragm position, so the closed bell side cannot
be selected. The microphone sits 34 mm behind the chestpiece axis; the channel from the stem tip
to the port is about 24 mm long and Ø2.0.

## 10. Controls and one-hand use

- **Thumb rest over the chestpiece:** the thumb presses the chestpiece onto the patient through a
  fixed dish at x 103.0, not through the button; the head rests on a pad directly below the dish. The contact pressure therefore cannot trigger
  Start/Stop, and the module and the acoustic column carry no button force.
- **Start/Stop behind the thumb rest:** x 80.0, 23 mm behind the dish, reached by flexing the
  thumb back. The round display (x 51.0), the filter slide (x 24.0) and the status light (x 12.0)
  follow behind it on the centre line.
- **Volume wheels:** high on both side walls at x 84.0, between the thumb rest and the button. The
  thumb of either hand slides off the top onto the wheel and rolls it forwards or backwards. Guard
  ribs along the window edges stand 0.2 beyond the rim, so the side of the hand or a surface the
  device lies on does not turn a wheel.
- **Rear end:** jack, USB-C and charge light away from the patient.
- **BOOT and RESET** stay inside: the USB Serial/JTAG controller resets the chip and enters
  download mode over USB, so the buttons serve only service with the housing open.

### Signals the firmware reads

| Control | Signal | Source |
|---|---|---|
| E1, E2 | 12 detents and 12 pulses per revolution: one full A/B cycle, four quadrature edges, per detent. The A and B levels at rest in a detent are not specified, so a step is counted per full cycle and not from the resting level | [3] |
| E1, E2 direction | Seen from the shaft end, which is from above, clockwise rotation changes A before B | [3] |
| W1 (left, E1), volume up | rim rolled towards the front: E1 turns clockwise seen from above, A changes before B | [der] from the wheel position and [3] |
| W2 (right, E2), volume up | rim rolled towards the front: E2 turns counter-clockwise seen from above, B changes before A | [der] from the wheel position and [3] |
| Volume | Volume steps = count of E1 − count of E2, with each count positive when A changes before B; one detent of either wheel is one step | [der] |
| SW2 Raw | knob at the rear position, x 22.0: switch position c, terminals 3–1 and 7–5 closed | [22], [der] |
| SW2 Murmur | knob at the middle position, x 24.0: switch position b, terminals 3–2 and 7–6 closed | [22], [der] |
| SW2 BPM | knob at the front position, x 26.0: switch position a, terminals 3–4 and 7–8 closed | [22], [der] |
| SW2 footprint | two poles, terminals 3 and 7 common. Terminals 1, 2, 3, 4 on the −y side at x 20.0, 22.0, 26.0, 28.0; terminals 5, 6, 7, 8 opposite them on the +y side. Both poles are wired in parallel, so each position closes two contacts | [22] |

The top shell carries "+" at the front end and "–" at the rear end of each wheel slot and R, M, B
beside the filter slot, rear to front.

## 11. Parts that differ from the component assessment

| Function | Component assessment | Interface | Reason |
|---|---|---|---|
| Volume encoder | Alps EC10E1220501, horizontal | **Alps EC05E1220401**, vertical, SMD | The EC10E's shaft axis is 9.0 above the board and its body 12.6 high [4]. Over the cell the PCB top is at z 15.6, so a wheel on it ends far above the 25.0 inner top; the 7 mm variant EC10E1220505 still puts the axis at z 22.6 [4]. The EC05E is 2.8 high (2.7 body and a 0.1 step) with a vertical through-hollow shaft [3], so an Ø18 wheel lies parallel to the PCB and its rim leaves through the side wall. Same maker, 12 pulses, 100,000 cycles, reflow-solderable for JLCPCB assembly. Mouser and DigiKey stock it; LCSC lists it (C116648) |
| Cell connector | JST S2B-PH-K-S, right angle, through hole | **JST B2B-PH-K-S**, vertical, through hole, PCB bottom, hand-soldered | The plug must be reachable from the battery bay below the PCB; a vertical header on the bottom side takes the plug from below |
| Charge indicator | KT-0603 LED, light path open | **LTST-S270KGKT** side-view LED + **PLP2-100-D** | Shines straight through the rear wall at the board edge; no right-angle pipe needed |
| Status light pipe | PLP2-xxx, length open | **PLP2-375** | 9.53 body length closes the LED-to-surface distance to 0.72 [13] |
| Filter switch | C&K OS103011MS8QP1, SP3T, through hole | **C&K JS203011SCQN**, DP3T, SMT gull wing | The switch sits over the cell bay. The OS103011MS8QP1's PC pins reach 2.8 below its body [7]; cut to 0.5 they leave 0.5 nominal to the cell after cycling, which the printed-height tolerances of section 7 and the cut length tolerance consume. The JS203011SCQN has no part below the PCB, keeps the top actuator and its 2.0 travel per position with a detent [22], and is reflow-soldered by JLCPCB (LCSC C2799350) |

## 12. Assembly order

The housing is assembled upside down, so that the loose controls rest in their openings and the
wheels on their bearing collars until the PCB holds them. Every step moves its parts along a straight
path into their final position; the envelope check moves each part along that path against all
parts placed before it.

Face down, the top shell lies in an assembly nest: a printed cradle with a locating rim and
pockets under the Start/Stop cap (x 80.0, 1.0 proud), the status light pipe (x 12.0) and the
filter knob over its travel (x 22.0…26.0, 2.0 proud), and gaps in its rim beside the wheel guard
ribs. The pockets keep the bench off the cap and
the knob, which both sit on their switch: the TL1240RQ has 0.25 travel [6], so a flat bench would
put the force of the shell screws onto its end stop and onto the slide actuator. A foam mat at
least 3 thick serves when no nest is at hand.

| Step | Parts | Path (housing coordinates) |
|---|---|---|
| 0 | PCB with its parts, before the housing: SW1, J3, U14, the J2 stakes, RT2 and the cell cutoff in RT2's lead soldered by hand (RT2's bead and the cutoff stay loose), the cutoff's leads cut to 4 and each joint in its own heat-shrink sleeve; R3 not fitted (bench state, board release README, Release states); the installed cutoff shown to open, warmed alone with the board unpowered (TP36 to GND from RT2's value to ten times that value or open), before any cell is connected; firmware flashed over USB-C and the bring-up of the board release README passed on the open board, where BOOT, RESET and the test points of both sides are reachable (item 2, the bench state; item 3, R3 soldered and attended charging, with the U14 trip test; item 4, the TS paths; the forced switch-off on every board); a jumper cut for a check (JP1, JP2) bridged again with solder before the board goes into the housing | — |
| 1 | Support tubes of the bottom shell broken off; heat-set inserts pressed: five RX-M2.5x5.7 into the top-shell bosses, and into the loose bottom shell one RX-M2.5x5.7 into the cover-screw boss and two RX-M2x4 flush into the adapter bosses at x 79.0, y ±10.5 | — |
| 2 | Status light pipe LP1 pressed into the top shell from outside, the top face up; the support ring broken out of the lens pocket, a ring of 3M 467MP laid on the pocket floor around the window and the lens LENS1 pressed onto it | along −z |
| 3 | Top shell laid face down into the assembly nest | — |
| 4 | Start/Stop cap CAP1 and filter knob extender KNOB1, laid into their openings from inside | along +z |
| 5 | Wheels W1 and W2, hex shaft up, laid onto their bearing collars; the rim enters the slot from the open split side | along +z |
| 6 | PCB with its parts and the display module mounted on it. The PH2.0 connector is unsoldered from the module; the pad row is measured and the eight wires are cut to their lengths and soldered to the module pads, pad k's wire to module pin 9 − k, and taped flat to the module back (display wires, below). The standoff bores, the PCB, the frame columns and the screws are measured and each screw is chosen (display screws, below). The spacer frame DSPF stands on the PCB over H6 to H9, the module lies on it, and the four screws are driven in from the PCB bottom with a Torx T4 driver until the heads sit on the board, no further. The wires gather behind the module board and are soldered to the J4 pads and taped flat beside them. The PCB goes in face down; the jack nose enters the rear notch, the encoder hex holes take the wheel shafts (turn a wheel until its hex enters) and the slide actuator enters the knob socket (knob at the middle position) | along +z |
| 7 | Bottom shell with its cover-screw and adapter inserts, its tongues entering the jack notch and the wheel slots | along +z |
| 8 | Five M2.5 × 16 screws from the underside, steel at H1 and polyamide 66 at H2 to H5; then the USB check: with a USB-C cable connected, the device runs and Start/Stop, the filter knob in its three positions and both wheels act through the housing | along +z |
| 9 | Charge light pipe LP2 pressed in horizontally from the rear; the housing stays upside down | along +x |
| 10 | Gasket bonded into the seal rim of the chestpiece adapter AD1; AD1 with two ISO 7045 M2 × 6 screws, from below | along +z |
| 11 | Support pad PAD1 bonded under the front end | along +z |
| 12 | Chestpiece stem pushed into the adapter | along −x |
| 13 | U14 gel dosed with the gauge FIX2 (U14 gel, below). Leaded NTC TDK B57861S0103F040 and the cell cutoff, soldered in step 0 and led out through the cell-bay opening in step 7: the NTC taped upright with polyimide tape to the rear face of the cell beside its leads, leads up, the cutoff's bracket flat on the cell's underside under a strip of polyimide tape, its lead exit 3.0 from the cell's rear face and its edge 6.7 from the cell's +y side, measured within 0.3; its wires taped to the rear face on either side of the NTC, their spare length folded between the rear wall and the NTC; cell plugged into J3 and laid into the bay, the cutoff over the cover's pocket. Steps 14 and 15 as a trial closing, the cover and the cell out again for the imprint check, the cell back in the same place; then the cell check: without the USB-C cable the device starts from the cell, and with the cable the charge light comes on | along +z |
| 14 | Battery cover hooked in at the front and swung up | along +z |
| 15 | Battery cover screw ISO 7045 M2.5 × 6 | along +z |

The gasket and the pad are bonded with Loctite 406 instant adhesive; the silicone gasket is
primed with Loctite SF 770 first [24]. With the primer, an instant adhesive bonds silicone rubber about
three times as strongly as without [23]. The spare cell is a service part supplied with its PHR-2
plug crimped on, so that changing the cell needs no crimping tool.

**Display wires.** Waveshare gives no position for the pads of the removed PH2.0 connector; scaled from
its dimensioned back view of the module they lie at x 46.0 to 49.0 [31], and the harness space covers
a pad row anywhere at x 45.5 to 49.5. Measure, with the caliper on the module
back before the connector comes off, the distance from the axis of the two standoffs next to the
connector to the middle of its solder joints, and add 41.7; outside x 45.5 to 49.5 after a second
reading, the module stays unchanged and goes back for replacement. Measure again on the bare pads
after the connector is off: the row of the table nearest to that x gives each wire's length between its joint centres,
cut to ± 0.3. Over the whole range, with the measurement within ± 0.2, every wire then keeps 1.5 to 3.5
beyond its route, which the drop stores as a sideways bow, and with the screws out the module tilts up
37° or more about the rear edge of its board.

| Pad row x | Pad 1 | Pad 2 | Pad 3 | Pad 4 | Pad 5 | Pad 6 | Pad 7 | Pad 8 |
|---|---|---|---|---|---|---|---|---|
| 45.5 | 23.5 | 21.0 | 18.5 | 17.5 | 17.5 | 19.0 | 21.5 | 24.5 |
| 46.0 | 23.5 | 21.0 | 19.0 | 18.0 | 18.0 | 19.5 | 22.0 | 24.5 |
| 46.5 | 24.0 | 21.5 | 19.5 | 18.5 | 18.5 | 20.0 | 22.5 | 25.0 |
| 47.0 | 24.5 | 22.0 | 20.0 | 19.0 | 19.0 | 20.5 | 22.5 | 25.5 |
| 47.5 | 24.5 | 22.0 | 20.5 | 19.5 | 19.5 | 21.0 | 23.0 | 25.5 |
| 48.0 | 25.0 | 22.5 | 20.5 | 20.0 | 20.0 | 21.5 | 23.5 | 26.0 |
| 48.5 | 25.5 | 23.0 | 21.0 | 20.5 | 20.5 | 22.0 | 24.0 | 26.5 |
| 49.0 | 25.5 | 23.5 | 21.5 | 21.0 | 21.0 | 22.5 | 24.5 | 27.0 |
| 49.5 | 26.0 | 23.5 | 22.0 | 21.5 | 21.5 | 23.0 | 25.0 | 27.0 |

**Display screws.** Waveshare gives no thread depth for the standoffs. Measure, with a caliper that
reads to within 0.03: the depth b of each standoff bore, with a Ø1.0 pin pushed to the bottom (pin
length less its length above the standoff end); the PCB thickness t beside each hole; the height s
of each frame column; the length L under the head of each screw. The screw goes in by i = L − t − s:

| Measured | Screw |
|---|---|
| i < 1.12 | a longer screw of the lot, measured again; when no screw of the lot gives 1.12, a further pack |
| 1.12 ≤ i ≤ b − 0.32 | as it is |
| i > b − 0.32 | filed to t + s + b − 0.42, measured 0.1 shorter at most: an M2 nut screwed on past the cut, the tip filed flat and chamfered 0.3 × 45°, the nut unscrewed over the new end |
| b < 1.64 | none fits: the module stays unchanged and goes back for replacement (measured before any part is changed, below) |

With every reading 0.03 off, its tip then stays 0.2 or more short of the bore bottom, and it goes in
1.0 or more: the one-pitch lead-in and 1.5 pitches of full thread.

**U14 gel.** The cell measures 9.0 to 10.0 at its middle, the caliper jaws closed until they touch
(measured before any part is changed, below). With the housing upside down and the cover off, lay the gauge FIX2 on the PCB bottom in the bay,
its two holes over the display screw heads at y −13.35. Dispense the gel onto U14 inside the window,
clear of its wall, until the dome stands above the gauge; draw a straight edge along the gauge top to
take it off flat, and lift the gauge straight off. Close the device with the cell (steps 13 to 15),
then take the cover and the cell out again: the gel shows a flat imprint of the cell, Ø3.0 or more,
over U14, and the cell a matching mark. With a smaller imprint or none, add gel with the gauge and
repeat. Put the same cell back in the same place; the gel joins again. When the cell is changed, the
gel parts between the cell and U14: for a new cell, wipe the gel off U14 and the PCB with a lint-free
swab, dose it again with the gauge and repeat the trial closing.

**Measured before any part is changed.** On arrival, before the display connector comes off, the cell
leads are cut or the lens is bonded: the pad row and the four standoff bores of the display module
(display wires and display screws, above), the thickness, length and width of the cell (U14 gel, below; section 8) and the lens
(Ø35.9 to 36.1). A module whose pad row lies outside x 45.5 to 49.5 after a second reading, or one of
whose bores is below 1.64, a cell outside 9.0 to 10.0 and a lens outside its diameter stay unchanged
and go back to the seller for replacement: the wire table, the screw rule and the gel dose do not cover
them.

**Charge cut-off.** The cell cutoff in RT2's lead sets the charge limit at the cell: open at 35 to 45 °C,
it takes RT2 off the charger's TS input, and charging stops. RT2 on the cell stops charging below 1.9 to
6.3 °C and above 50.8 to 58.8 °C; U14 on the board stops it at 38 ± 1.5 °C and reads at most about half of
the cell's temperature through the gel. The board release README ("Charge cut-off at the cell", "Release
states") gives the part check of every cutoff, the board check of every board, the validation of every device
and the release state each of them sets. For the validation, in a room at 20 to 25 °C, the device is
closed with the validation cover FIX3, a copy of the battery cover with an exit through its plate behind
the cell, at x 3.25…10.1, y −7.95…−1.1, which passes the 5.9 × 4.5 body of the cell's plug and of the
adapter's header either way round, and a groove 0.4 × 1.4 in its inner face from x 34.0, y 0 to x 31.9,
y −3.4 and along y −3.4 to the exit. Its wires, each along a path the fit check keeps free, leave through
that exit: a wire from RT2's wire pad 1 and one from TP37 (CE), both coming down between the rear wall and
J3 at x 3.0 to 3.6, y −0.4 to +0.7, the second over the bulkhead at z 12.9; the adapter lead at J3 with
the cell's leads, the adapter's header and the cell's plug lying below the cover; the thermocouple on the
PCB bottom at x 53.2, y −2.0, outside the gauge FIX2 and the largest gel spread, its wire along y −0.4;
the thermocouple on the cell's top face at x 36.0, y 8.0, its wire along the PCB bottom and down behind
the cell; the thermocouple on the cutoff's bracket, its wire under the cutoff's body, between the sleeves
and up through the pocket's lead room; and the thermocouple on the cell's underside at x 34.0, y 0, under
the middle of the cover, in the groove. These are the one exception to a free PCB bottom over the cell
bay. After the validation the device is closed with its own battery cover.

**Conditions of use.** Charging and use follow the release state of the device (board release README,
Release states). Charge at room temperature, not in direct sun or on a warm surface. No use on a patient
while USB-C is connected until the assembled device has passed the dielectric-strength and leakage tests
with the intended supply.

## 13. PCB layout requirements

The PCB layout meets these items in addition to the outline, the holes and the part positions:

| Item | Requirement | Section |
|---|---|---|
| PCB bottom over the cell bay, x 9.5…62.5, y ±17.75 (u 7.8…60.8, v 0.25…35.75) | No part, through-hole lead, peg, test point or label, except U14 inside x 20.0…55.0, y ±15.0 (u 18.3…53.3, v 3.0…33.0), at most 0.7 below the PCB bottom with its solder, and the display screw heads, at most 0.6 | 7 |
| J3, JST B2B-PH-K-S, bottom side, through hole, hand-soldered | Body x 4.3…8.8, y −6.88…−0.98 (u 2.6…7.1, v 11.12…17.02); pins at x 6.0, y −4.93 and −2.93 (u 4.3, v 13.07 and 15.07), holes Ø0.7 +0.1 [14]. Mated height 8.0, plug down to z 6.0. The bottom of the board under the body and the plug is free of other parts, so the plug comes out downwards; on the top side the pins with their solder stay 1.0 from D2 | 6, 7, 8 |
| J3 to J2 | The J3 body and pin pads keep ≥ 0.3 copper clearance to the J2 shell-stake pads, which start at y +0.63 (v 18.63) | 8 |
| J2, GCT USB4105-GF-A-120, top side | Footprint origin u 5.12, v 23.5; shell front x 1.85 (u 0.15), 0.15 behind the PCB edge and 0.35 from the rear wall; opening centre y +5.5. Shell stakes 1.20 ± 0.15, the longest of GCT's 0.60, 0.95 and 1.20 options [9], so the stakes end inside a 1.44 board; they are hand-soldered from the bottom side, the joints at most 1.0 below the PCB | 6 |
| SW1, E-Switch TL1240RQ, top side, through hole | Centre x 80.0, y 0 (u 78.3, v 18.0). Leads cut to ≤ 1.5 below the PCB bottom; they lie outside the cell bay and keep 5.7 to the adapter bosses | 6 |
| Through-hole leads on a 1.44…1.76 board | The J3 pins, 3.4 below the seating plane [14], stand 1.64…1.96 beyond the PCB top. JST lists the B2B-PH-K-S for boards 0.8 to 1.6 [14]; on a 1.76 board the pin end still shows in the solder, which IPC-A-610 requires for leads in plated holes, with connector leads exempt from the maximum protrusion [35]. The SW1 terminals (3.5 [26]) stand 1.74…2.06 beyond the PCB bottom and its LED leads (4.0 and 5.0 [26]) 2.24…3.56 before they are cut. The J2 shell stakes (0.95 ± 0.15 [9]) end inside the board | 6, 8 |
| SW2, C&K JS203011SCQN (LCSC C2799350), top side, SMT | Centre x 24.0, y 0 (u 22.3, v 18.0), slide along x. Land pattern of the maker: eight pads 1.2 × 2.5 at x 20.0, 22.0, 26.0, 28.0 (u 18.3, 20.3, 24.3, 26.3) in two rows centred at y ±2.75 (v 15.25 and 20.75). Terminals 1…4 on the −y row with terminal 1 at x 20.0, towards the rear; terminals 5…8 on the +y row opposite them. Body 13.0 × 3.6 (x 17.5…30.5, y ±1.8) and pads stay free of other parts | 6, 10 |
| SW2 nets | Terminals 3 and 7 to GND; 1 and 5 FILTER_RAW; 2 and 6 FILTER_MURMUR; 4 and 8 FILTER_BPM. The positions then read Raw, Murmur, BPM from rear to front | 10 |
| E1, E2 signals | Volume-up direction of each encoder | 10 |
| BC boss keep-out | Bottom side only; the top side above it is free for J1 | 4, 7 |
| Antenna | No copper, part or mounting hole in the antenna area beyond the PCB front edge; the PCB panel keeps 7 mm free in front of that edge | 3, 7 |
| Mounting holes H2, H3, H4, H5 | No copper on any layer within Ø8.0 of the hole axis (u, v as section 4) | 9 |
| Cell NTC | Two wire pads on the PCB bottom within x 2.5…10.0, y +3.0…+8.0 (u 0.8…8.3, v 21.0…26.0), for the leads of the TDK B57861S0103F040 on the cell [32] | 7 |
| E1, E2 | Shaft axes at x 84.0, y ±15.5 (u 82.3, v 33.5 and 2.5). The encoder bodies then reach the PCB edge at y ±18.0, so a courtyard check reports them at the outline | 6 |
| D1 | Centre x 12.0, y 0 (u 10.3, v 18.0) | 6 |
| MK1, TDK T5848 | Sound port on the acoustic hole at x 69.0, y 0 (u 67.3, v 18.0); hole Ø0.6, inside the pin 3 seal ring, within the 0.5…1 the maker recommends [5] | 6, 9 |
| U14 | On the PCB bottom inside x 20.0…55.0, y ±15.0 (u 18.3…53.3, v 3.0…33.0), at most 0.7 below the PCB bottom with its solder, and at least 0.25 from the display screw heads | 7 |
| Display | Four plain holes Ø2.2 without plating [36] at x 41.7 and 60.3, y ±13.35 (u 40.0 and 58.6, v 4.65 and 31.35), H6 to H9, for the M2 ultra-low-head display screws from the bottom; pads Ø5.0 around the holes free of parts on the top and Ø4.5 around them on the bottom for the heads. J4: eight wire pads at 1.5 pitch in a row along y, centres x 31.45 (u 29.75), pad 1 at y +4.70 (v 22.70) to pad 8 at y −5.80 (v 12.20), pads x 30.8…32.1, y −6.25…+5.15 (u 29.1…30.4, v 11.75…23.15), joints at most 1.5 high, the wires arriving from +x. Harness drop x 32.1…41.0, y −6.0…+7.0 (u 30.4…39.3, v 12.0…25.0) free of parts. Under the display module (Ø37.5 at x 51.0, y 0, and its tab to x 72.7, y ±8.5): top-side parts ≤ 4.5 high; under the harness, x 41.0…50.5, y ±8.0 (u 39.3…48.8, v 10.0…26.0), ≤ 2.2; under the bars of the spacer frame, x 41.7…60.3 at y ±(12.6…14.1) (u 40.0…58.6, v 3.9…5.4 and 30.6…32.1) and x 59.55…61.05 (u 57.85…59.35) at y −13.35…+13.35, ≤ 1.0 | 6, 7 |

The PCB outline, its z position, the mounting holes and the encoder, jack, microphone and LED
positions are given in sections 3, 4 and 6.

## Sources

1. Espressif Systems, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, Fig. 10-1 (18.0 × 25.5 × 3.1 ± 0.15, antenna area 6.0) and Fig. 11-1 (land pattern). https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf, accessed 2026-12-01.
2. Espressif Systems, *ESP32-S3 Hardware Design Guidelines: PCB Layout Design*, section "General Principles of PCB Layout for Modules" (antenna outside the base board, 15 mm clearance in the housing). https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html, accessed 2026-12-01.
3. Alps Alpine, *EC05E series, EC05E1220401* product sheet (vertical, 12 detents / 12 pulses, detent torque 1.6 ± 1.3 mN·m, 100,000 cycles, body 5.7 × 6.2 × 2.7 with a 0.1 step beyond the top face and no tolerance on these heights, shaft hole hex 1.72/1.73 × 2.7, land pattern), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/407056d724234e6f9f4337d685380e91.pdf?productCode=C116648, accessed 2026-12-01. Same dimensions in Alps Alpine, *Encoders, 5mm Size Hollow Shaft Type EC05E Series* catalogue, update 2510, drawing No. 3. https://tech.alpsalpine.com/cms.media/product_catalog_ec_03_ec05e_en_2ceb5ed543.pdf, accessed 2026-12-01. Availability: Mouser 688-EC05E1220401, https://www.mouser.com/ProductDetail/Alps-Alpine/EC05E1220401, accessed 2026-12-01.
4. Alps Alpine, *Encoders* catalogue pp. 271 and 301 (EC10E mounting heights 7 / 9 / 11 mm, overall heights 10.6 / 12.6 / 14.6 mm), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/71f9ec2580d34b0fb945e182408ca223.pdf?productCode=C160889, accessed 2026-12-01.
5. TDK InvenSense, *T5848 Bottom Port I2S Digital Output Multi-Mode Microphone*, DS-000479 Rev 1.1, 2026-09-15, Fig. 37 and 39 (3.50 × 2.65 × 0.98, 8 terminals, sound port Ø0.375 inside the pin 3 seal ring Ø1.025…Ø1.625, 0.708 from the package centre along its length, derived from the land pattern) and section 9 (PCB sound hole 0.5 to 1, not smaller than the port). https://d17t6iyxenbwp1.cloudfront.net/s3fs-public/2026-10/DS-000479%20T5848%20Datasheet%20v1.1.pdf, accessed 2026-12-03.
6. E-Switch, *Series TL1240 Tact Switches Illuminated*, catalogue p. 42 (6.0 × 6.0, plunger 7.20 above the board, travel 0.25, 160 ± 50 gf). https://www.e-switch.com/wp-content/uploads/2022/06/TL1240.pdf, accessed 2026-12-01.
7. C&K, *OS Series Miniature Slide Switches*, catalogue pp. I-37 to I-43, 2017-08-08 (OS103011MS8QP1: body 12.6 × 4.3, actuator top 8.0, 2.0 travel per position), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/9e68893bade4341f8dc17b91bf8fc979.pdf?productCode=C221831, accessed 2026-12-01.
8. Same Sky, *SJ-352X-SMT Audio Jack*, datasheet dated 2025-04-15 (body 14.5 × 6 × 5, nose 2.5 × Ø5.0, plug opening Ø3.60, plug axis 2.5 above the board). https://www.sameskydevices.com/product/resource/sj-352x-smt.pdf, accessed 2026-12-01.
9. Global Connector Technology, *USB4105 USB Type C Receptacle for USB 2.0, SMT Type, PCB Top Mount*, drawing rev B4 (8.94 × 7.35 × 3.31, shell stake length 0.60, 0.95 or 1.20 by the part-number suffix, ± 0.15 as drawn for 0.95, opening 8.34 × 2.56, opening centre 1.73 above the board read from the side view, plug overmould 6.5 max, 1.85 min between overmould and receptacle face). https://gct.co/files/drawings/usb4105.pdf, accessed 2026-12-01.
10. Lite-On, *LTST-C19HE1WT*, DS22-2008-0044, 2019-05-08 (1.6 × 1.6 × 0.35). https://optoelectronics.liteon.com/upload/download/ds22-2008-0044/ltst-c19he1wt.pdf; LCSC C458749, https://www.lcsc.com/product-detail/C458749.html; both accessed 2026-12-01.
11. Lite-On, *LTST-S270KGKT* side-looking chip LED (1.60 × 1.15, height 0.60 max, right angle), DigiKey product data. https://www.digikey.com/en/products/detail/lite-on-inc/LTST-S270KGKT/386893; LCSC C125113, https://www.lcsc.com/product-detail/C125113.html; both accessed 2026-12-01.
12. Bivar, *PLP2-XXX-D press-fit panel-mount light pipe*, drawing rev A, 2015-07-15 (pipe Ø2.8, flange Ø3.3 × 0.8, panel hole Ø2.92, panel 1.19 to 2.36). https://www.bivar.com/parts_content/Datasheets/PLP2-XXX-D.pdf, accessed 2026-12-01.
13. Mouser, *Bivar PLP2-375* (body length 9.53). https://www.mouser.com/ProductDetail/Bivar/PLP2-375?qs=6qR8IwHvvodyTpQCS4DCvQ%3D%3D, accessed 2026-12-01.
14. J.S.T. Mfg., *PH Connector, 2.0 mm pitch, disconnectable crimp style connectors*, catalogue TSSC017.01, pp. 1–2 (B2B-PH-K-S: B 5.9, depth 4.5, height 6, pins 0.5 square 3.4 below the seating plane, holes Ø0.7 +0.1, PCB 0.8 to 1.6, mated height 8.0; PHR-2: B 5.8, height 6.35), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/6324c8615b21464c92f0a46fe6f6545c.pdf?productCode=C131337, accessed 2026-12-03.
15. XKB Connection, *TS-1187A-B-A-B* (5.1 × 5.1 × 1.5), LCSC C318884. https://www.lcsc.com/product-detail/C318884.html, accessed 2026-12-01.
16. ruthex, *RX-M2.5x5.7* and *RX-M2x4* threaded inserts (RX-M2x4 knurl Ø3.6, 3DJake dimension table, https://www.3djake.com/ruthex/threaded-insert-m2-70-pieces, accessed 2026-12-03; Ø4.6 × 5.7, hole Ø4.0, wall ≥ 1.6, depth ≥ L + 1; M2: hole Ø3.2, wall ≥ 1.3, depth ≥ 5.0). https://www.ruthex.de/en/products/ruthex-gewindeeinsatz-m2-5-70-stuck-rx-m2-5x5-7-messing-gewindebuchsen, accessed 2026-11-30; values as listed in [chestpiece-and-mechanical-parts.md](../requirements/chestpiece-and-mechanical-parts.md).
17. ISO 7045:2011, *Pan head screws with type H or type Z cross recess* (M2.5 head Ø5.0 max × 2.1 max; M2 head Ø4.0 max × 1.6 max).
18. Jauch Quartz, *LP103450JH+PCM 2 wires 70 mm*, MATD 246520 Rev. 1.1, 2024-08 (length 52.0 max, width 34.5 max, thickness 10.0 max as delivered and 11.0 max after cycling). https://www.jauch.com/downloadfile/66cedf5839843f10180fc6f4cdf848212/matd_246520_lp103450jhpcm2ic2_wires_70mm.pdf, accessed 2026-11-30.
19. Rudolf Riester GmbH, *Stethoscopes: cardiophon 2.0, duplex® 2.0* catalogue (double chest-piece 13231, diaphragm Ø44, non-chill rims 13240 Ø52 and 13241 Ø38). https://www.ecomed.com.au/wp-content/uploads/wpallimport/files/documents/riester-stethoscopes.pdf, accessed 2026-11-30.
20. Research Corporation, *Electronic stethoscope*, US Patent 4,598,417 (stem 3/16 in ≈ 4.8 mm). https://patents.google.com/patent/US4598417A/en, accessed 2026-11-30.
21. JLCPCB, *PCB capabilities* (FR4 thicknesses 0.4 to 2.0 mm, including 1.6 mm; thickness tolerance ±10 % for boards 1.0 thick or more; outline tolerance ±0.2 mm regular for CNC routing). https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-03.
22. C&K, *JS Series Sub-Miniature Slide Switches*, catalogue pp. I-49 to I-60, 2019-11-11, p. I-51 (JS203011SCQN: DP3T, body 13 × 3.6 × 3.5, actuator 1.5 × 1.5 × 2.0 above the body, travel 2 per position, positive detent, terminals 3 and 7 common, land pattern 8 pads 1.2 × 2.5 on 2 / 4 / 2 pitch, rows 3.0 apart inside and 8.0 outside, no posts), LCSC copy. https://datasheet.lcsc.com/datasheet/pdf/6b3e64be1d585daee883fec39a25dec7.pdf?productCode=C2799350; LCSC C2799350, https://www.lcsc.com/product-detail/C2799350.html; both accessed 2026-12-01.
23. Henkel, *The Loctite Design Guide for Bonding Rubber and Thermoplastic Elastomers*, volume 3, LT-2662A, 2011, pp. 62–63 (silicone rubber: Loctite 401 shear strength 70 psi alone, 220 psi with Loctite 770 primer; relative performance "high" for the primed instant adhesive). https://dm.henkel-dam.com/is/content/henkel/lt-2662a-brochure-design-guide-for-bonding-rubber-and-thermoplastic-elastomers-volume-3-2011, accessed 2026-12-01.
24. Henkel, *Technical Data Sheet LOCTITE 406*, February 2012 (ethyl cyanoacrylate for bonding plastics and elastomeric materials) and *Technical Data Sheet LOCTITE SF 770*, May 2021 (primer for low-energy surfaces before LOCTITE cyanoacrylates). https://datasheets.tdx.henkel.com/LOCTITE-406-en_GL.pdf and https://datasheets.tdx.henkel.com/LOCTITE-SF-770-en_GL.pdf, both accessed 2026-12-01.
25. USB Implementers Forum, *Universal Serial Bus Type-C Cable and Connector Specification*, Release 2.5, March 2026, Figure 3-3 (plug overmould 12.85 × 7.0 maximum, starting 6.65 behind the plug front) and Figure 3-82 (recommended minimum plug overmould clearance, 0.05 to the product surface). https://www.usb.org/sites/default/files/USB%20Type-C%202.5%20Release%20202603.zip, accessed 2026-12-03.
26. E-Switch, *TL1240RQ*, drawing P010361 rev E (body 6.00 square, plunger 4.50 across two prongs with snap hooks at the top and an LED lens between them, 7.20 above the board, travel 0.25 +0.2/−0.1, 160 ± 50 gf). https://configured-product-images.s3.amazonaws.com/2D/specs/TL1240RQ.pdf, accessed 2026-12-03.
27. IEC 60601-1:2005+AMD1:2012+AMD2:2020, *Medical electrical equipment, Part 1: General requirements for basic safety and essential performance*. The values of its Tables 3, 6 and 12 used here are quoted from [29] and [30].
28. Fastenright, *Plastic Phillips pan head screws, DIN 7985 / ISO 7045, PNFS14* (polyamide 66; M2.5 head Ø5.0 max × 2.12 max). https://www.fastenright.com/general-fixings/plastic-phillips-pan-screws-din-7985/pnfs14, accessed 2026-12-03.
29. Biersach, B., *IEC 60601-1:2012 (Ed 3.1) MECA Evaluation Package*, beta, Medical Equipment Compliance Associates, 2018-11-24, p. 3 (Tables 3, 6 and 12) and pp. 29–30 (subclause 8.8.2). https://60601-1.com/wp-content/uploads/2019/04/meca-60601-1-ed3.1-evaluation-package-beta-2018-11-24.pdf, accessed 2026-12-03.
30. Marwat, S., *Distance Through Insulation: How Digital Isolators Meet Certification Requirements*, Texas Instruments, SLLA563, June 2021, Tables 5-2 and 5-3. https://www.ti.com/lit/pdf/slla563, accessed 2026-12-03.
31. Waveshare, *1.28inch LCD Module*, wiki page (display Φ32.4, module 40.4 × 37.5, GC9A01, 8-pin interface; FAQ: standoff thread M2) and its 3D drawing 0508.stp of 2021-05-08 (board Ø37.5 × 1.6 with a tab to 21.7, glass Ø35.5 × 2.0, four standoffs 3.5 × 2.5 with Ø1.7 bores at ±9.3, ±13.35, overall stacking height 9.2). https://www.waveshare.com/wiki/1.28inch_LCD_Module and https://files.waveshare.com/upload/4/49/1.28inch_LCD_Module_3D_Drawing.zip, accessed 2026-12-03; product page with the dimensioned back view of the module (board 37.50 wide, standoffs 3.50; the connector pads lie between the two standoff rows, nearer the row away from the tab), https://www.waveshare.com/1.28inch-lcd-module.htm, accessed 2026-12-12.
32. TDK Electronics, *NTC thermistors for temperature measurement, Miniature sensors with bendable wires, Series B57861S*, data sheet (B57861S0103+040: 10 kΩ, B25/100 3988 K ±1 %). https://product.tdk.com/system/files/dam/doc/product/sensor/ntc/ntc_element/data_sheet/50/db/ntc/ntc_mini_sensors_s861.pdf; head Ø2.41 × 6.5 and leads 0.25 as listed by Mouser for B57861S0103F040, https://www.mouser.com/ProductDetail/EPCOS-TDK/B57861S0103F040, both accessed 2026-12-12.
33. 3M, *467MP Adhesive Transfer Tape*, technical data sheet, June 2024 (thickness 0.06, service temperature −40 to 149 °C for days or weeks). https://www.customfabricate.com/media/asset/s/p/spec_sheet_-_3m467mp_adhesive_transfer_tape.pdf, accessed 2026-12-03.
34. Cooner Wire, *Silicone Wire – AS155*, product data (AS155-30: 30 AWG, 41 strands 46 AWG silver-plated copper, silicone wall 0.010 in, outer diameter 0.032 in = 0.81 mm, 600 V, −75 to +200 °C; no bend radius published). https://www.coonerwire.com/silicone-wire-as/, accessed 2026-12-03. LightingWill, *30 AWG silicone wire, 0.05 mm², 8 colours × 10 m*, product data (11 × 0.08 mm tinned copper, outer diameter 0.8 mm, silicone, 600 V, −40 to 200 °C), https://www.amazon.de/dp/B0DMSP9RR1, accessed 2026-12-12.
35. IPC, *IPC-A-610E, Acceptability of Electronic Assemblies*, 2010, section 7.3.3, Table 7-3 (protrusion in supported holes: lead end discernible in the solder; at most 2.5 for class 2) and its Note 2 (connector leads exempt from the maximum). Redline copy: https://datasheet.datasheetarchive.com/originals/crawler/acdi.com/4fa15157e5b81fef1873e725a900d3e8.pdf, accessed 2026-12-03.
36. JLCPCB, *PCB capabilities* (non-plated holes, hole tolerance +0.13/−0.08). https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-12.
37. NBK, *SETS-M2* product data (M2, head Ø4 −0.4/0, head height 0.5 ± 0.1, lengths 4 to 12). https://www.nbk1560.com/en-US/products/specialscrew/nedzicom/ornament/SETS/SETS-M2/; MISUMI, *CBSTSE2-6* product data (head Ø4.0 × 0.5, Torx No. 4, length +0/−0.4, EN 1.4301), catalogue p. 2-196. https://de.misumi-ec.com/vona2/detail/110300244240/?HissuCode=CBSTSE2-6; both accessed 2026-12-12. ISO 4759-1:2000, *Tolerances for fasteners — Part 1: Bolts, screws, studs and nuts — Product grades A, B and C*, length tolerance js15 for grade A.
38. Parker Chomerics, *THERM-A-GAP GEL 35VT*, data sheet CHODS1061, November 2026 ("fully cured", "no secondary curing required", one component; 3.5 W/(m·K); dielectric strength 8 kV/mm; volume resistivity 10¹³ Ω·cm; −55 to 200 °C; TML 0.09 %, CVCM 0.01 % to ASTM E595; resistant to slump in vertical application; reworkable; very low compression forces; bond lines typically up to 4 mm). https://www.parker.com/content/dam/Parker-com/Literature/Chomerics/datasheets/Parker-Chomerics-THERM-A-GAP-GEL-35VT-Datasheet-CHODS1061.pdf, accessed 2026-12-12.
39. Master Watch Parts, *Uhrenglas Mineralglas flach 1 mm, Ø31–50 mm*, product data (variant Ø36.00, tolerance ± 0.1 mm, thickness 1 mm). https://master-watch-parts.com/produkt/mineralglas-fuer-armbanduhren-1mm/, accessed 2026-12-12.
40. Sensata, *Airpax 6700 Series, TO-220 Subminiature Bimetal Disc Thermostat*, data sheet, Rev. 05/14/2025 (67L040: normally closed, opens on rise at 40 ± 5 °C, resets at least 4 °C lower and not below 20 °C; body 10.16 ± 0.13 × 4.70 ± 0.25, 29.59 ± 0.74 long with 14.35 leads; terminals 260 °C for 10 s; dielectric strength terminals to bracket 1480 V AC, 1 s). https://www.sensata.com/sites/default/files/a/sensata-6700-series-subminiature-bimetal-disc-thermostats-datasheet.pdf, accessed 2026-12-12.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
