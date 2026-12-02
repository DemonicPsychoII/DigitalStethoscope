# Listening filter and BPM analysis design

The [listening filter and BPM analysis architecture](../../architecture/AUDIO/audio-processing.md)
assigns the filters to `L1_FILTER`, the listening path to the `L2_AUDIO` audio thread and the
analysis path to the `L2_AUDIO` BPM worker and `L1_BPM`. The filter characteristics, the switching
between listening filters, the listening volume and peak limiting, the reduction of the analysis input to the envelope, the window estimate,
the session result and the BPM worker use the parameters [P07, P08, P09 and P29](parameters.md).

## Terms

| Term | Meaning |
| --- | --- |
| Second-order section | The building block of every band filter. For each sample it computes `output[n] = b0·input[n] + b1·input[n−1] + b2·input[n−2] − a1·output[n−1] − a2·output[n−2]`; its state is the two remembered values of the transposed direct form II. |
| Coefficients | The five numbers b0, b1, b2, a1 and a2 of a second-order section. They alone set which frequencies the section passes. |
| Edge | The frequency at which a filter weakens the signal by 3 dB. |
| Order | The number of remembered values per edge. A 2nd-order edge falls by 12 dB per octave beyond the edge. |
| Quality factor (Q) | Sets the width of a peaking section. A larger Q gives a narrower peak. |
| Envelope | The loudness of the filtered signal over time, without its oscillation. |
| Shift | A time offset in whole envelope values of 10 ms. A heart rate of 60 BPM repeats after a shift of 100 values. |
| Normalised autocorrelation | For each shift, how well the window matches itself moved by that shift, from −1 to 1. Only the overlapping part counts, and it is scaled by the energy of both overlapping parts. A heartbeat pattern that repeats every period gives a peak at that period. |
| Strength | The normalised autocorrelation at the chosen peak. |

## Sample format

- **Input:** `L2_AUDIO` shifts the left-aligned 32-bit working sample right by 8 bits, keeping its
  sign, and converts the resulting 24-bit integer, −8,388,608 to 8,388,607, to single-precision
  floating point. The significand of a single-precision value holds 24 bits, so the conversion is
  exact.
- **Units:** the filters, the volume and the envelope work in these 24-bit units, without a scale
  factor. The filter sections are linear, so their coefficients do not depend on the unit, and the log step
  of stage C divides by the window mean, so the estimate does not depend on it either.
- **Output:** the value rounds to the nearest integer, stays within the integer ceiling of
  ±7,130,316 in 24-bit units, and shifts left by 8 bits into the 32-bit slot. At 80 % volume,
  Raw passes samples within the ceiling unchanged after one block when limiter gain is unity.
- **Floating point rather than integers:** the poles of the 40 Hz high-pass lie at a radius of
  0.989 (a1 = −1.9778, a2 = 0.9780, computed with `scipy.signal.butter` [3]), so its output
  depends on small differences between large state values. In integer arithmetic, the state needs
  extra fraction bits and every section needs a scaling against overflow; in single precision, the
  exponent provides both.

## Filter characteristics

Both band filters use 2nd-order Butterworth sections at 16 kHz, one section per edge.
Murmur adds two second-order peaking sections. Both band filters in `L1_FILTER` are linear.

| Filter | Sections | Used by |
| --- | --- | --- |
| Murmur | high-pass 62 Hz with 4 dB make-up gain, low-pass 1 kHz, then peaks at 125 Hz (3 dB, Q = 1.2) and 300 Hz (4 dB, Q = 1.0) | listening, Murmur position |
| BPM | high-pass 40 Hz, then low-pass 150 Hz | listening, BPM position, and analysis input; one instance on the audio thread |
| Envelope low-pass | two one-pole low-passes at 5 Hz in a row | `L1_BPM` stage A |

| Edge | Reason |
| --- | --- |
| 62 Hz high-pass, Murmur | The edge offsets the make-up gain and the tails of both peaks below 40 Hz. At 40 Hz the net gain is about −4 dB. At 50 Hz it is about −0.7 dB, within the band of S1 and S2 [1, Table 1]. |
| 4 dB make-up gain and 125 Hz peak, Murmur | The make-up gain compensates broadband loss through the microphone adapter vent. The broad 125 Hz peak adds low-mid gain, with roughly 6–8 dB of total compensation from 100 to 200 Hz relative to the 40 Hz–1 kHz band response at unity gain. The compensation is bounded to retain the vent's damping of the adapter resonance. |
| 300 Hz peak, Murmur | The broad peak emphasizes quieter murmur components in the mid band [1, Table 2]. The net gain is about 8.4 dB at 300 Hz and about 5.7 dB at 500 Hz. |
| 40 Hz high-pass, BPM | The edge keeps the low part of S1 and S2 [1, Table 1], with a loss of 1.5 dB at 50 Hz. Below the edge, the gain falls by 12 dB per octave, reaching −24 dB at 10 Hz. |
| 1 kHz low-pass, Murmur | Pathological murmurs reach above 200 Hz [1, Table 2]; a ductus arteriosus murmur peaks at 786 Hz [2, Figure 6]. A 2nd-order edge starts weakening an octave below itself, so the edge sits above the band it keeps: at 786 Hz the 1 kHz edge takes 1.4 dB off, an 800 Hz edge 2.9 dB. Above the edge, hiss and room noise fall by 13 dB at 2 kHz and 28 dB at 4 kHz. |
| 150 Hz low-pass, BPM | Keeps the lower part of S1 and S2, where they are loudest, and weakens murmurs above 200 Hz [1, Table 2], 12 dB at 300 Hz. Murmurs fill the time between the heart sounds, so this edge keeps the envelope low between beats. |

