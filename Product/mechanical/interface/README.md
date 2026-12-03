# Interface envelope model

The envelope model holds the numbers of
[electromechanical-interface.md](../electromechanical-interface.md) as solids, in the coordinate
system of that file.

| File | Content |
|---|---|
| [envelope_model.py](envelope_model.py) | build123d generator of the model; every position is a named constant |
| [check_envelope.py](check_envelope.py) | interference, containment, wheel protrusion, clearance, cell swelling, antenna, assembly-order and removal-path checks |
| [negative_checks.py](negative_checks.py) | puts known defects into the model and confirms that `check_envelope.py` finds each of them |
| `interface-envelope.step` | generated model (Git LFS) |

The STEP file has five groups:

| Group | Bodies |
|---|---|
| `housing` | top shell, bottom shell with the tongues that close the jack notch and the wheel slots and the adapter insert holes, battery cover, PCB and cover bosses, adapter bosses, wheel bearing collars |
| `pcb` | PCB outline with the mounting holes, the acoustic hole and the light pipe notch |
| `component` | simple bodies of the parts, inserts, screws, button cap, knob extender, light pipes, wheels, display module with its feet and lens, seal and adapter |
| `chestpiece` | chestpiece head, stem and support pad with the provisional dimensions |
| `keepout` | antenna clearance, cell swelling space, space under the PCB over the cell bay, adapter seal land |

The assembly-order check takes the steps of `ASSEMBLY_SEQUENCE` in order. It moves the parts of
each step from their final position out along their assembly path in 0.5 mm steps and reports
every overlap with a part that an earlier step placed. A reference in the assembly order that the
model does not hold fails the check.

The interference check covers every pair of bodies. Housing bodies that are printed as one piece
with a shell, such as the bosses and the bearing pins, may overlap that shell; parts that share a
tag, such as a screw and its insert, may overlap each other.

The housing and component bodies are envelopes: the Fusion design adds the snap fits, ribs,
drafts and the knurl, and stays inside them. Parts are simple boxes and cylinders, not the
makers' 3D models.

## Rebuild

build123d 0.13 on Python 3.12, in a virtual environment outside the repository:

```sh
uv venv --python 3.12 ~/venvs/build123d
uv pip install --python ~/venvs/build123d build123d
~/venvs/build123d/Scripts/python envelope_model.py      # writes interface-envelope.step
~/venvs/build123d/Scripts/python check_envelope.py      # exit code 1 if a check fails
~/venvs/build123d/Scripts/python negative_checks.py     # exit code 1 if a check misses its defect
~/venvs/build123d/Scripts/python envelope_model.py --table
```

On Linux the interpreter is `~/venvs/build123d/bin/python`.
