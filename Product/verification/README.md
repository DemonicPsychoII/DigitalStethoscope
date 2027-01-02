# Product verification

| Folder | Content |
|---|---|
| `bring-up/` | First power-on and peripheral checks for each PCB revision |
| `acoustics/` | Frequency response and noise of chestpiece, adapter and microphone, compared with the MVP acoustic chain |
| `heart-rate/` | Heart-rate accuracy against an ECG reference, the basis of the clinical evaluation |
| `power/` | Current draw, battery runtime, charging, cell replacement |
| `mechanics/` | Fit, drop, ingress and cleaning tests of housing and adapter |
| `electrical-safety/` | IEC 60601-1 pre-checks: leakage, temperatures, markings, battery faults |
| `emc-and-radio/` | Pre-compliance scans for IEC 60601-1-2 and the radio standards (EN 300 328, EN 301 489-1/-17) |
| `usability/` | Formative and summative evaluations to IEC 62366-1 |
| [software](software/README.md) | Independent offline B117P3-T host suite, image checks and 48 per-unit inspection and fixture rows |

Each record names the hardware revision, the firmware commit and the test equipment. The
MVP's [hardware tests](../../Development/system/testing/hardware/README.md) and
[device regression](../../Development/system/testing/hardware/device_regression.py) cover the MVP. The B117P3-T procedure uses its own pin map, power sequence and fixture record.

Formal tests run at an accredited test house; the records here are the pre-compliance evidence
that the design is ready for them. Biocompatibility rests on ISO 10993 data of the
patient-contact materials or a laboratory test. Battery safety rests on the cell supplier's
IEC 62133-2 and UN 38.3 reports.
