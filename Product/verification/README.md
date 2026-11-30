# Product verification

| Folder | Content |
|---|---|
| `bring-up/` | First power-on and peripheral checks for each PCB revision |
| `acoustics/` | Frequency response and noise of chestpiece, adapter and microphone, compared with the MVP acoustic chain |
| `power/` | Current draw, battery runtime and charging |
| `mechanics/` | Fit, drop and cleaning tests of housing and adapter |
| `emc/` | EMC pre-compliance scans before a formal test house measurement |

Each record names the hardware revision, the firmware commit and the test equipment. The
MVP's [hardware tests](../../Development/system/testing/hardware/README.md) and
[device regression](../../Development/system/testing/hardware/device_regression.py) apply to the
custom PCB as well.
