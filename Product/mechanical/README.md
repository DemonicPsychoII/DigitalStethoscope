# Mechanical design

| Folder | Content |
|---|---|
| `housing/` | Fusion design of the housing around the PCB, controls and battery |
| `chestpiece-adapter/` | Fusion design of the adapter that couples the chestpiece to the microphone |
| `exports/` | Released STEP for exchange and STL or 3MF for printing, one folder per part revision |

Fusion keeps the live design in its cloud project. The repository holds the `.f3d` or `.f3z`
archive of every released revision and its exports, so a revision can be rebuilt and printed
without access to the cloud project. The housing imports the PCB STEP from
`hardware/releases/`.

The adapter matters for the sound path: its cavity volume, seal and material change the
frequency response of the chestpiece. Each adapter revision is measured with the acoustic test
in [verification](../verification/README.md) before it is used.
