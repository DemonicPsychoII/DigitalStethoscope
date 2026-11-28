# Listening filter and BPM analysis design

The [listening filter and BPM analysis architecture](../../architecture/AUDIO/audio-processing.md)
assigns the filters to `L1_FILTER`, the listening path to the `L2_AUDIO` audio thread and the
analysis path to the `L2_AUDIO` BPM worker and `L1_BPM`. The filter characteristics, the switching
between listening filters and the reduction of the analysis input to the envelope use the
parameters [P08, P09 and P29](parameters.md).

## Terms

| Term | Meaning |
| --- | --- |
| Second-order section | The building block of every band filter. For each sample it computes `output[n] = b0·input[n] + b1·input[n−1] + b2·input[n−2] − a1·output[n−1] − a2·output[n−2]`; its state is the two remembered values of the transposed direct form II. |
| Coefficients | The five numbers b0, b1, b2, a1 and a2 of a second-order section. They alone set which frequencies the section passes. |
| Edge | The frequency at which a filter weakens the signal by 3 dB. |
| Order | The number of remembered values per edge. A 2nd-order edge falls by 12 dB per octave beyond the edge. |
| Envelope | The loudness of the filtered signal over time, without its oscillation. |

## Sample format

`L2_AUDIO` converts each left-aligned 32-bit working sample to single-precision floating point by
multiplying it by 2⁻³¹, so full scale is ±1. The 24 bits of the microphone sample fit the 24-bit
significand of a single-precision value, so the conversion is exact. At the output limit the value
is multiplied by 2³¹, saturated to the 32-bit range, and bits 7 to 0 are cleared. Raw at 100 % volume
therefore passes every sample unchanged.

## Filter characteristics

Every band filter is a chain of 2nd-order Butterworth sections at 16 kHz, one section per edge.

| Filter | Sections | Used by |
| --- | --- | --- |
| Murmur | high-pass 40 Hz, then low-pass 1 kHz | listening, Murmur position |
| BPM | high-pass 40 Hz, then low-pass 150 Hz | listening, BPM position; BPM worker |
| Envelope low-pass | two one-pole low-passes at 5 Hz in a row | `L1_BPM` stage A |

| Edge | Reason |
| --- | --- |
| 40 Hz high-pass, both band filters | S1 and S2 lie between 50 and 500 Hz [1, Table 1]; at 50 Hz the edge takes 1.5 dB off. Below the edge, the signal falls by 12 dB per octave, 24 dB at 10 Hz. Neither band filter raises any band. |
| 1 kHz low-pass, Murmur | Pathological murmurs reach above 200 Hz [1, Table 2]; a ductus arteriosus murmur peaks at 786 Hz [2, Figure 6]. A 2nd-order edge starts weakening an octave below itself, so the edge sits above the band it keeps: at 786 Hz the 1 kHz edge takes 1.4 dB off, an 800 Hz edge 2.9 dB. Above the edge, hiss and room noise fall by 13 dB at 2 kHz and 28 dB at 4 kHz. |
| 150 Hz low-pass, BPM | Keeps the lower part of S1 and S2, where they are loudest, and weakens murmurs above 200 Hz [1, Table 2], 12 dB at 300 Hz. Murmurs fill the time between the heart sounds, so this edge keeps the envelope low between beats. |

2nd order per edge:

- Below 10 Hz a 2nd-order edge at 40 Hz already weakens the signal by more than 24 dB.
- A steeper edge rings longer after a short sound and delays its low part more. For the 150 Hz
  low-pass, a step overshoots by 4.3 % at 2nd order and by 10.8 % at 4th order. For the 40 Hz
  high-pass, the delay at 60 Hz is 3.0 ms at 2nd order and 6.7 ms at 4th order. Heart sounds are
  short bursts, so a 2nd-order edge keeps their onsets sharp for listening and their timing in the
  envelope.
- Each edge is one second-order section, so one routine processes every band filter.

## Coefficients

- A generator script computes the coefficients of the band filters with `scipy.signal.butter` in
  second-order sections [3] from the order, edge and sample rate in [P08](parameters.md). It writes
  them as a constant single-precision table into a C source file of `L1_FILTER`.
- A static check runs the generator again and fails when the generated file differs from the
  committed one.
- The one-pole coefficient of the envelope low-pass is `1 − e^(−2π · 5 Hz / 16,000 Hz)` = 0.001962.
  The same generator computes it.

## Listening paths and switching

- All three listening paths run on every block: Raw, the Murmur instance and the listening BPM
  instance. When the switch moves, the newly selected filter has already settled.
