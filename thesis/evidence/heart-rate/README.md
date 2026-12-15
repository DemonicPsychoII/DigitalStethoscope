# Heart-rate filter comparison

The software study of 23 November 2026 compares acoustic heart-rate estimates with simultaneous ECG references. The tables contain derived values from two public datasets. The study uses simulated input levels. It does not establish accuracy on the physical prototype.

## Check the session results

Run `python thesis/evidence/heart-rate/verify.py` from the repository root with Python 3. The check uses only the standard library. It recalculates the total, missing and within-tolerance counts from the exported session medians. Rebuilding estimates from waveforms or checking every window requires the original simulation archive.

For example, filter [EPHNOGRAM sessions](ephnogram_req06_session_detail.csv) to `test half, rest level` and compare `repaired:median` with `reference_bpm`. The [summary](ephnogram_req06_sessions.csv) gives 476 of 512 sessions within tolerance. The signal level and the recording activity are separate variables.

## Reading the exports

- `*_filters.csv` compares filters by population and activity. `*_filters_paired.csv` reports paired differences relative to the 40–150 Hz filter. These are window-level analyses.
- `*_req06_session_detail.csv` groups resting observations by recording into successive 15-second intervals starting at second 10. Inclusion requires at least eight reliable reference windows. The reference is their mean ECG rate. Each algorithm contributes the median of its accepted estimates.
- `*_req06_sessions.csv` counts a session as within tolerance when the absolute error is at most the greater of 5 BPM and 10% of the reference. Missing estimates count as failures. The separate strict count requires all accepted estimates to meet the tolerance. Population summaries overlap and must not be added together.
- [Settings](settings.json) records the selected configuration and development split from the fourth simulation run. The CSVs preserve the original exports from that run (`results-repair`). Session rules come from `src/repair_evaluate.py` in the study archive.

## Public data and attribution

The analysis derives heart-rate estimates and summary statistics from these recordings, accessed 23 November 2026.

- A. Kazemnejad, P. Gordany and R. Sameni. [EPHNOGRAM: A Simultaneous Electrocardiogram and Phonocardiogram Database](https://doi.org/10.13026/tjtq-5911), version 1.0.0. PhysioNet, 2021. [Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/).
- A. Lazović, P. Tadić, N. Đorđević, V. Atanasoski, M. Tiosavljevic, M. Ivanovic, L. Hadzievski, A. Ristic, V. Vukcevic and J. Petrovic. [SensSmartTech database of cardiovascular signals synchronously recorded by an electrocardiograph, phonocardiograph, photoplethysmograph and accelerometer](https://doi.org/10.13026/fy9p-n277), version 1.0.0. PhysioNet, 2024. [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).
