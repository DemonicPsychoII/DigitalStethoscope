# Murmur listening filter without equalization — 3 December 2026

Nico, *Murmur listening filter as a plain band*, personal communication, T3 Code,
3 December 2026. [Discussion](t3-thread://v2/d5e44f69-2ecc-4a3e-917b-31a7b084c12b/043ba9ae-172d-4513-b9e0-69e14c45dad6)

## Decision

The Murmur listening filter is a 2nd-order Butterworth high-pass at 40 Hz followed by a
2nd-order Butterworth low-pass at 1 kHz, like the BPM filter with its wider band. It has no
make-up gain and no peaking sections. This replaces the Murmur filter values of the
[Murmur equalization parameters, 1 December 2026](mvp-decisions-2026-11-30.md#murmur-equalization-parameters-1-december-2026):
the 62 Hz high-pass, the 4 dB make-up gain and the peaks at 125 Hz and 300 Hz.

## Reasons

- **Observation:** at high listening gain, the Murmur position sounds noisier than Raw, while
  the BPM position, which has no equalization, sounds fine at the same gain. Source: Nico,
  listening on the device, personal communication, 3 December 2026; no recording.
- **The equalization raised the noise band:** the response of the generated Murmur coefficients
  (`scipy.signal.sosfreqz` over the four sections of `filter_coefficients.c` at commit
  `c5afe3e6`) was +6.2 dB at 100 Hz, +7.6 dB from 125 to 200 Hz, +8.4 dB at 300 Hz and +5.8 dB at
  500 Hz relative to Raw. Background noise in 100 Hz–1 kHz gained the same amount as the murmurs
  there.
- **The make-up gain is a flat factor:** it raises murmurs and noise by the same 4 dB, so it
  changes the loudness and not the ratio between them. The listening volume, with its boost to
  16× from [2 December](mvp-decisions-2026-12-02.md), already sets the loudness of every path.
- **The limiter adds to it at high gain:** the shared limiter scales the output by the ceiling
  over the loudest peak. The equalized Murmur path took up to 8.7 dB off below 40 Hz, where the
  loudest parts of the heart sounds lie, so the limiter reduced the gain less often and the noise
  received more of the boost. This follows from the limiter design; it was not measured.

## Consequences

- The vent loss of the [exciter sweep re-check, 30 November 2026](../testing/hardware/acoustic-chain/exciter-sweep-recheck-2026-11-30.md#vent-loss-per-third-octave-band-equalizer-input)
  is no longer compensated in the filter. The listening volume covers the level.
- Murmur and BPM share the same 40 Hz high-pass; no band filter raises any band above Raw.
- Whether a cut in a narrower band improves murmurs against the background noise needs a
  recording of the noise spectrum between beats; that is not part of this decision.