- On a new switch position, the output fades linearly from the old path to the new one over 20 ms,
  which is 320 samples or 5 blocks ([P09](parameters.md)). The gain of the new path rises by 1/320
  per sample. Both paths filter the same microphone signal, so in their shared band they output
  nearly the same signal, and the linear fade keeps the level. A new position reaches the audio
  thread at least 30 ms after the previous one ([P10](../cross-module.md#parameters)), so a fade
  always ends before the next one starts.
- A new volume applies from the next block on, without a ramp.
- A switch with no closed contact, between two positions, keeps the last stable position and is no
  failure. The [input rules](../cross-module.md#design-constraints) define the switch reading.
- Filter state is cleared when the stream starts.

## Analysis input reduction

![Reduction of the analysis input to the envelope](rendered/analysis_input_reduction.svg)

*How is 16 kHz audio reduced to the envelope in the analysis window?* Source:
[puml/analysis-input-reduction.puml](puml/analysis-input-reduction.puml)

`L1_BPM` stage A takes the output of the analysis BPM filter, sample by sample:

1. **Rectify:** the absolute value of each sample.
2. **Smooth:** two one-pole low-passes in a row, each `state = state + 0.001962 · (input − state)`.
3. **Keep every 160th value:** 16,000 ÷ 160 = 100 envelope values per second. The counter carries
   over block boundaries; 160 samples are 2.5 blocks.

An 8-second window then holds 800 values, 3.2 KB, instead of 128,000 samples, 512 KB.

### Envelope rate

100 values per second keep everything the estimate needs over 30–200 BPM:

- **Curve detail:** after the smoothing, the envelope is 14 dB down at 10 Hz and 40 dB down at 50 Hz,
  the highest frequency that 100 values per second represent. Keeping 1 value in 160 therefore folds
  no visible content back into the curve. The repeat rate of 200 BPM, 3.33 Hz, loses 3.2 dB.
- **Step size:** the period estimate compares the window with itself shifted by whole values of
  10 ms. One step changes the result most at the fast end of the range:

| Heart rate | Period | Values per period | One step changes the result by | Error of the nearest step at most |
| --- | --- | --- | --- | --- |
| 30 BPM | 2.0 s | 200 | 0.3 BPM | 0.15 BPM |
| 60 BPM | 1.0 s | 100 | 0.6 BPM | 0.3 BPM |
| 100 BPM | 0.6 s | 60 | 1.7 BPM | 0.8 BPM |
| 200 BPM | 0.3 s | 30 | 6.5 BPM | 3.3 BPM |

The nearest step alone stays within the ±5 BPM of [P06](parameters.md) over the whole range; the
parabolic refinement of stage C places the period between the steps.

| Envelope rate | Kept | Nearest-step error at 200 BPM | Window | Period-estimate work |
| --- | --- | --- | --- | --- |
| 50 per second | 1 in 320 | 6.5 BPM, outside ±5 BPM | 1.6 KB | ¼ |
| 100 per second | 1 in 160 | 3.3 BPM | 3.2 KB | 1 |
| 200 per second | 1 in 80 | 1.7 BPM | 6.4 KB | 4 |

At 200 values per second, both the window and the number of shifts double, for detail that the
smoothing has already removed.

## Expected verification

| Scenario | Basis | Expected result |
| --- | --- | --- |
| Generated coefficient file changed by hand, or a value in P08 changed without regenerating | VT-03 | The static check fails |
| Sine tones from 10 Hz to 4 kHz through the Murmur and the BPM filter on the host | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | The gain of the single-precision routine differs from the double-precision design by at most 0.1 dB wherever the design is above −40 dB |
| Raw position, 100 % volume, known RX block | VT-03 | Both TX slots equal the left RX slot with bits 7 to 0 cleared |
| Switch from Raw to Murmur while a tone plays | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | For 320 samples the output is `(1 − g)` · Raw + `g` · Murmur, with `g` rising by 1/320 per sample; afterwards Murmur alone |
| Switch held between two positions for 2 s while listening | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | The last filter stays; no mute and no error |
| Tone bursts repeating at 75 BPM through stage A | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | 100 envelope values per second; the envelope repeats every 80 values |

## Sources

[1] K. M. Roh, A. Awosika and R. M. Millis, "Advances in Wearable Stethoscope Technology:
Opportunities for the Early Detection and Prevention of Cardiovascular Diseases," *Cureus*,
vol. 16, no. 12, e75446, 10 December 2024, Table 1 "Heart sounds and characteristics" and Table 2
"Heart sounds and frequency ranges" (p. 3),
[doi:10.7759/cureus.75446](https://doi.org/10.7759/cureus.75446), accessed 28 November 2026.

[2] A.-L. Noponen, S. Lukkarinen, A. Angerla and R. Sepponen, "Phono-spectrographic analysis of
heart murmur in children," *BMC Pediatrics*, vol. 7, article 23, 2007, Figure 6 (ductus
arteriosus, peak frequency 786 Hz),
[doi:10.1186/1471-2431-7-23](https://doi.org/10.1186/1471-2431-7-23), accessed 28 November 2026.

[3] The SciPy community, *scipy.signal.butter*, SciPy v1.18.0 documentation,
[scipy.signal.butter](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.butter.html),
accessed 28 November 2026.
