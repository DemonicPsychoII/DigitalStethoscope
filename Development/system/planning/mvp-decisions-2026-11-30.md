# Equalizer for damped bands, mechanics deferred, median BPM, REQ-06 tolerance — 30 November 2026

Nico and his thesis supervisor decided these points in their meeting on 30 November 2026
(transcript `Zeuke-301126`, summarised by a model and checked by Nico item by item). The
observations marked "summary only" and the section "Thesis and colloquium" come from a second model
summary of the same transcript and are not checked against it. These are project decisions. The measurements behind them were made with a borrowed exciter and have no dated
measurement record yet. GitHub issue
[#228](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/228) re-checks the sweep method
and adds that record.

## Observations presented

- With the vent hole closed, pressure changes (a weight on the membrane), not a raised static
  pressure, overload the MEMS microphone at 20 Hz and below; audio then drops out briefly
  (transcript 00:00:33–00:01:24).
- An open 0.8 mm vent hole reduces the overload, but costs up to 75 % amplitude between 80 and
  150 Hz against the closed hole. Towards higher frequencies the response approaches the closed
  adapter, so the hole acts as a high-pass (00:01:42–00:07:23).
- The exciter reproduces low frequencies weakly and resonates strongly at 300 Hz (00:04:45–00:05:31).
- At rest, heart sounds reach up to 20 times the resting level at 50 Hz and about 1.7 times at
  1 kHz, so limiting the listening path to about 1 kHz appeared sensible (00:26:09–00:28:06).
- S1 and S2 with similar amplitudes can halve or double the counted heart rate (00:32:58–00:34:19).
- Summary only: the low-frequency level relative to 2.5 kHz stayed open because the raw data were not
  at hand; a low level could explain the large spread of the repeated measurements
  (00:07:39–00:10:23).
- Summary only: the dip at 220 Hz appears with the headphone setup, not with the exciter. Four
  similar resonances are attributed to the assembly of microphone, stethoscope head and silicone
  tube (00:14:03–00:15:24).
- Summary only: single tones match the sweep except for a clear deviation at 10 Hz. How fast the
  sweep changes frequency and whether each amplitude value covers a whole period stayed open
  (00:16:15–00:24:53). The one-third-octave series is the standardized orientation for frequency
  spacing in audio measurements (00:25:01–00:25:19).
- Summary only: in Nico's resting recording, S1 and S2 are two peaks that differ mainly in amplitude
  and move closer together at a higher pulse (00:28:22–00:29:32).
- Summary only: for the heart rate, the correlation of the signal in the 50–150 Hz band was
  presented. For signal detection, the supervisor suggested a single frequency between 50 and 100 Hz
  away from the mains frequency (00:29:44–00:32:12).
- Summary only: Opus is used for the slides. After a calculation error was found, the supervisor
  stressed that AI results in the thesis must be checked and their use declared
  (00:36:14–00:37:21).

## Decisions

1. **An equalizer compensates the damped bands.** Damped bands, roughly 80–150 Hz, are boosted
   selectively instead of raising all frequencies equally (00:10:34–00:11:11). The filter study
   ([#178](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/178), TICKET-232) takes the
   equalizer as an input together with the other options discussed: an additional boost around
   300 Hz for quieter murmurs between 150 and 500 Hz, and a listening band limited to about 1 kHz.
   The study fixes bands, gains and coefficients; the design changes only with its result. A
   changed sound may affect acceptance by clinicians, which the listening study
   (thesis section 08-evaluation/05) addresses.
2. **Mechanical optimization is deferred.** A different vent-hole shape is not pursued for now;
   finishing the digital stethoscope comes first (00:13:16–00:13:46). GitHub issue
   [#230](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/230) keeps it as low-priority
   work.
3. **The session BPM is the median of the accepted window estimates**, not the mean, so that single
   miscounts affect the result less (00:33:47–00:34:19). Applied in
   `design/AUDIO/interfaces-and-behavior.md` § DSP and measurement design. A confidence value was
   discussed but not decided; the survey in
   [#229](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/229) feeds it.
4. **Whether a thesis deadline extension is needed is decided next week** (00:40:49, 00:44:17).
   Summary only: the written thesis is expected at the end of December or the beginning of January,
   and an extension did not seem necessary in the meeting (00:39:58–00:40:49).

## Decided after the meeting

5. **REQ-06 accepts ±5 BPM or ±10 % of the reference, whichever is greater.** Nico decided this on
   30 November 2026. The heart-rate methods survey for
   [#229](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/229), written in pull request
   [#232](https://github.com/DemonicPsychoII/DigitalStethoscope/pull/232), compares both readings;
   REQ-06 and parameter P06 did not say which of the two limits applies. The rule follows the allowed heart
   rate meter error of ANSI/AAMI EC13:2002, *Cardiac monitors, heart rate meters, and alarms*,
   Association for the Advancement of Medical Instrumentation, clause 4.2.7: ±10 % or ±5 BPM,
   whichever is greater. The clause was read in an accessible copy; the licensed standard was not
   consulted. Below 50 BPM the limit is ±5 BPM, above it ±10 %. The stricter reading, whichever is
   less, is the accuracy the M3DICINE Stethee Pro 1 states: U.S. Food and Drug Administration,
   *510(k) Premarket Notification K193631: Stethee Pro 1 and Stethee Pro Software System*
   (M3DICINE Pty Ltd.), clearance letter of 9 October 2020 with 510(k) summary dated
   19 August 2020, <https://www.accessdata.fda.gov/cdrh_docs/pdf19/K193631.pdf>, accessed
   30 November 2026, summary page 7 of 11 (PDF page 10). That reading is not adopted.
   Applied in `requirements/system-requirements.md` REQ-06 and `design/AUDIO/parameters.md` P06.

## Thesis and colloquium

Summary only, not checked against the transcript:

- The supervisor wants to read in particular the description of Nico's own work; Nico asked for
  feedback on his chains of argument (00:38:46–00:39:24).
- The colloquium could have a larger audience; 13 or 14 January are possible dates. 15 January is a
  separate opportunity to present to guests of the Hessing clinic (00:39:42–00:42:25).
- The practical part of the Creative Engineer thesis is assessed by the documented own work from
  mechanics through hardware to software, including relevant code examples in the appendix
  (00:42:38–00:43:46).

## Murmur equalization parameters, 1 December 2026

The [DigitalStethoscope exciter sweep re-check, 30 November 2026](../testing/hardware/acoustic-chain/exciter-sweep-recheck-2026-11-30.md#vent-loss-per-third-octave-band-equalizer-input)
reanalyses the 24 November 2026 captures. The measurement record lists the capture hashes
and identifies the capture firmware builds, which have no version-controlled revision. The
closed-minus-open membrane comparison gives about 4–10 dB broadband loss and 11–22 dB loss
at 100–200 Hz, including attenuation of the closed adapter resonance near 160–180 Hz. The
315 Hz band has 52–58 dB sweep SNR in the two vented membrane series, with the stimulus and
analysis window specified in that record.

The design uses 4 dB of make-up gain, the lower end of the broadband range. A 3 dB peak at
125 Hz with Q 1.2 partially recovers low-mid loss while keeping the closed-adapter resonance
damped. A 4 dB peak at 300 Hz with Q 1.0 adds emphasis over the 250–500 Hz murmur band. The
62 Hz high-pass offsets the combined gain below 40 Hz, and the 1 kHz low-pass limits the
upper listening band. The double-precision response gives about 6.3–7.6 dB of make-up at
100–200 Hz and 8.45 dB at 300 Hz relative to the 40 Hz–1 kHz response at unity gain.
The output peak limiter starts at 75 % of full scale and approaches 93.75 % to retain
headroom on large transients. The BPM filter keeps its 40–150 Hz response for analysis.
These are project design values. The response and headroom of the digital path are
host-verifiable, and the sweep SNR is specific to the exciter setup.

## Follow-ups

| Follow-up | Owner | Tracked in |
| --- | --- | --- |
| Re-check the sweep: steps, dwell per frequency, whole periods, 10 Hz deviation, third-octave spacing | Nico | [#228](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/228) |
| Survey how watches, pulse oximeters and ECG devices derive heart rate | Nico | [#229](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/229) |
| Implement the filters in C, test them on the PC, then finish the device with the filters; due this week | Nico | [#178](https://github.com/DemonicPsychoII/DigitalStethoscope/issues/178) |
| Small listening study: can users pick out heart sounds better with the device, without diagnosis | Nico | Thesis `08-evaluation/05-hoerstudie.md` |
| Send the written sections and argument chains on the own work for review | Nico | — |
| Review the sections on the own work | Supervisor | — |
| Organise the talk in front of the medical-technology students; colloquium possibly 13 or 14 January, presentation to Hessing-Klinik guests on 15 January | Supervisor | — |
| Put relevant code examples into the thesis appendix | Nico | — |
| Decide together whether a deadline extension is needed; due next week | Nico and supervisor | — |
