# Listening volume gain — 2 December 2026

Nico, *Listening gain above 80 % potentiometer travel*, personal communication,
T3 Code, 2 December 2026. [Discussion](t3-thread://v2/d5e44f69-2ecc-4a3e-917b-31a7b084c12b/mcp:b99ac093-1c8e-4d85-b687-6a4284d45875)

Nico requests automatic gain above 80 % to make quiet heart sounds audible. The
implementation brief sets linear attenuation through unity at 80 %, equal
decibel steps to 16× at 95 %, and a plateau to the end of travel. The plateau
allows full boost when the potentiometer stops short of its 100 % reading.
The input tracker reports crossings of the plateau threshold so a
one-percentage-point step from 94 % to 95 % can reach maximum boost. The
listening output reuses the Murmur limiter above unity to compress transients.
The BPM analysis input is the unscaled BPM filter output.


## Listening peak limiter and volume ramp

The PC reproduction on the `take-2` recording compares the static waveshaper
with a 64-sample (4 ms) lookahead envelope limiter. In the 1–4 kHz band, the
boosted Murmur heartbeat changes by +19.4 dB with the static waveshaper and
−1.7 dB with the envelope limiter. Source: Nico, *PC reproduction on take-2*,
T3 Code implementation brief, 2 December 2026. [Discussion](t3-thread://v2/d5e44f69-2ecc-4a3e-917b-31a7b084c12b/mcp:b99ac093-1c8e-4d85-b687-6a4284d45875)

The replacement sets an 85 % full-scale ceiling and a 150 ms release. Moving
the limiter after the listening volume makes it shared by every playback
path and keeps the BPM analysis feed independent. Volume changes ramp
linearly over one block to avoid gain steps.

Recorded by GPT-6.2-Sol on behalf of Nico running in T3 Code through Codex.
