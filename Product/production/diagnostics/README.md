# B117P3-T factory diagnostic

This image exercises the offline controls and display on the Organic B + TPU assembly.
It cannot run the live application. The [source list](CMakeLists.txt) links the board
adapter and encoder decoder only. [Configuration](prj.conf) excludes networking, settings,
shell and I²S. [Startup](main.c) asserts DAC reset and drives all six audio outputs low.

**Build only until separate bench clearance.** No programming, power, real cell, charging,
human contact or listening is authorized by this procedure. The [fixture record](../../verification/software/Bench-checks.csv)
requires external evidence for every physical row, including those supported by the diagnostic.

```powershell
./Product/firmware/build.ps1 -Target diagnostics
```

## Observations for an authorized simulator fixture

The [bring-up sequence](../../verification/software/README.md#physical-gates) governs
fixture preparation and ordering. The J5 UART is 115200 baud. J5.1 is sense only.
The diagnostic emits `B117D START`, periodic `INPUT`, final `COUNTS` and `END` records.
Retain the complete UART capture with the unit record. A missing end, reset or truncated
capture leaves the run inconclusive. The power latch releases on exit. USB can sustain VSYS.

| Observation | Expected fixture evidence |
|---|---|
| Panel and SW1 | Red, green and blue bars at 20% PWM duty. D9 follows stable key states. D2 stays dark. Release SW1 before the seven-second cancellation. A fresh press ends collection. |
| Separate E1 and E2 wheels | Compare each direction to a known number of physical detents on each wheel, then move both together. Compare `leftUp`, `leftDown`, `rightUp` and `rightDown` to the fixture counts. Missed, reversed or duplicate detents fail F02. |
| SW2 | With the ports down, sweep left, centre, right and back. Hold each long enough for an `INPUT` line. `filter` is 0 Raw, 1 Murmur, 2 BPM, or −1 invalid. `filters=7` covers all stable stops. `gaps` counts invalid samples including movement. A continuous invalid second aborts. Check both poles independently without power. |
| J1, power and gauge | Exercise jack absent and dummy-load plug seated. `jackStates=3` and `keyStates=3` each require both stable states. `port` is the low six bits of U16 in hex, in [signal map](../../verification/software/Signals.csv) order. Compare U4 millivolts and charge estimate with the fixture. `gauge=0` means unavailable, including USB-only operation. Ignore numerical placeholders then. |
| Shutdown | Charge or fault indications on USB, a low battery warning without USB, and bus or display errors stop collection. Hardware cutoff and absolute stop limits remain independent of this software. |

The observation window lasts at most 60 seconds under normal scheduling. `END result=0 FIXTURE_REQUIRED`
means the required inputs were observed. It does not evaluate direction against the physical jig,
audio, radio, electrical limits or safety. `-ENODATA` means missing coverage. Other negative values
indicate an error or cancellation. A partial run never clears a unit. The live and timing
images provide the separate active audio, communication and power-transition exercises.
