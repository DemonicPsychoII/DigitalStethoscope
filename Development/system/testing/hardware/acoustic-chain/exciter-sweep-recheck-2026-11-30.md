# Exciter frequency response: sweep method re-check

Re-analysis on 30 November 2026 of the exciter session of 24 November 2026: the TH Augsburg
stimulator V1.1 drives the exciter, and a Littmann Classic chest piece rests on the exciter plate.
The capture is the raw INMP441 left slot at 16 kHz and 24 bit, through the v14 microphone adapter
(0.8 mm vent or closed). Levels are relative to the digital stimulus amplitude (file level times
the stimulator volume), with the stimulus low boost removed. They include the exciter, so they
are not a device response on their own.

[sweep_recheck.py](sweep_recheck.py) computes every value in this record from the raw captures
(see [Raw data and reproduction](#raw-data-and-reproduction)). It repeats the sweep method of the
original analysis and reproduces its published values to 0.01 dB.

## Method of the session

| Stimulus | Frequencies | Timing | Level |
| --- | --- | --- | --- |
| Stepped tones | 24 tones: 10, 20, 30, 40, 50, 63, 80, 100, 125, 150, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000 Hz | 1.5 s per tone with 20 ms raised-cosine edges, 0.3 s silence between tones | −46 dBFS, +24 dB below 110 Hz |
| Sweep train A | Exponential sweep, 10 Hz to 8 kHz | 4 sweeps of 5 s, 2 s apart; 1.93 octaves/s, 0.173 s per third octave | −46 dBFS, +24 dB below 110 Hz |
| Sweep train B | Exponential sweep, 10 Hz to 3 kHz | 3 sweeps of 15 s, 2 s apart; 0.55 octaves/s, 0.608 s per third octave | −46 dBFS, +30 dB below 110 Hz |

The sweep is continuous; it has no steps and no dwell per frequency. Each sweep has a 50 ms fade-in,
and the sweep reaches 10.7 Hz (train A) or 10.2 Hz (train B) by the end of that fade-in.

- **Tone estimate:** a least-squares fit of sine, cosine and constant at the tone frequency, from
  0.3 s after the tone starts to 0.1 s before it ends (1.1 s).
- **Sweep estimate:** deconvolution with the inverse sweep (Farina [1]), capture clock correction
  from the spacing of the sweep peaks, an impulse-response window from 50 ms before to 500 ms after
  the peak, a 16384-point FFT (0.98 Hz bins), and division by the clean sweep processed the same
  way. The published curve takes the single FFT bin closest to each tone frequency.

## Periods per estimate

| Third-octave band | Tone: periods in the fit | Sweep A: periods in the band | Sweep B: periods in the band | Impulse window before the peak, periods (0.05 s · f) |
| --- | --- | --- | --- | --- |
| 10 Hz | 11 | 0.9 (half the band swept) | 3.2 (half the band swept) | 0.5 |
| 12.5 Hz | 14 | 2.2 | 7.6 | 0.6 |
| 16 Hz | 18 | 2.7 | 9.6 | 0.8 |
| 20 Hz | 22 | 3.4 | 12 | 1.0 |
| 31.5 Hz | 35 | 5.5 | 19 | 1.6 |
| 100 Hz | 110 | 17 | 61 | 5 |

A band from f₁ to f₂ of an exponential sweep from f_a to f_b of duration T holds
(f₂ − f₁) · T / ln(f_b / f_a) periods. Band edges follow IEC 61260-1 base ten [2]. The 10 Hz band
runs from 8.9 to 11.2 Hz, but the sweep starts at 10 Hz and fades in until 10.7 Hz.

The tone fit spans at least 11 whole periods at every frequency. The least-squares fit does not
need an integer number of periods. The two halves of each fit agree within 0.5 dB at 10 Hz and
within 0.2 dB from 20 Hz upwards (membrane takes).

Below 20 Hz, sweep A spends less than three periods per third-octave band. The impulse window
also holds less than one period before the peak, so the sweep estimate there depends on the band
edge and the window, not on the dwell.

## Single tones against the sweep (membrane, 0.8 mm vent, same seat)

| Frequency | Tone (dB) | Sweep (dB) | Tone − sweep (dB) | Tone − sweep, clock-corrected tone (dB) |
| --- | --- | --- | --- | --- |
| 10 Hz | −21.12 | −19.63 | **−1.49** | −1.49 |
| 20 Hz | −11.90 | −12.33 | +0.43 | +0.43 |
| 30 Hz | −10.43 | −11.00 | +0.56 | +0.56 |
| 40–1600 Hz | | | −0.28 to +0.10 | −0.28 to +0.10 |
| 2500 Hz | 35.80 | 35.93 | −0.13 | −0.01 |
| 3150 Hz | 34.93 | 35.12 | −0.19 | −0.01 |
| 4000 Hz | 31.29 | 31.57 | −0.28 | +0.02 |

The capture clock runs 1.0000326 times the stimulator clock (from the sweep peaks; 1.0000325 to
1.0000351 across the seats). The sweep analysis corrects this; the tone fit of the original analysis
does not. A 33 ppm frequency offset over the 1.1 s fit costs 0.29 dB at 4 kHz (sinc of the phase
slip of 0.14 periods). Fitting at f / 1.0000326 removes the trend above 2 kHz.

At 30 Hz, the tone still rings 20 ms after it ends: the fit at 30 Hz gives −48 dBFS in the gap
after the 30 Hz tone, against −62 to −122 dBFS after the other tones. The sweep shows a narrow
notch near 28 Hz there.

## The 10 Hz deviation

The deviation is an artefact of the sweep method at the sweep's start frequency. It is neither
microphone overload nor the vent.

- **Method, synthetic test.** The sweep method was applied to known high-pass systems, without
  noise, and compared with their exact response. A second-order high-pass at 20 Hz has the slope
  the tones show between 10 and 20 Hz, about 9 dB per octave. On it the method reads +0.90 dB at
  10 Hz and −0.32 dB at 20 Hz. The measurement shows the same signs: tone − sweep is −1.49 dB at
  10 Hz and +0.43 dB at 20 Hz. The tone fit on the same systems is exact (< 10⁻¹⁰ dB).
- **Not overload.** The 10 Hz tone peaks at −35.7 dBFS. Its two halves agree within 0.16 dB, and
  its second and third harmonics are 23 and 35 dB below the fundamental. The tone fit ignores
  harmonics, and the sweep method separates them in time.
- **Not the vent.** Tone and sweep have the same amplitude at 10 Hz (−22 dBFS in the file) and pass
  through the same vent and microphone. A real low-frequency effect changes both estimates alike and
  cannot open a gap between them.

Sweep method error against the exact response (dB), from the synthetic test:

| System | Sweep and window | 10 Hz | 12.5 Hz | 16 Hz | 20 Hz | 25 Hz | 31.5 Hz | 40 Hz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2nd-order high-pass 20 Hz | A (10 Hz start), −0.05/+0.5 s (analysed) | +0.90 | +0.58 | −0.15 | −0.32 | −0.01 | +0.02 | +0.01 |
| 2nd-order high-pass 20 Hz | B (10 Hz start), −0.05/+0.5 s (analysed) | +0.69 | +0.61 | −0.24 | −0.34 | +0.03 | +0.05 | −0.03 |
| 2nd-order high-pass 20 Hz | A (10 Hz start), −0.25/+0.5 s | −1.74 | +0.36 | −0.34 | −0.31 | +0.12 | −0.02 | 0.00 |
| 2nd-order high-pass 20 Hz | 5 s, 5 Hz start, −0.05/+0.5 s | +0.39 | +0.01 | −0.85 | −0.63 | +0.34 | +0.18 | −0.21 |
| 2nd-order high-pass 20 Hz | 5 s, 5 Hz start, −0.25/+0.5 s | −0.29 | +0.05 | −0.22 | −0.16 | +0.07 | −0.03 | 0.00 |
| 1st-order high-pass 30 Hz | A (10 Hz start), −0.05/+0.5 s (analysed) | −0.39 | +0.15 | −0.05 | −0.12 | +0.03 | −0.05 | +0.03 |
| either | single tone, 1.5 s | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

The sweep's spectrum ends at its start frequency. The window cuts the slowly decaying
low-frequency part of the deconvolved pulse, which the division by the clean sweep cancels only
where the response is flat. The error near the start frequency therefore depends on the slope and
the window, and reaches ±1.7 dB. A slower sweep does not remove it (train B). Starting one octave
lower and widening the window to 0.25 s before the peak keeps the error within 0.3 dB from
10 Hz. The 0.25 s limit is half the 0.52 s by which the second-harmonic response of a 5 s sweep
from 5 Hz to 8 kHz precedes the linear peak.

## Level at low frequencies relative to 2.5 kHz

From the single tones; the boost is removed and the clock is corrected. Values in dB relative to
the 2.5 kHz tone of the same take.

| Take | 10 Hz | 20 Hz | 30 Hz | 40 Hz | 50 Hz | 63 Hz | 80 Hz | 100 Hz | 125 Hz | 150 Hz | 200 Hz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Membrane, 0.8 mm vent, test seat | −57.0 | −47.8 | −46.3 | −41.5 | −40.6 | −40.7 | −41.3 | −44.3 | −42.9 | −27.0 | −5.8 |
| Membrane, 0.8 mm vent, round 2 seat 1 | −49.0 | −42.2 | −40.8 | −39.7 | −40.0 | −40.6 | −40.8 | −40.1 | −37.0 | −29.4 | −13.9 |
| Membrane, closed, seat 1 | −53.3 | −49.2 | −49.0 | −43.0 | −41.3 | −40.0 | −39.0 | −41.2 | −33.5 | −16.6 | −0.2 |
| Bell, 0.8 mm vent, seat 1 | −61.7 | −55.5 | −42.6 | −49.2 | −43.2 | −31.8 | −18.9 | −22.6 | −23.5 | −20.7 | −14.7 |

With the membrane, the chain delivers 37 to 57 dB less from 10 to 125 Hz than at 2.5 kHz. Most of
this is the exciter, whose output rises steeply between 125 and 200 Hz. In the test take the
10 Hz tone reaches −43.1 dBFS with the 24 dB boost. The fit gives about −70 dBFS at 10 Hz in the
gaps between tones, so without the boost 10 Hz would lie at the noise.

## Spread between repeated measurements

Per third-octave band, the table compares the spread between the sweeps of one seat (noise and
drift; root mean square of the per-seat standard deviations) with the spread between re-seats
(standard deviation of the seat means). The signal-to-noise ratio compares the windowed response
with the same estimator applied 1 s later, where only noise remains.

| Band | Membrane, vent, train A, 3 seats: SNR / within / between (dB) | Membrane, closed, train A, 3 seats | Bell, vent, train A, 3 seats | Membrane, vent, train B, mount 2, 3 seats |
| --- | --- | --- | --- | --- |
| 10 Hz | 25 / 0.5 / 3.8 | 20 / 0.6 / 3.7 | 4 / 4.3 / 6.0 | 28 / 0.2 / 7.4 |
| 16 Hz | 29 / 0.3 / 3.8 | 23 / 0.3 / 2.9 | 11 / 1.2 / 4.8 | 30 / 0.3 / 6.9 |
| 20 Hz | 38 / 0.1 / 3.3 | 29 / 0.2 / 2.2 | 15 / 0.4 / 7.2 | 42 / 0.2 / 6.6 |
| 31.5 Hz | 41 / 0.1 / 1.8 | 25 / 0.2 / 0.2 | 26 / 0.2 / 5.2 | 45 / 0.3 / 6.0 |
| 50 Hz | 49 / 0.0 / 0.3 | 40 / 0.1 / 1.0 | 40 / 0.2 / 4.7 | 56 / 0.2 / 5.4 |
| 100 Hz | 41 / 0.0 / 3.2 | 43 / 0.1 / 3.2 | 58 / 0.2 / 4.8 | 55 / 0.2 / 8.1 |
| 160 Hz | 46 / 0.1 / 4.2 | 44 / 0.0 / 2.0 | 43 / 0.2 / 6.6 | 51 / 0.1 / 6.8 |
| 315 Hz | 52 / 0.0 / 3.9 | 48 / 0.0 / 2.1 | 51 / 0.1 / 4.8 | 58 / 0.0 / 2.8 |
| 1 kHz | 54 / 0.0 / 1.5 | 51 / 0.1 / 2.0 | 43 / 0.0 / 2.4 | 60 / 0.0 / 3.2 |
| 2.5 kHz | 52 / 0.0 / 0.2 | 62 / 0.0 / 0.1 | 43 / 0.0 / 0.5 | 53 / 0.0 / 0.9 |

With the 24 or 30 dB boost, every membrane band has an SNR of at least 20 dB. There, sweeps on one
seat repeat within 0.6 dB, while the seat-to-seat standard deviation reaches 2 to 8 dB in many bands,
at 100–315 Hz as much as at 10–20 Hz (0.1 to 1 dB in some bands, for example 50 Hz and 2.5 kHz). The large spread therefore comes from the seat of the chest piece on the exciter, not
from the low level. Only the bell at 10–16 Hz is noise-limited (SNR 4–11 dB, sweep-to-sweep
1.2–4.3 dB). The tones at 2 % volume without boost were noise-limited from 20 to 125 Hz: their peaks of −40.6 to
−43.8 dBFS in `test/analysis/steps-vs-sweep.csv` of the original analysis lie near the noise.

## Vent loss per third-octave band (equalizer input)

Closed minus open adapter, membrane, seats averaged per mount, in dB. The exciter's own response
cancels in the difference. The range spans every pairing of a closed and an open mount. Train A
compares three mounts each (open at 100 % and 40 % volume; the stimulator volume is linear).
Train B compares one closed and two open mounts with three seats each.

| Band | Train A | Range | Train B | Range |
| --- | --- | --- | --- | --- |
| 10 Hz¹ | +9.5 | +4.6 to +15.9 | +13.0 | +10.7 to +15.2 |
| 12.5 Hz¹ | +8.4 | +3.5 to +14.8 | +11.9 | +9.7 to +14.0 |
| 16 Hz¹ | +7.1 | +2.3 to +13.0 | +9.9 | +7.9 to +12.0 |
| 20 Hz | +5.7 | +1.1 to +11.5 | +8.0 | +6.2 to +9.9 |
| 25 Hz | +4.5 | −0.4 to +10.4 | +6.6 | +4.9 to +8.4 |
| 31.5 Hz | +3.8 | −1.9 to +11.2 | +4.7 | +3.5 to +5.8 |
| 40 Hz | +4.2 | −0.5 to +9.3 | +4.7 | +3.6 to +5.7 |
| 50 Hz | +5.6 | +1.3 to +10.3 | +5.7 | +5.1 to +6.4 |
| 63 Hz | +7.3 | +3.1 to +11.9 | +7.3 | +6.9 to +7.8 |
| 80 Hz | +9.3 | +5.5 to +13.7 | +9.4 | +9.3 to +9.6 |
| 100 Hz | +11.4 | +7.5 to +16.1 | +13.2 | +13.1 to +13.2 |
| 125 Hz | +14.8 | +12.9 to +16.5 | +17.9 | +16.8 to +18.9 |
| 160 Hz | +16.7 | +13.3 to +20.6 | +22.4 | +18.2 to +26.7 |
| 200 Hz | +13.9 | +10.3 to +17.7 | +15.3 | +13.7 to +17.0 |
| 250 Hz | +5.9 | +2.9 to +9.4 | +5.2 | +4.7 to +5.7 |
| 315 Hz | +5.4 | +2.4 to +8.3 | +4.7 | +4.6 to +4.7 |
| 400 Hz | +8.5 | +4.9 to +11.6 | +8.4 | +8.2 to +8.6 |
| 500 Hz | +9.1 | +6.0 to +12.1 | +9.6 | +9.4 to +9.8 |
| 630 Hz | +4.5 | +1.4 to +7.3 | +5.1 | +5.1 to +5.1 |
| 800 Hz | +10.3 | +8.4 to +12.8 | +9.6 | +9.1 to +10.0 |
| 1 kHz | +6.5 | +5.3 to +7.2 | +7.0 | +6.3 to +7.6 |
| 1.25 kHz | +7.9 | +6.4 to +10.2 | +9.6 | +9.1 to +10.1 |
| 1.6 kHz | +7.8 | +6.5 to +9.8 | +10.2 | +8.5 to +11.9 |
| 2 kHz | +8.1 | +6.4 to +10.2 | +10.5 | +8.7 to +12.2 |
| 2.5 kHz | +7.1 | +6.0 to +8.4 | +9.8 | +8.1 to +11.5 |
| 3.15 kHz | +2.8 | +2.4 to +3.3 | — | past the sweep end |
| 4 kHz | −0.1 | −1.0 to +0.9 | — | past the sweep end |

¹ Within one third octave of the sweep start; method error up to ±1.7 dB (see the synthetic test).

The vent costs a broadband 4 to 10 dB and 11 to 22 dB at 100 to 200 Hz. Part of the 125–200 Hz
difference is the closed adapter's resonance near 160–180 Hz, which the vent damps.

## Spacing and method for repeated runs

- **Frequencies:** the third-octave series with the ISO 266 nominal frequencies [3]: 10, 12.5, 16,
  20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250,
  1600, 2000, 2500, 3150 and 4000 Hz (27 tones). Sweeps are reported as power averages over the
  IEC 61260-1 base-ten bands [2] (midband 1000 Hz · 10^(x/10), edges at 10^(±1/20) of the midband),
  not as single FFT bins.
- **Tones** carry the bands within one octave of the sweep start (10, 12.5 and 16 Hz). Each tone
  lasts 1.5 s, so the fit spans 1.1 s and at least 11 periods, with 0.3 s gaps. The fit uses the
  tone frequency divided by the capture clock ratio from the sweep of the same seat. The 27 tones
  with lead silence take 50 s and fit the 60 s capture memory.
- **Sweeps** are reported from 20 Hz upwards while they start at 10 Hz. A sweep that also covers
  10–16 Hz starts at 5 Hz, is analysed with a window from 0.25 s before the peak, and needs the
  low boost and the microphone headroom checked at 5 Hz.
- **Repeats** re-seat the chest piece, at least three seats per mount, because the seat dominates
  the spread; repeated sweeps on one seat only average noise.

## Raw data and reproduction

Raw data: `<measurement folder>/2026-11-24-exciter/` on the measurement computer, with
`stimuli/manifest.json` and one `run.json` per take (94 MB, kept outside the repository). The `test/` and round 2 takes up to the 15 s series used
a raw capture firmware kept outside the repository. The membrane 15 s
open mount 2 used the measurement-kit firmware flashed on 24 November 2026. Neither firmware is
version-controlled, so no revision exists for it.

```bash
python -I Development/system/testing/hardware/acoustic-chain/sweep_recheck.py \
  <measurement folder>/2026-11-24-exciter <output.json>
```

The script needs NumPy, SciPy and soundfile, and runs in under a minute. Its output lists the
SHA-256 of every capture it reads; the first 16 hex digits:

| Capture | SHA-256 (prefix) |
| --- | --- |
| `test/steps-24-10Hz-4kHz-boost24-volume100/capture.wav` | `bcb2921d33f7b645` |
| `test/sweeps-4x-10Hz-8kHz-boost24-volume100/capture.wav` | `5926ef55937d2d75` |
| `round2/membrane/seat-1/steps-24-10Hz-4kHz/capture.wav` | `0d681f833bae8ae5` |
| `round2/membrane/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `06e90b363dcd4ad1` |
| `round2/membrane/seat-2/sweeps-4x-10Hz-8kHz/capture.wav` | `c616f26be5f0f438` |
| `round2/membrane/seat-3/sweeps-4x-10Hz-8kHz/capture.wav` | `dd8ffda8753fe230` |
| `round2/membrane-open-mount-2/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `4aa29ea14112ae6e` |
| `round2/membrane-open-mount-3/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `2d3e13b062af4bb7` |
| `round2/membrane-closed/seat-1/steps-24-10Hz-4kHz/capture.wav` | `f4efb876caec50dd` |
| `round2/membrane-closed/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `d147fc26ac341968` |
| `round2/membrane-closed/seat-2/sweeps-4x-10Hz-8kHz/capture.wav` | `7e3f367907cc63ec` |
| `round2/membrane-closed/seat-3/sweeps-4x-10Hz-8kHz/capture.wav` | `d178b9b8a726e715` |
| `round2/membrane-closed-mount-2/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `1e59d0b1b85f7fc9` |
| `round2/membrane-closed-mount-3/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `bebbab49d72ea7dc` |
| `round2/membrane-closed-sweep15-mount-1/seat-1/sweeps-3x15s-10Hz-3kHz/capture.wav` | `b084769dfdb62d29` |
| `round2/membrane-closed-sweep15-mount-1/seat-2/sweeps-3x15s-10Hz-3kHz/capture.wav` | `862a7247d34c8f66` |
| `round2/membrane-closed-sweep15-mount-1/seat-3/sweeps-3x15s-10Hz-3kHz/capture.wav` | `40864931dafdbd92` |
| `round2/membrane-open-sweep15-mount-1/seat-1/sweeps-3x15s-10Hz-3kHz/capture.wav` | `6bcee76dd99c33fb` |
| `round2/membrane-open-sweep15-mount-1/seat-2/sweeps-3x15s-10Hz-3kHz/capture.wav` | `fb390cd1dcdece49` |
| `round2/membrane-open-sweep15-mount-1/seat-3/sweeps-3x15s-10Hz-3kHz/capture.wav` | `6bbeb451e7bf817c` |
| `round2/membrane-open-sweep15-mount-2/seat-1/sweeps-3x15s-10Hz-3kHz/capture.wav` | `04790fea24432caf` |
| `round2/membrane-open-sweep15-mount-2/seat-2/sweeps-3x15s-10Hz-3kHz/capture.wav` | `dcefbc2a48bbf22a` |
| `round2/membrane-open-sweep15-mount-2/seat-3/sweeps-3x15s-10Hz-3kHz/capture.wav` | `eb0567c9467ff468` |
| `round2/bell/seat-1/steps-24-10Hz-4kHz/capture.wav` | `54e610692ac36685` |
| `round2/bell/seat-1/sweeps-4x-10Hz-8kHz/capture.wav` | `bed89727cc34eb58` |
| `round2/bell/seat-2/sweeps-4x-10Hz-8kHz/capture.wav` | `1eee67fcc4a2d33a` |
| `round2/bell/seat-3/sweeps-4x-10Hz-8kHz/capture.wav` | `d334ea53e776263b` |

## References

1. A. Farina, "Simultaneous Measurement of Impulse Response and Distortion with a Swept-Sine
   Technique", Audio Engineering Society 108th Convention, Paris, February 2000, preprint 5093.
   <https://aes.org/publications/elibrary-page/?id=10211>
2. IEC 61260-1:2014, *Electroacoustics — Octave-band and fractional-octave-band filters — Part 1:
   Specifications*, edition 1.0, International Electrotechnical Commission, February 2014.
   <https://webstore.ansi.org/standards/iec/IEC61260Ed2014>, accessed 30 November 2026.
3. ISO 266:1997, *Acoustics — Preferred frequencies*, second edition, International Organization
   for Standardization, April 1997. <https://webstore.ansi.org/standards/iso/iso2661997>, accessed
   30 November 2026.
