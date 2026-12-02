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

Recorded by GPT-6.2-Sol on behalf of Nico running in T3 Code through Codex.
