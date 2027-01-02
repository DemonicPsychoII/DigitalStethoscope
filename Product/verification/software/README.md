# B117P3-T independent verification

**Offline only.** No software result authorizes programming, power, charging, listening,
human contact or clinical use. The fixture record covers one physical unit per file.
A missing or unresolved measurement stays pending or inconclusive. The factory image
cannot issue a unit verdict.

## Software checks

From the repository root, use Python 3.10 or newer with NumPy and a host C compiler.
`--cc` accepts the executable name or absolute path for GCC, Clang or Zig.
On Windows use Zig 0.14.1. The host command needs no Zephyr installation,
manufacturing archive, target connection or network.

```powershell
python -B Product/verification/software/run.py --cc zig --report "$env:TEMP/b117p3-t-suite.json"
```

The [runner](run.py) builds disposable host programs and generates synthetic inputs
under the system temporary directory. It exits zero when all software stages pass.
The JSON report lists the 48 physical rows separately as pending.

| Stage | Independent observations |
|---|---|
| Manufacturing | [Order comparison tests](manufacturing/README.md) for the B117P3-T Gerber, BOM and placement audit. The separate incoming-file check requires the actual supplier inputs. |
| Records | [Record tests](test_bench.py) reject changed criteria, missing cases, altered evidence and mixed units. |
| Host | [Portable C harness](checks/run_host.py) with simulated GPIO, buses, display, time and random input. Includes the [behavior suite](independent/pilot_behavior.c), key and volume controls, session and receipt logic, mute, shutdown, factory coverage, renderer reference frames and checksums for the shared service inputs. |
| Selector | [Contact model](checks/topology.py) and [fixture](checks/switch_fixture.c) exercise both transverse orientations, independent poles, all-open and overlapping contacts, read and drive failures, debounce and safe mute. |
| Stream | [Substitute audio devices](stream/tests/run.py) exercise startup, pacing, mute, competing shutdowns, bus failures and the microphone filter response. |
| Synthesis and audio | Three synthetic loops match the reference PCM hashes. [Signal checks](sounds/check_audio.py) inspect levels, frequency bands, loop boundaries, dropout, quiet and interference vectors. |
| Transitions | [Worker tests](checks/transitions.py) exercise restart, recording, cancellation and USB interruption with simulated time. |

On Linux, add `--sanitize` with GCC or Clang to run the host, stream and transition checks
under AddressSanitizer and UndefinedBehaviorSanitizer. The host checks exercise shutdown
during a muted codec start, after offline Wi-Fi initialization and during worker timeouts.

The tests use the product C sources with host substitutes. They establish no assembled
contact, clock, analog, scheduling, wireless or clinical behavior.

## Built image checks

After a [target build](../../firmware/README.md), use the [pinned toolchain](../../../Development/system/coding/tools/toolchain/toolchain.json)
interpreter with esptool, pyelftools and PyYAML. Each command checks one named image without executing it.
The optional `--output` argument records the image and ELF hashes, configuration and
resolved wiring in JSON.

```powershell
. ./Development/system/coding/tools/firmware-common.ps1
$python = Join-Path $FwWorkspace '.venv/Scripts/python.exe'
foreach ($target in 'live','timing','diagnostics') {
    & $python -B Product/verification/software/check_image.py $target "$env:TEMP/b117p3-t-$target"
    if ($LASTEXITCODE -ne 0) { throw "Image check failed for $target" }
}
```

[Image checks](check_image.py) compare the resolved device tree with the [B117P3-T signal
map](Signals.csv), internal slow clock, N16R8 configuration and reserved partitions.
The loader checksum covers the RAM payloads. The verifier also reconstructs the
complete image from the Xtensa ELF in memory and compares every byte, including
the chip revision fields, segment headers, padding and mapped flash contents.
The hashes identify these files. They cannot establish who built the firmware.
Live images require the audio, BPM and FHIR symbols and embedded loops. Only the timing build
carries the instrumentation. Diagnostics require the muted image identity and exclude
live audio, network, shell and settings support.

With all three builds available, run the [independent image tests](independent/test_image_boundaries.py)
and [boot metadata tests](test_boot_metadata.py) using the same interpreter. They
exercise clean builds and altered copies in temporary directories, including swapped
executables, incorrect target names, forbidden diagnostic features and bit errors.

