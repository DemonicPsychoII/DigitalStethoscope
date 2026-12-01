# Interface envelope model

The envelope model holds the numbers of
[electromechanical-interface.md](../electromechanical-interface.md) as solids, in the coordinate
system of that file.

| File | Content |
|---|---|
| [envelope_model.py](envelope_model.py) | build123d generator of the model; every position is a named constant |
| [check_envelope.py](check_envelope.py) | interference, containment, wheel protrusion, clearance, antenna and removal-path checks |
| `interface-envelope.step` | generated model (Git LFS) |

The STEP file has five groups:

| Group | Bodies |
|---|---|
| `housing` | top shell, bottom shell, battery cover, PCB and cover bosses, adapter bosses, wheel bearing pins |
| `pcb` | PCB outline with the mounting holes, the acoustic hole and the light pipe notch |
| `component` | simple bodies of the parts, inserts, screws, button cap, knob extender, light pipes, wheels, seal and adapter |
| `chestpiece` | chestpiece head, stem and support pad with the provisional dimensions |
| `keepout` | antenna clearance, cell swelling space, adapter seal land |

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
~/venvs/build123d/Scripts/python envelope_model.py --table
```

On Linux the interpreter is `~/venvs/build123d/bin/python`.
