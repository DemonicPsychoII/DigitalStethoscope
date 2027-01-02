# B117P3-T live application

The [Zephyr application](CMakeLists.txt) targets the ESP32-S3-WROOM-1-N16R8 with the
[transverse SW2 pin map](boards/esp32s3_devkitc_procpu.overlay), Organic B shell and TPU sleeve.
The [Rev-B overlay](boards/digital_stethoscope_rev_b.overlay) belongs to a different PCB.
The [factory diagnostic](../production/diagnostics/README.md) has its own entry point,
source list and configuration. No menu or boot gesture switches between the images.

**Offline builds only.** Programming, power, charging, listening, human contact and clinical
use require separate clearance. Keep real cells, patient data and clinical endpoints out
of the fixture. See the [independent suite and fixture gates](../verification/software/README.md).

## Build from the repository root

Use the [pinned toolchain](../../Development/system/coding/tools/toolchain/toolchain.json)
and a host Python with NumPy for the live demo loops. The PowerShell launcher uses the
repository toolchain resolver on Windows. Select the image explicitly.

```powershell
./Product/firmware/build.ps1 -Target live
./Product/firmware/build.ps1 -Target timing
./Product/firmware/build.ps1 -Target diagnostics
```

The build writes `zephyr/zephyr.bin`, `zephyr/zephyr.elf`, `zephyr/zephyr.dts` and
`zephyr/.config` below the system temporary directory in `b117p3-t-live`,
`b117p3-t-timing` or `b117p3-t-diagnostics`. `-BuildDirectory` selects a separate output
directory. `-Sbom` adds the SPDX inventory. The timing variant adds aggregate counters
to the live application. The launcher prints the image SHA-256 and has no flash step.

From an initialized Zephyr workspace with NumPy in the build interpreter, the applications
also build directly. Set `repository` to this checkout and `output` to a separate directory.

```sh
west build -b esp32s3_devkitc/esp32s3/procpu -d "$output/live" "$repository/Product/firmware"
west build -b esp32s3_devkitc/esp32s3/procpu -d "$output/diagnostics" "$repository/Product/production/diagnostics"
```

## Application boundaries

- [Core](core/pilot.c) handles live input, volatile recording and replay, synthetic loops,
  the measurement session and delivery feedback. [Controls](core/controls.c) require
  a fresh positive wheel detent after a mute. USB inhibits live listening and measurement.
  Synthetic demo remains separate from FHIR delivery.
- [Board access](port/board.c) owns the power latch, panel reset and select, mirrored
  wheels, gauge and status inputs. The selector reads the passive contacts first.
  Only an all-high reading permits a brief open-drain sink on GPIO21. GPIO18 and U16 P00
  remain inputs. The driver releases GPIO21 and verifies the contacts again. The two
  mechanical orientations still need independent continuity and travel checks.
- [Audio](stream/pilot_stream.c) handles microphone input, decimation, the codec,
  muting and shutdown. [Display](display/pilot_display.c) renders the panel using the
  [Inter bitmap licence](display/Inter-LICENSE.txt). [Synthetic audio](sounds/generate_sounds.py)
  is generated in the build tree. No recording or endpoint ships as an asset.
- The [shared application sources](../../Development/system/coding/app/) supply filtering,
  BPM, FHIR, network, storage and provisioning services. The [manifest](upstream.sha256)
  pins the reused service inputs. [Preparation](port/prepare.py) creates product-specific
  radio, communication and setup-page adaptations in the build tree. The fixture uses
  `time.b117.test`, a separately provisioned test profile and an isolated staging receiver.
  A verified receipt is distinct from a local BPM preview.
- Both images use the [shared partition layout](../../Development/system/coding/app/boards/flash-layout.dtsi).
  The internal RTC slow clock leaves GPIO15/16 unused. Flash settings and the server profile
  occupy separate reserved partitions. No production test writes either partition.
