# Product requirements

Requirements that the product adds to the MVP requirements in
[system-requirements.md](../../Development/system/requirements/system-requirements.md), or that
replace them. Each requirement names the MVP requirement it changes, if any, and traces to a
design element in `hardware/`, `mechanical/` or `firmware/` and to a test in `verification/`.

## Product needs

| Topic | Need |
|---|---|
| Power | Rechargeable single Li-ion cell, charged over USB-C; the device runs while it charges. Use on a patient while USB-C is connected is released only after the assembled device passes the dielectric-strength and patient-leakage tests of IEC 60601-1. The end user can replace the cell, as the EU Battery Regulation requires ([regulatory map](../regulatory/regulatory-map.md), section 3). |
| Audio output | 3.5 mm jack that drives headphones directly; the external headphone amplifier of the MVP is no longer needed. |
| Firmware update | USB-C cable and the ESP32-S3's built-in USB, as on the MVP. No update over the air. |
| Volume | Two endless wheels, one on each side of the housing, so that a left-handed and a right-handed operator both reach one with the thumb. Either wheel changes the same volume. They replace the MVP potentiometer of REQ-04. |
| Indication | Power and charge state, the RGB operating status and the red error code of the MVP. |
| Cleaning | Patient-contact parts and the housing withstand wiping with the disinfectants named in the instructions for use. |
| Usability | Operation with one hand while the chestpiece is on the patient, developed to IEC 62366-1. |
| Language | Labels and instructions for use in German for the German market (MPDG § 8). |

## Component choice

[component-assessment.md](component-assessment.md) compares the candidate parts for the custom
PCB: module, USB, charger, fuel gauge, power rail, headphone output, indicators and protection.

Its recommendations:

| Function | Recommended part |
|---|---|
| MCU module | ESP32-S3-WROOM-1-N16R8; no external flash or RAM |
| USB | Native USB-Serial-JTAG on USB-C, USBLC6-2SC6 ESD protection, BOOT and RESET buttons |
| Charger | BQ25185 with power path |
| Fuel gauge | MAX17048 |
| 3.3 V rail | TPS63802 buck-boost, enabled by a button latch for on and off |
| Headphone output | TLV320DAC3100, which replaces the PCM5102A; volume through its digital volume control |
| Volume wheels | 2 × Alps Alpine EC05E1220401 vertical encoder under a wheel parallel to the PCB ([electromechanical interface](../mechanical/electromechanical-interface.md)), decoded by the ESP32-S3 pulse counter |
| Status light | Discrete RGB LED on PWM; the WS2812 needs a higher supply than 3.3 V |

## Chestpiece and mechanical parts

Every part of the product is a new part that can be bought.
[chestpiece-and-mechanical-parts.md](chestpiece-and-mechanical-parts.md) gives the candidates
for the chestpiece, the cell, the connectors, switches, light pipes and housing hardware, and one
table of all housing-relevant dimensions for the Fusion design.

| Function | Recommended part |
|---|---|
| Chestpiece, prototypes | Riester 13231 (44 mm diaphragm, stainless steel, latex-free), with an ADC 603-01 for comparison |
| Chestpiece, series | OEM chestpiece from ADC (ISO 13485:2016 under MDSAP); Spirit Medical as second source |
| Cell | Jauch LP103450JH+PCM, protected, 52 × 34.5 × 10.0 mm (11.0 mm after cycling), IEC 62133-2 and UN 38.3 from the maker |
| Headphone jack | SJ-3524-SMT-TR with detect switch |
| USB-C receptacle | USB4105-GF-A |
| Filter switch | C&K JS203011SCQN, top-actuated SMT slide switch ([electromechanical interface](../mechanical/electromechanical-interface.md)) |

No source publishes the stem dimensions or a drawing of a chestpiece, so the adapter is designed
from measurements of the bought samples. ISO 10993 evidence for the chestpiece is a contractual
requirement on the series supplier.

## Open decision

The INMP441 is obsolete and its successor ICS-43434 is end of life. A small build
can use a last-time buy of the ICS-43434; a lasting design moves to the TDK T5848 with a 1.8 V
rail, a level translator and changed I2S clocking.
