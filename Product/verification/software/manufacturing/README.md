# B117P3-T manufacturing file check

Run this check on the three original files for the six-layer board with the
crosswise slider. Organic B with the removable sleeve uses the same board.
Use Python 3.10 or later from this directory. The program reads local files
without contacting a supplier.

```powershell
python -B check_order.py <path-to-JLCPCB-folder>
python -B check_order.py <path-to-JLCPCB-folder> --review <path-to-review.csv>
python -B test_check_order.py -v
```

Replace the angle-bracket arguments with paths. The folder contains
`B117P3-T-Gerber.zip`, `BOM.csv` and `CPL.csv`. The [checker](check_order.py)
pins their SHA-256 digests to the quoted B117P3-T set. Repacking the archive,
changing line endings or substituting a file from another board changes its
identity. A mismatch stops the comparison.

The optional review uses one row per reference in the original top-view
coordinate frame. The first three fields identify the part in the supplier
preview. The remaining fields record the coordinates and angle in the
submitted placement file. This row illustrates the exact column order.

```csv
JLCPCB designator,JLCPCB side,JLCPCB code,CPL X,CPL Y,CPL degrees
SW2,Top,C2799350,68.9000mm,24.0000mm,90
```

The bill of materials groups 157 references under 63 component codes.
The placement file assigns 139 to the top and 18 to the bottom. Each
reference must appear once in the review. The checker accepts row reordering
and equivalent decimal millimetres. It rejects missing, additional or
duplicate references and differences in part code, side, position or angle.
Exit code 0 means the supplied files match. Missing review data is reported
as `NOT_PROVIDED`. A mismatch returns 1. The JSON always keeps physical
checks separate. A coordinate copied from the placement file cannot verify
where a machine actually places the part.

## What remains on the fixture record

Keep the JSON with [checks A01–A05](../Bench-checks.csv) for each board.
The following checks need factory data or physical evidence.

| Check | Evidence |
|---|---|
| A01 | Compare both supplier previews with the manufacturing data. Confirm U1 on the bottom and SW2 on top. |
| A02 | Check the actual feeder lots, including the 200 kΩ charge inhibit at R3, the Q7 gain range and the full U1 and U10 suffixes. |
| A03 | Check the finished 130.5 × 48 mm outline after rail removal. Measure each encoder opening in both axes, including the 3.00–3.10 mm sides, corner radii up to 0.30 mm, reliefs and locator holes. Verify both encoder seats. |
| A04 | Check the side sequence, component temperature profiles, module moisture handling and orientation. U1 requires one reflow. Confirm U10 port protection, encoder joint wetting, case temperature and D9 polarity. |
| A05 | Inspect all four J2 shell joints per connector and the hidden joints. Record which parts received X-ray inspection. |

## Process references

- JLCPCB, [PCB Assembly Technical Capabilities](https://jlcpcb.com/capabilities/pcb-assembly-capabilities), Standard PCBA column and assembly FAQs, undated, accessed 21 December 2026. Standard assembly supports two sides, requires rails and fiducials, and lists a 70 × 70 mm minimum panel and 240 ± 5 °C reflow.
- JLCPCB, [Manufacturing Insights: Reflow Soldering Principles and Precautions](https://jlcpcb.com/help/article/reflow-soldering-principles-and-precautions), 9 September 2026, “Double-Sided Soldering”, accessed 21 December 2026. The general sequence starts with fewer or smaller parts. Confirm the job-specific sequence with the assembler.
- JLCPCB, [Rigid PCB Capabilities](https://jlcpcb.com/capabilities/pcb-capabilities), “Slot Hole size Tolerance” and “Outline”, undated, accessed 21 December 2026. The published ±0.20 mm non-plated slot tolerance exceeds the ±0.05 mm band about the 3.05 mm encoder opening.
- Alps Alpine, [EC05E1220401 mounting dimensions](https://tech.alpsalpine.com/cms.media/product_detail_fig_ec05e_d_33_en_6ea6177ee9.gif) and [soldering conditions](https://tech.alpsalpine.com/e/products/detail/EC05E1220401/), undated, accessed 19 December 2026. The example uses a terminal peak of at least 250 °C and a case below 250 °C. The oven setting alone cannot establish either temperature.
- Espressif Systems, [ESP32-S3-WROOM-1 and ESP32-S3-WROOM-1U Datasheet](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf), version 1.8, 2 March 2026, §12.3, p. 47. A single reflow at a peak of 235–250 °C applies to the module.
