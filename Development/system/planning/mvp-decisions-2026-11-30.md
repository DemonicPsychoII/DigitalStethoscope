# Equalizer for damped bands, mechanics deferred, median BPM — 30 November 2026

Nico and his thesis supervisor decided these points in their meeting on 30 November 2026
(transcript `Zeuke-301126`, summarised by a model and checked by Nico item by item). These are
project decisions. The measurements behind them were made with a borrowed exciter and have no dated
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