```powershell
& $python -B Product/verification/software/independent/test_image_boundaries.py `
    "$env:TEMP/b117p3-t-live" "$env:TEMP/b117p3-t-timing" "$env:TEMP/b117p3-t-diagnostics"
if ($LASTEXITCODE -ne 0) { throw 'Image boundary tests failed' }
foreach ($target in 'live','timing','diagnostics') {
    & $python -B Product/verification/software/test_boot_metadata.py $target "$env:TEMP/b117p3-t-$target"
    if ($LASTEXITCODE -ne 0) { throw "Boot metadata tests failed for $target" }
}
```

## Physical gates

The [48-row record](Bench-checks.csv) follows the B117P3-T Electronics bring-up sequence.
Use the matching manufacturing packet, probe map, trace profiles and calibrated equipment
for any separately authorized fixture work. Keep both integration and spare units identified
individually. Never infer a pass from simulation, elapsed time or the absence of an error.
Disconnect immediately on unexplained heat, current limiting, back-power, charge indication,
reset loops or a positive current into the simulator. Keep SW3 OFF outside the specific
inhibit check. Never probe R3/ILIM while powered.

| Rows | Evidence source |
|---|---|
| A01–A05 | Supplier identity, counts and placement, actual feeder lots including R3/R43/R44 at 200 kΩ, process records, X-rays, ground joints, antenna and open microphone bore. |
| B01–B07 | Unpowered inspection, mounts, encoder gauges and shaft clearances, all JP links, SW3, shorts and lead polarity. Verify J1 dummy loads, J2 both orientations, J3 protection, J4 every wire, J5 sense-only and J6 thermistor response. Check a loose SW2 on both poles and full cap travel in the TPU sleeve. |
| C01–C05 | Separate protected sources, unprogrammed rails and straps before programming review. Use only a current-limited bidirectional simulator with independent trips, J6 and two separate non-inductive 32 Ω loads rated at least 0.25 W each. J3 remains disconnected for USB programming. The startup gesture applies to the live image. |
| D01–D09 | Scope and signed meter traces of rails, straps, latch, both supply paths, cutoff and recovery. Verify gauge behavior and controlled shutdown under load using the live image. |
| E01–E05 | Both attach orders on the guarded source-and-sink simulator, signed current and CE, status truth table and live interlocks. No real-cell charge test. |
| F01–F04 | [Factory observations](../../production/diagnostics/README.md) plus independent I²C/SPI timing, button, both wheels, selector, indicator and optical checks. U7 and concurrent traffic require the live or timing image. |
| G01–G06 | Dummy loads and calibrated audio equipment, jack transitions, residual output, U7 sequence, U10/U15 and DAC clocks, coupler response, noise and leakage. Missing approved exposure limits leave the row inconclusive. |
| H01–H04 | Live and timing builds with synthetic and independently known sources, quiet input, USB and power changes, Wi-Fi reconnect and verified de-identified receipt at an isolated FHIR staging service. No clinical endpoint. |
| I01–I03 | Independent enclosure, inert fit, thermal, pack, exposure, material and intended-use reviews. No automated clearance. |

For the quoted +90° placement, SW2 land pairs 1↔3, 2↔3 and 4↔3 select Raw, Murmur
and BPM respectively. A half-turn changes the outer pairs to 1↔2 and 4↔2. The paired
rows can hide an open joint. Check the loose switch and physical travel independently.
A short to the centre signal can mimic a rotated contact.

## Review a per-unit record

Copy `Bench-checks.csv` out of the checkout. Preserve the headers, rows and first seven
columns exactly. Use `PASS`, `FAIL`, `INCONCLUSIVE` or `PENDING` for the disposition.
An untouched `UNTESTED` row remains pending. Fill in the requested observation, units,
uncertainty, lot, station and sign-offs. From C04 through H04 include the branch and
full commit, 64-digit source and image SHA-256 digests and port. For each pass, put a
single evidence file beside the record and enter its basename, one space and its
64-digit SHA-256 in `Evidence file and hash`. Use an archive for multiple traces.

```powershell
python -B Product/verification/software/bench.py "$env:TEMP/unit-record.csv"
```

The [record checker](bench.py) exits 1 on failure or invalid structure, 2 while rows
are pending or inconclusive and 0 for a complete passing record. It checks attribution
and file integrity. A reviewer must still evaluate the measurements against the actual
acceptance criteria and authorized fixture conditions.