2nd order per edge:

- A steeper edge rings longer after a short sound and delays its low part more. For the 150 Hz
  low-pass, a step overshoots by 4.3 % at 2nd order and by 10.8 % at 4th order. For the 40 Hz
  high-pass, the delay at 60 Hz is 3.0 ms at 2nd order and 6.0 ms at 4th order. Heart sounds are
  short bursts, so a 2nd-order edge keeps their onsets sharp for listening and their timing in the
  envelope.
- The same second-order section processes each edge and each peaking section.

## Coefficients

- A generator script computes the band edges with `scipy.signal.butter` in second-order sections
  [3] and the peaking sections with the Audio EQ Cookbook peaking equalizer equations [4].
  It reads the edges, gains, quality factors and sample rate from [P08](parameters.md#p08),
  scales the Murmur high-pass numerator by 10^(4/20), and writes the sections as constant
  single-precision tables for `L1_FILTER`.
- A static check runs the generator again and fails when the generated file differs from the
  committed one.
- The one-pole coefficient of the envelope low-pass is `1 − e^(−2π · 5 Hz / 16,000 Hz)` = 0.001962.
  The same generator computes it.

## Listening paths and switching

- All three listening paths run on every block: Raw, the Murmur instance and the BPM instance,
  whose output also feeds the analysis. When the switch moves, the newly selected filter has
  already settled.
- On a new switch position, the output fades linearly from the old path to the new one over 20 ms,
  which is 320 samples or 5 blocks ([P09](parameters.md#p09)). The gain of the new path rises by 1/320
  per sample. The linear fade also interpolates the level difference from Murmur equalization.
  A new position reaches the audio
  thread at least 30 ms after the previous one ([P10](../cross-module.md#p10)), so a fade
  normally ends before the next one starts. A position that arrives during a fade ends that fade at
  once and starts a new fade from the path that was fading in.
- A switch with no closed contact, between two positions, keeps the last stable position and is no
  failure. The [input rules](../cross-module.md#design-constraints) define the switch reading.
- Filter state is cleared when the stream starts.

## Listening volume

`L2_AUDIO` computes one gain per block from the potentiometer percentage `p` and applies it to
the selected or crossfaded listening sample. A change ramps the applied gain linearly over
one 64-sample block. The first block starts at the requested gain.

| Potentiometer setting | Linear gain |
| --- | --- |
| 0–80 % | `p / 80`, from mute to unity |
| Above 80 %, below 95 % | `16^((p − 80) / (95 − 80))`, in equal decibel steps for each percentage point |
| 95–100 % | 16×, approximately +24 dB from `20 × log₁₀(16)` |

Linear attenuation gives mute at the lower end and reserves the upper range to amplify quiet
sounds. The gain reaches its maximum before the end of travel so the potentiometer can reach
maximum amplification when its reading stops short of 100 %.

## Listening peak limiting

After volume gain, `L2_AUDIO` measures the absolute peak of the current block and retains its
samples for the next block. Playback starts with one silent block and has one block of lookahead
(64 samples, 4 ms at the P01 block size) in every listening position. The BPM filter output goes
directly to analysis in the current block.

For each block, the limiter envelope is the maximum of the current peak, the delayed peak and
the previous envelope multiplied by `exp(−4 ms / 150 ms)` (0.973686). The target gain is the
smaller of unity and the ceiling divided by the envelope when the envelope exceeds the ceiling.
The ceiling is 85 % of 2²³ (7,130,316.8 in 24-bit units). The limiter ramps linearly from the
previous gain to the target across the delayed block. The ramp anticipates peaks in the next
block, while the 150 ms envelope release lets gain recover gradually. The delay and envelope
start at zero and the limiter gain starts at unity.

## Analysis input reduction

![Reduction of the analysis input to the envelope](rendered/analysis_input_reduction.svg)

*How is 16 kHz audio reduced to the envelope in the analysis window?* Source:
[puml/analysis-input-reduction.puml](puml/analysis-input-reduction.puml)

The audio thread runs stage A on the output of the BPM filter for each block of a session as it
arrives; it costs 2 multiply-adds per sample. Only envelope values are kept; the log step and
stages C to E run once per second on the BPM worker, on a copy of the whole window
([stage C](#stage-c-period-estimate)).

`L1_BPM` stage A takes the output of the BPM filter, sample by sample:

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
| 30 BPM | 2.0 s | 200 | 0.15 BPM | 0.075 BPM |
| 60 BPM | 1.0 s | 100 | 0.6 BPM | 0.3 BPM |
| 100 BPM | 0.6 s | 60 | 1.7 BPM | 0.8 BPM |
| 200 BPM | 0.3 s | 30 | 6.5 BPM | 3.3 BPM |

The nearest step alone stays within the ±5 BPM of [P06](parameters.md#p06) over the whole range; the
parabolic refinement of stage C places the period between the steps.

| Envelope rate | Kept | Nearest-step error at 200 BPM | Window | Period-estimate work |
| --- | --- | --- | --- | --- |
| 50 per second | 1 in 320 | 6.5 BPM, outside ±5 BPM | 1.6 KB | ¼ |
| 100 per second | 1 in 160 | 3.3 BPM | 3.2 KB | 1 |
| 200 per second | 1 in 80 | 1.7 BPM | 6.4 KB | 4 |

At 200 values per second, both the window and the number of shifts double, for detail that the
smoothing has already removed.

## Window estimate

![Window decision](rendered/window_decision.svg)

*How does one update turn the window into an estimate or a rejection?* Source:
[puml/window-decision.puml](puml/window-decision.puml)

### Stage B: window

- The envelope store is a ring of 900 values and a 32-bit started count: the number of values
  whose write has started since the session begin. The window of an update is the 800 values before
  its count, 8 s ([P29-WINDOW](parameters.md#p29-window)); the other 100 values are the slack for one update
  interval.
- The audio thread signals an update each time the count reaches a multiple of 100, once per second,
  from 800 on. The first estimate of a session therefore comes 8 s after its first block.
- The BPM worker copies the 800 values of the update and then reads the started count. New values
  first fill the 100 slack values, so the copy is intact when the started count lies at most 100
  beyond the count of the update. Otherwise the window counts as rejected with the reason analysis
  late.
- Each update is identified by its count. The worker remembers the count of the last update it
  handled; a newer update record whose count lies more than 100 beyond it means that the audio
  thread replaced updates in between, and each replaced update counts as analysis late. Every due
  update is thereby counted exactly once, whether it was handled, replaced or overwritten.
- Each estimate covers the interval from the first to the last microphone sample of its 800 values.

### Stage C: period estimate

1. **Copy:** the 800 values in time order into a scratch window of 3.2 KB; the ring stays unchanged.
2. **Log step:** each value becomes `log(1 + value / window mean)`, then the window mean is
   subtracted. A window whose mean is 0, or whose values are all equal after the log step, has no
   pattern; it is rejected with the reason no repeat before step 3. The logarithm compresses loud peaks, so one loud beat, a knock or a single loud heart
   sound does not dominate the correlation, and the pattern of every beat counts.
3. **Normalised autocorrelation** for every shift from 19 to 201 values:
   - A heart rate of R BPM repeats after 60 ÷ R seconds, which is 6,000 ÷ R envelope values. 200 BPM
     is therefore a shift of 30 values and 30 BPM a shift of 200 values. Shifts 30 to 200 hold every
     period of the range, so no other shift is a result in range.
   - Shifts 20 to 29 hold the periods of 201 to 300 BPM. A rate above the range also has a peak at
     two periods, inside shifts 30 to 200; without the shorter shifts, stage D would accept that
     peak at half the rate. With them, the faster-rate check finds the true period, and the range
     check rejects it.
   - Shift 19 and shift 201 are computed only as neighbours: step 5 compares each shift with both
     neighbours to find a peak, and the refinement in stage D fits a parabola through a peak and its
     neighbours.
   - No longer shift is needed. A heartbeat pattern also produces peaks at 2, 3, … periods, but the
     true period is always the shortest of them, and stage D only ever looks for a shorter period
     below the highest peak, never for a longer one.
   - At shift s, 800 − s values overlap, so each shift costs 800 − s multiply-adds: 781 at shift 19
     and 599 at shift 201, 126,270 for all 183 shifts.
   - The normalisation divides by the square root of the energies of both overlapping parts. Both
     are summed upward, starting at shift 201 with 599 values each and adding one value each per
     smaller shift, so every partial sum only grows and stays non-negative in single precision. This
     costs 2 × 599 + 2 × 182 = 1,562 multiply-adds. When either energy is 0, the correlation at that
     shift is 0. One update therefore needs about 128,000 multiply-adds, 800 logarithms and 183
     square roots.
4. **Shift weighting:** each value is multiplied by `(800 − shift) / 800`, the share of the window
   that overlaps at that shift. Every multiple of the period also produces a peak; the weighting
   makes the peak at the true period higher than the peaks at its multiples.
5. **Peaks:** every shift between 20 and 200 whose weighted correlation is higher than at the
   shift before it and at least as high as at the shift after it.

For a heart rate of 60 BPM, the weighted correlation typically shows:

| Shift | Peak from | Height |
| --- | --- | --- |
| 100 | the period: each beat matches the next one | highest |
| 200 | two periods: each beat matches the one after next | lower, through the weighting |
| about 30 to 70 | S1 matching S2 of the same beat, when S1 and S2 are separate | clearly lower; its shift depends on the spacing of S1 and S2 |

### Stage D: window decision

1. **Highest peak** of the weighted correlation between shifts 30 and 200. The peaks at shifts 20
   to 29 serve only as candidates of step 2.
2. **Faster-rate check:** the divisors 4, 3 and 2 are tried in this order. For each, the highest
   peak within ±10 % of the highest peak's shift ÷ divisor is a candidate. The first candidate that
   reaches 0.6 of the highest peak replaces it. When the highest peak already lies at 70 BPM or more,
   the candidate must reach 0.95.
   - Example: the highest peak lies at shift 200 (30 BPM). Shift 100 ± 10 % is the candidate for the
     divisor 2. If its peak reaches 0.6 of the highest, the result is 60 BPM. The check thus finds the
     single-beat period below a two-beat peak, so the rate is not halved.
   - From 70 BPM on, a peak at half the period is mostly S1 matching S2; the strict fraction of 0.95
     keeps that peak from doubling the rate. A peak of S1 and S2 that lies outside ±10 % of half
     the period is no candidate at all.
3. **Hold rule:** stage D keeps the held shift, the number of updates in disagreement, and the
   number of updates without a usable window.
   - When the new shift differs from the held shift by more than 15 % and a peak within 15 % of the
     held shift reaches 0.2 of the highest peak, that peak is taken instead. An update whose new
     peak has a strength of at least 0.4 counts as a disagreement; after 10 disagreements in a row
     the new shift is taken.
   - A chosen peak with a strength of at least 0.4 becomes the held shift. After 10 updates in a row
     below 0.4 the held shift is cleared.
   - The rule keeps a stable rate through single windows in which a rival period wins, and still
     follows a real change of the heart rate after 10 s.
4. **Refinement:** a parabola through the unweighted correlation at the chosen shift and its two
   neighbours places the period between two shifts. The offset from the chosen shift is limited to
   ±0.5: the peak was chosen on the weighted correlation, and the unweighted values around it can
   rise to one side, which would move an unlimited offset far from the peak. Without a curvature
   downward, the shift itself is the period. BPM = 60 × 100 ÷ period in values, rounded to the
   nearest 0.1 BPM, the resolution of stage E.
5. **Checks.** The first two run before stage C, the next two inside it and the last two after the
   refinement. The first failed check is the rejection reason, and no later step runs:

| Check | When | Rejection reason | Reason for the check |
| --- | --- | --- | --- |
| Clipped samples ≤ 1 % of the window | before stage C | clipping | Clipping cuts the loudest parts out of the envelope and distorts its pattern |
| Silent samples ≤ 1 % of the window | before stage C | no microphone signal | A run of exact zeros means that the microphone delivers no signal |
| Window mean above 0 and values not all equal after the log step | stage C, step 2 | no repeat | A window without variation has no pattern, and its correlation is undefined |
| A peak exists between shifts 30 and 200 | stage C, step 5 | no repeat | Without a peak, the window has no repeat period in the range |
| 30.0 ≤ BPM ≤ 200.0, on the rounded value | after the refinement | outside range | The refinement can move a peak at the range limit beyond it. Neighbours of a shift overlap by different numbers of values, which moves the parabola of an exact 200 BPM pattern by about 0.01 BPM; the rounding keeps such a window in range |
| Strength ≥ 0.4 | after the refinement | weak repeat | Below it, the repeat is not distinguishable from noise: see [strength limit](#strength-limit) |

A window rejected up to and including the peak search, and a window counted as analysis late, leave
the hold rule unchanged. A window with a peak updates it in step 3, before the range and strength
checks, so it does so also when one of these two rejects the window.

An accepted window gives its BPM value, its strength and its interval. A rejected window gives its
reason and no BPM value.

### Strength limit

Noise alone also gives correlation peaks. The 5 Hz envelope low-pass lets the envelope change only
roughly every 0.1 s, so an 8 s window holds only about 80 independent values, and the correlation of
unrelated values at one shift scatters by about 1 / √80 = 0.11. The highest of the 171 shifts
therefore lies well above 0.1 by chance. White noise through the BPM filter and stage A, in 200
sessions of 15 s with 8 windows each, gives at the highest peak:

| Strength limit | Noise windows at or above it, of 1,600 | Noise sessions that become valid, of 200 |
| --- | --- | --- |
| 0.1 | 95 % | 98.5 % |
| 0.2 | 39 % | 37 % |
| 0.3 | 5.3 % | 0.5 % |
| 0.4 | 0.13 % | 0 |

The median noise strength is 0.18 and the 99.9th percentile 0.40. At 0.4, a window of noise alone is
almost never accepted, and the accepted share of stage E rejects the rare one. A heartbeat pattern
repeats in every beat of the window and reaches a strength close to 1.

### Clipping and silence counts

- For every unfiltered block of a session, the audio thread counts the clipped samples, at the
  most positive or most negative 24-bit code, and the silent samples, exactly 0.
- It sums both counts per update interval of 1 s, keeps the last 8 sums, one window, and passes
  the window's totals with the update. Stage D divides them by the window's 128,000 microphone
  samples.
- A session begin clears the envelope state, the store, the sums, the held shift and both counters
  of the hold rule.

### Memory

| Item | Size |
| --- | --- |
| Envelope store, 900 values and the count | 3,604 B |
| Scratch window, 800 values | 3,200 B |
| Correlation, 183 shifts | 732 B |
| Clipping and silence sums, hold rule, envelope state | under 100 B |

## Session result

Stage E collects every window decision of the session and, at the session end, gives one valid BPM
value or one rejection reason ([P07](parameters.md#p07)).

### Collection

For each window decision, stage E keeps:

| Item | Content | Size |
| --- | --- | --- |
| Window count | accepted and rejected windows, skipped windows included | 2 × 4 B |
| Rejection count per reason | no repeat, outside range, clipping, no microphone signal, weak repeat, analysis late | 6 × 4 B |
| BPM histogram | one 32-bit count per 0.1 BPM from 30.0 to 200.0 BPM, 1,701 bins; each accepted BPM value is rounded to the nearest bin | 6,804 B |
| Coverage | covered samples and the end of the covered span | 2 × 8 B |

The histogram has a fixed size for any session length and gives the median to 0.1 BPM, 50 times
finer than the ±5 BPM of [P06](parameters.md#p06). At one estimate per second, a 32-bit count
overflows only after more than 136 years.

Coverage needs no list of intervals. Windows arrive in time order, each starting after the previous
one, so a new accepted interval either extends the covered span or starts a new one:

- If it starts after the end of the covered span, its full length is added.
- Otherwise, only the part beyond the end of the covered span is added.

A skipped window counts as rejected with the reason analysis late. Every window lies between the
session begin and end, so its interval already lies within the session bounds.

### Validity

At the end of a session of at least the minimum length ([P05](parameters.md#p05)):

| Condition | Rule |
| --- | --- |
| Accepted share | At least half of the window decisions are accepted |
| Coverage | Covered samples are at least 80 % of the session length in samples |
| Value | The median of the accepted BPM values: the middle bin, or for an even count the mean of the two middle bins |

Both conditions hold: the result is valid with the median. Otherwise the result is invalid with
the most frequent rejection reason among the windows; on equal counts, the reason that comes first
in the [check table](#stage-d-window-decision), and analysis late last. A session of at least the
minimum length always has window decisions, because the minimum is longer than one window.

Both conditions are needed. Each window spans 8 s, so the first and the last accepted window alone
can cover the whole session; the accepted share then fails a session that was rubbed or silent in
between. The share alone would pass a session whose accepted windows all fall into its first part, as
after a knock near its end; coverage fails that session. The median ignores single wrong windows. A real change
of the heart rate during the session, such as recovery after exercise, still gives a result.

| Session of 15 s | Window decisions | Accepted | Coverage | Result |
| --- | --- | --- | --- | --- |
| Clean signal | 8, at 8 to 15 s | 8 | 15 s, 100 % | valid, median of 8 |
| Rubbing from 9 to 13 s | 8 | 2 (8 s and 9 s) | 9 s, 60 % | invalid, weak repeat |
| Knock at 7 s, clipped; every window from 0–8 s to 7–15 s contains it | 8 | 0 | 0 % | invalid, clipping |
| Knock at 12 s, clipped | 8 | 4 (8 to 11 s) | 11 s, 73 % | invalid, clipping |

## BPM worker

![BPM worker signals and reports](rendered/bpm_worker_signals.svg)

*How do the audio thread, the BPM worker and `L2_CONTROL` exchange session signals and reports?*
Source: [puml/bpm-worker-signals.puml](puml/bpm-worker-signals.puml)

### Thread and memory

| Item | Value | Reason |
| --- | --- | --- |
| Priority | 7, below `L2_CONTROL` (5) and above `L2_COMMUNICATION` (10) | Analysis load delays neither the audio blocks nor the control events |
| Stack | 2,048 B in internal RAM | Stages C to E keep their buffers outside the stack. The deepest call chain is the worker loop, `bpm_decideWindow`, one stage and one helper: 4 frames of at most 256 B each, 1,024 B, which leaves half of the stack as reserve for the saved thread context. Thread stacks stay in internal RAM ([queues and memory](../cross-module.md#queues-and-memory)) |
| Buffers | Envelope store 3,604 B, written by the audio thread; scratch window 3,200 B, correlation 732 B and stage E 6,852 B, owned by the worker; all static in internal RAM | No heap use; fixed sizes for any session length |
| Processor time per update | At most 4 ms | About 128,000 multiply-adds at about 4 cycles each, with two loads per product, and 800 logarithms at about 150 cycles each: about 630,000 cycles, 2.6 ms at 240 MHz |
| Compilation of `L1_BPM` | Optimized for speed (`-O2`) with fused multiply-add contraction (`-ffp-contract=fast`) | Keeps the correlation sum in a floating-point register and contracts each product-add into one fused instruction so the correlation loop stays within the 4 ms processor-time budget. Fused rounding stays within the host-to-target tolerance of the [expected verification](#expected-verification) |
| Time from signal to decision | At most 100 ms | The audio thread may use 3 of every 4 ms ([P02](parameters.md#p02)), which leaves the worker at least a quarter of the processor: 4 ms of work end within 16 ms. 100 ms keeps a margin for `L2_CONTROL` and stays a tenth of the 1 s that the 100 values of slack cover |

### Signals from the audio thread

The audio thread never waits for the worker. It publishes each signal in a place that only the
worker clears, then gives the worker's semaphore, which counts at most to 1:

| Signal | Place | Content | When the worker has not taken the previous one |
| --- | --- | --- | --- |
| Session begin | pending bit and begin record | session identity | not possible: Start is refused while Analysing |
| Update | update record | count of the update; clipped and silent totals of the window | the new record replaces the old one; the worker counts the replaced update from the counts |
| Minimum length reached | pending bit | none | once per session |
| Session end | pending bit and end record | session length in samples; count of the last update signalled | once per session |

- Every location that both threads access is an atomic object: the pending bits, the record
  fields, the sequence number, the started count, the last handled count and each value of the
  envelope store, which holds the 32-bit pattern of the float. Plain accesses use relaxed order; the
  fences below order them. On the single-core target, a relaxed access is a plain load or store and
  a fence only keeps the compiler from moving accesses across it.
- **Pending bits:** the audio thread writes the begin or end record, then sets the bit with a
  release fetch-or. The worker takes all bits with one acquire-release exchange and then reads the
  records.
- **Update record**, a sequence lock: the audio thread makes the sequence number odd, issues a
  release fence, writes the fields and makes the number even with a release store. The worker loads
  the number with acquire, reads the fields, issues an acquire fence and loads the number again; it
  repeats the read when the number was odd or changed. The release store also publishes every
  envelope value written before the record.
- **Envelope store:** for each value, the audio thread first advances the started count, issues a
  release fence and then writes the value. The worker copies the values, issues an acquire fence and
  then loads the started count. A copied value that a new write replaced is therefore always
  followed by a started count that shows that write.
- **Session begin:** the audio thread writes an update record with count 0 before it sets the begin
  bit. The worker sets its last handled count to 700, the count before the first update of 800, so
  the first update counts no late one and no record of the previous session looks new.
- At the session end, the worker first handles a newer update record, then counts every update
  between the last one it handled and the last one signalled as analysis late. When it cancels, it
  handles no update and sets its last handled count to the count in the update record, so no update
  of the cancelled session stays open for `MONITOR`.

### Order and session policy

The worker handles the signals it took in the order begin, update, minimum length reached, end. A
pure function of the session state, the signal and, for the end, whether the session length in the
end record reaches the minimum gives the action; it has no side effects and is tested on the host:

| State | Begin | Update | Minimum length reached | End, length ≥ minimum | End, length < minimum |
| --- | --- | --- | --- | --- | --- |
| Idle | clear C to E; Collecting | ignore | ignore | ignore | ignore |
| Collecting | clear C to E; Collecting | copy the window, run C to E, post a validity update | report the minimum length; Minimum reached | count late updates, finalize, report the result; Idle | cancel, report cancelled; Idle |
| Minimum reached | clear C to E; Collecting | copy the window, run C to E, post a validity update | ignore | count late updates, finalize, report the result; Idle | not possible |

The session length in the end record decides between finalizing and cancelling. The audio thread
signals the minimum from the same count, so a session that showed the minimum always reaches it at
the end.

### Reports to `L2_CONTROL`

| Report | Path | Content | Rule |
| --- | --- | --- | --- |
| Validity update | control event queue ([P11](../cross-module.md#p11)), posted without waiting | session identity; accepted with BPM value or rejected with reason | dropped when the queue is full |
| Minimum length reached | slot, then the control signal | session identity | never dropped; `L2_CONTROL` clears the slot by reading it |
| Outcome | slot, then the control signal | session identity; cancelled, valid with BPM value and interval, or invalid with reason | never dropped; `L2_CONTROL` clears the slot by reading it |

`L2_CONTROL` waits on its event queue and on the control signal together. Raising the signal
cannot fail, so a full event queue delays neither report.

### Stall

The worker keeps an atomic busy flag and a progress count. It sets the flag before it takes the
signals, clears it after it has published every report for them, and then increments the count.
`MONITOR` reports `HEART_RATE_WORKER_STALL` to `L2_CONTROL` when, with an unchanged progress count
for more than 2 s, the busy flag is set, a pending bit is set or the count in the update record lies
beyond the worker's last handled count ([P29-WORKER](parameters.md#p29-worker)). A taken end therefore stays watched until its
outcome is published. A decision takes at most 100 ms, so 2 s separates a stall from normal load.

## Library interfaces

Both libraries are pure C: no Zephyr header, no heap, no logging. Every state is a structure that
the caller allocates and passes in; the libraries keep no global state.

### `L1_FILTER`

| Interface | Inputs | Behavior |
| --- | --- | --- |
| `enum filter_kind` | – | `FILTER_KIND_MURMUR`, `FILTER_KIND_BPM` |
| `struct filter_instance` | – | The kind and two state values per second-order section |
| `filter_initialize(instance, kind)` | instance, kind | Selects the generated coefficients of the kind and clears the state |
| `filter_clear(instance)` | instance | Clears the state; the kind stays |
| `filter_processBlock(instance, input, output, sampleCount)` | `const float *input`, `float *output`, which may be the same array | Runs the sections of the kind over the samples in order |
| `struct filter_envelope` | – | The states of the two one-pole low-passes |
| `filter_clearEnvelope(envelope)` | envelope | Clears both states |
| `filter_smoothEnvelope(envelope, rectified, smoothed, sampleCount)` | `const float *rectified`, `float *smoothed`, which may be the same array | Runs both one-pole low-passes over the samples in order |

The generated coefficient table is a constant array per kind; no interface writes it.

### `L1_BPM` envelope part, audio thread

| Interface | Inputs | Behavior |
| --- | --- | --- |
| `struct bpm_envelope` | – | The `filter_envelope` state and the counter of samples since the last kept value |
| `struct bpm_envelope_store` | – | 900 envelope values, each an `atomic_uint` holding the bit pattern of the float, and `startedCount`, an `atomic_uint` of the values whose write has started since the session begin |
| `bpm_beginEnvelope(envelope, store)` | – | Clears the envelope state and sets `startedCount` to 0 |
| `bpm_addFilteredBlock(envelope, store, filteredSamples, sampleCount)` | output of the BPM filter | Stage A over the samples; for each kept value advances `startedCount`, issues a release fence and writes the value; returns `startedCount` after the block |

The audio thread signals an update when the returned count passed a multiple of 100 from 800 on.

### `L1_BPM` estimate part, BPM worker

| Interface | Inputs | Behavior |
| --- | --- | --- |
| `struct bpm_estimator` | – | Scratch window, correlation, hold rule and stage E |
| `struct bpm_clipping_and_silence_counts` | – | `clippedSamples`, `silentSamples` of the window |
| `enum bpm_reason` | – | `BPM_REASON_NONE`, `BPM_REASON_NO_REPEAT`, `BPM_REASON_OUTSIDE_RANGE`, `BPM_REASON_CLIPPING`, `BPM_REASON_NO_MICROPHONE_SIGNAL`, `BPM_REASON_WEAK_REPEAT`, `BPM_REASON_ANALYSIS_LATE` |
| `struct bpm_window_decision` | – | `accepted`, `beatsPerMinute`, `strength`, `reason`, `firstSample`, `lastSample` |
| `struct bpm_session_result` | – | `valid`, `beatsPerMinute`, `reason`, `coveredSamples` |
| `bpm_beginSession(estimator)` | – | Clears stages C to E |
| `bpm_copyWindow(estimator, store, updateCount)` | count of the update | Copies the 800 values before `updateCount` into the scratch window, issues an acquire fence, loads `startedCount` and returns false when it lies more than 100 beyond `updateCount` |
| `bpm_decideWindow(estimator, clippingAndSilenceCounts, updateCount)` | clipping and silence counts of the window, count of the update | Stages C and D on the scratch window and stage E collection; returns the window decision. The interval follows from the count: the window covers samples `(updateCount − 800) × 160` to `updateCount × 160 − 1` of the session |
| `bpm_addSkippedWindows(estimator, skippedCount)` | count | Counts the windows as rejected with `BPM_REASON_ANALYSIS_LATE` |
| `bpm_finalizeSession(estimator, sessionLengthSamples)` | session length | The validity rule of stage E; returns the session result |

### `L2_AUDIO` session policy

| Interface | Inputs | Behavior |
| --- | --- | --- |
| `enum audio_bpm_session_state` | – | `AUDIO_BPM_SESSION_IDLE`, `AUDIO_BPM_SESSION_COLLECTING`, `AUDIO_BPM_SESSION_MINIMUM_REACHED` |
| `enum audio_bpm_signal` | – | `AUDIO_BPM_SIGNAL_BEGIN`, `AUDIO_BPM_SIGNAL_UPDATE`, `AUDIO_BPM_SIGNAL_MINIMUM_REACHED`, `AUDIO_BPM_SIGNAL_END` |
| `enum audio_bpm_action` | – | `AUDIO_BPM_ACTION_IGNORE`, `AUDIO_BPM_ACTION_BEGIN`, `AUDIO_BPM_ACTION_ESTIMATE`, `AUDIO_BPM_ACTION_REPORT_MINIMUM`, `AUDIO_BPM_ACTION_CANCEL`, `AUDIO_BPM_ACTION_FINALIZE` |
| `audio_decideBpmAction(state, signal, lengthReachesMinimum, nextState)` | current state, signal, for the end whether the session length reaches the minimum | Returns the action of the [policy table](#order-and-session-policy) and writes the next state; no other effect |

## Expected verification

In the Basis column, REQ-nn is the requirement and VT-nn the test case of the device verification
that runs the scenario.

| Scenario | Basis | Expected result |
| --- | --- | --- |
| Generated coefficient file changed by hand, or a value in P08 changed without regenerating | VT-03 | The static check fails |
| Sine tones from 10 Hz to 4 kHz through the Murmur and the BPM filter on the host | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | The gain of the single-precision routine differs from the double-precision design by at most 0.1 dB wherever the design is above −40 dB |
| Murmur equalization at low signal levels | VT-03 | Gain relative to the 40 Hz–1 kHz unity-gain band response is below 0 dB below 40 Hz, 6–8 dB at 100–200 Hz and 8–9 dB at 300 Hz |
| Raw position, reset limiter, stabilized 80 % volume, known RX block and following block both within the ceiling | VT-03 | After one silent block, both TX slots equal the preceding left RX slot with bits 7 to 0 cleared |
| Raw position, quiet and large inputs at settings above 80 % | VT-03 | Quiet samples follow the volume curve after one block. Loud peaks stay within ±85 % of full scale and gain recovers gradually. |
| BPM listening position, mute and maximum boost | VT-06 | The analysis input equals the BPM filter output at both settings. |
| Full-scale microphone tone or square wave in the Murmur position | VT-03 | Listening output stays within ±85 % of full scale. |
| Volume changes during playback | VT-03 | The volume gain ramps linearly over one block and plays after the lookahead delay. |
| Boosted 125 Hz sine | VT-03 | Relative harmonic energy from 1 to 4 kHz stays below that of hard clipping. |
| Switch from Raw to Murmur while a tone plays | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | After the lookahead delay, for 320 samples the output is `(1 − g)` · Raw + `g` · Murmur, with `g` rising by 1/320 per sample; afterwards Murmur alone |
| Switch held between two positions for 2 s while listening | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | The last filter stays; no mute and no error |
| Tone bursts repeating at 75 BPM through stage A | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | 100 envelope values per second; the envelope repeats every 80 values |
| Synthetic envelopes repeating at 35, 60, 120 and 190 BPM through stages B to D | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | Each accepted within ±1 BPM; first estimate 8 s after the first block, then one per second |
| Synthetic envelopes repeating at exactly 30 and exactly 200 BPM for a 15 s session | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | Valid, 30.0 and 200.0 BPM |
| Synthetic envelopes repeating at 202, 205, 250 and 300 BPM | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | Rejected with outside range, no BPM value |
| Synthetic envelope at 60 BPM with a second bump of 0.6 times the height 0.4 periods later | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | 60 BPM, not 120 BPM |
| Synthetic envelope at 150 BPM with S1 and S2 merged into one bump | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | 150 BPM, not 75 BPM |
| Rate stable at 70 BPM, then 3 windows dominated by a rival period | VT-06 | 70 BPM held in all 3 windows |
| Rate jumps from 70 to 110 BPM and stays | VT-06 | 110 BPM within 18 updates after the jump: 8 to fill the window with the new rate, 10 for the hold rule |
| Window with 1.5 % clipped samples | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Rejected with clipping, no BPM value |
| Window of exact zeros | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Rejected with no microphone signal, no BPM value |
| White noise for 8 s | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Rejected with weak repeat or no repeat, no BPM value |
| White noise for a whole 15 s session, 20 different noise signals | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Every session invalid, no BPM value |
| Same window on the host and on the target | VT-06 | Same decision and reason; BPM value within 0.01 BPM, strength within 0.001 |
| 15 s session with 8 accepted windows of 71.0, 71.2, 71.4, 71.6, 71.8, 72.0, 72.2 and 90.0 BPM | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | Valid, 71.7 BPM |
| 15 s session with 4 of 8 windows accepted, covering 12 s | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | Valid |
| 15 s session with 3 of 8 windows accepted, 5 rejected for weak repeat | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Invalid, weak repeat, no BPM value |
| BPM worker held back for 2 s during a 15 s session | VT-06 | Every due update is counted once: handled or analysis late; the session end still reaches the worker |
| Worker takes the update of count 800, the audio thread publishes 900 before the worker reads the record | VT-06 | The update of 900 is handled once; 800 counts as analysis late |
| Second session after a session of 20 s | VT-06 | The first update of the new session is 800; no late update and no stall report before it |
| Stop at 12 s with an update record newer than the last handled one | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | Cancelled; no stall report afterwards |
| Unweighted correlation rising to one side of a weighted peak | VT-06 | The refined period lies within ±0.5 shifts of the peak |
| Envelope window with long runs of equal values | VT-06 | No negative energy, no division by zero; correlation 0 where an overlapping part has no energy |
| Audio thread writes 50 envelope values while the worker copies a window | VT-06 | The copy equals the window of the update |
| Audio thread writes 101 envelope values while the worker copies a window | VT-06 | The window counts as analysis late; stages C and D do not run for it |
| Rubbing or open air for a whole 30 s session | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Invalid with the most frequent rejection reason, no BPM value |
| Session begin after a finalized session | VT-06 | Histogram, counts and coverage start from zero |
| Session policy function for every state, signal and length condition on the host | VT-06 | The actions and next states of the policy table |
| End one block before and one block after the minimum length | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | Cancelled; finalized |
| Window with 1.5 % clipped samples after a held rate | VT-06 | Rejected with clipping; the hold state is unchanged |
| Begin, update, minimum length reached and end pending together | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | The update is included before the outcome; one minimum-length report, then one outcome |
| Update record rewritten while the worker reads it | VT-06 | The worker reads it again and uses the new record |
| Control event queue full when the outcome is ready | VT-06 | `L2_CONTROL` reads the outcome from the slot; Busy ends |
| Longest update on the target over a 10 min session | VT-06 | At most 4 ms of processor time and at most 100 ms from signal to decision |
| Longest audio block on the target with listening peak limiting, maximum listening boost, stage A, and the clipping and silence counts | VT-02 | Within the 3 ms of [P02](parameters.md#p02) |
| BPM worker stack watermark after a 10 min session | VT-06 | At least 25 % of 2,048 B unused |
| BPM worker blocked for 3 s after Stop, before it takes the end | VT-09 | `HEART_RATE_WORKER_STALL` within 2 s of the pending end; Busy ends |
| BPM worker blocked for 3 s after it took the end, before the outcome | VT-09 | `HEART_RATE_WORKER_STALL` within 2 s; Busy ends |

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
[scipy.signal.butter](https://docs.scipy.org/doc/scipy-1.18.0/reference/generated/scipy.signal.butter.html),
accessed 28 November 2026.

[4] Robert Bristow-Johnson, *Audio EQ Cookbook*, W3C Audio Working Group Note, 8 June 2021.
[Audio EQ Cookbook](https://www.w3.org/TR/2021/NOTE-audio-eq-cookbook-20210608/),
accessed 1 December 2026.
