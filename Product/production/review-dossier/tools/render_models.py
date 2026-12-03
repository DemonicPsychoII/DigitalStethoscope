"""Render the housing parts and the assembled device to images for the review dossier.

Orthographic painter's-algorithm renderer on trimesh and matplotlib, so it runs in the
build123d environment of Product/mechanical without an OpenGL context.

    python render_models.py --mechanical <checkout>/Product/mechanical \
        --assembly-glb <checkout>/Product/production/assembly-plan/models/assembly-rev-A.glb \
        --output ../img
"""

import argparse
import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from matplotlib.collections import PolyCollection

BACKGROUND = "#0b0f10"
TEXT = "#f2f6f6"
LABEL_LINE = "#7ad8c8"

PETG_GRAY = (0.62, 0.65, 0.67)
COLOURS = {
    "HSG-T": PETG_GRAY,
    "HSG-B": (0.55, 0.58, 0.60),
    "HSG-B-SUPPORT": (0.55, 0.58, 0.60),
    "BC1": (0.50, 0.53, 0.55),
    "W1": (0.36, 0.40, 0.42),
    "W2": (0.36, 0.40, 0.42),
    "KNOB1": (0.36, 0.40, 0.42),
    "CAP1": (0.95, 0.45, 0.42),
    "LP1": (0.85, 0.92, 0.95),
    "LP2": (0.55, 0.95, 0.55),
    "AD1": (0.45, 0.48, 0.50),
    "PAD1": (0.18, 0.19, 0.20),
    "CP1": (0.78, 0.80, 0.82),
    "CP1-STEM": (0.78, 0.80, 0.82),
    "GASKET1": (0.9, 0.9, 0.85),
    "PCB": (0.10, 0.36, 0.22),
    "BT1": (0.30, 0.45, 0.75),
    "J1": (0.75, 0.75, 0.75),
    "J1-NOSE": (0.75, 0.75, 0.75),
    "J2": (0.80, 0.80, 0.82),
    "U1": (0.80, 0.80, 0.82),
}
DEFAULT_PART_COLOUR = (0.25, 0.27, 0.28)


def view_rotation(elevation_degrees, azimuth_degrees):
    """Rotation that maps model coordinates to screen x (right), y (up), depth (towards viewer)."""
    azimuth = np.radians(azimuth_degrees)
    elevation = np.radians(elevation_degrees)
    view_direction = np.array(
        [np.cos(elevation) * np.cos(azimuth), np.cos(elevation) * np.sin(azimuth), np.sin(elevation)]
    )
    world_up = np.array([0.0, 0.0, 1.0])
    if abs(np.dot(view_direction, world_up)) > 0.999:
        world_up = np.array([-np.cos(azimuth), -np.sin(azimuth), 0.0])
    screen_right = np.cross(world_up, view_direction)
    screen_right /= np.linalg.norm(screen_right)
    screen_up = np.cross(view_direction, screen_right)
    return np.vstack([screen_right, screen_up, view_direction])


def subdivided(mesh, maximum_edge):
    """Split long triangles so that sorting by centroid depth occludes correctly."""
    vertices, faces = trimesh.remesh.subdivide_to_size(mesh.vertices, mesh.faces, max_edge=maximum_edge, max_iter=12)
    return trimesh.Trimesh(vertices, faces, process=False)


def render(meshes, path, elevation, azimuth, width_inches=12.0, labels=(), margin=(0.04, 0.04), transparent=False,
           maximum_edge=2.0):
    """meshes: list of (trimesh.Trimesh, rgb). labels: list of (xyz, text, (dx, dy) offset in extent fractions)."""
    meshes = [(subdivided(mesh, maximum_edge), rgb) for mesh, rgb in meshes]
    rotation = view_rotation(elevation, azimuth)
    light_directions = [np.array([0.35, 0.55, 0.75]), np.array([-0.5, 0.2, 0.4])]
    light_directions = [direction / np.linalg.norm(direction) for direction in light_directions]
    polygons, colours, depths = [], [], []
    for mesh, rgb in meshes:
        vertices = mesh.vertices @ rotation.T
        triangles = vertices[mesh.faces]
        normals = mesh.face_normals @ rotation.T
        visible = normals[:, 2] > 1e-6
        triangles = triangles[visible]
        normals = normals[visible]
        intensity = 0.32 + sum(0.55 * np.clip(normals @ light, 0, None) for light in light_directions)
        intensity = np.clip(intensity, 0, 1.15)
        face_colours = np.clip(np.outer(intensity, rgb), 0, 1)
        polygons.append(triangles[:, :, :2])
        colours.append(face_colours)
        depths.append(triangles[:, :, 2].mean(axis=1))
    polygons = np.concatenate(polygons)
    colours = np.concatenate(colours)
    depths = np.concatenate(depths)
    order = np.argsort(depths)
    polygons, colours = polygons[order], colours[order]

    minimum = polygons.reshape(-1, 2).min(axis=0)
    maximum = polygons.reshape(-1, 2).max(axis=0)
    extent = maximum - minimum
    label_extent = extent.copy()
    minimum -= extent * np.asarray(margin)
    maximum += extent * np.asarray(margin)
    extent = maximum - minimum
    height_inches = width_inches * extent[1] / extent[0]
    figure = plt.figure(figsize=(width_inches, height_inches), dpi=150)
    axes = figure.add_axes([0, 0, 1, 1])
    axes.set_xlim(minimum[0], maximum[0])
    axes.set_ylim(minimum[1], maximum[1])
    axes.set_aspect("equal")
    axes.axis("off")
    figure.patch.set_facecolor(BACKGROUND)
    figure.patch.set_alpha(0.0 if transparent else 1.0)
    collection = PolyCollection(polygons, facecolors=colours, edgecolors=colours, linewidths=0.15, antialiased=True)
    axes.add_collection(collection)
    for point, text, offset in labels:
        screen = np.asarray(point) @ rotation.T
        target = (screen[0], screen[1])
        text_position = (target[0] + offset[0] * label_extent[0], target[1] + offset[1] * label_extent[1])
        axes.annotate(
            text,
            xy=target,
            xytext=text_position,
            color=TEXT,
            fontsize=11,
            ha="center",
            va="center",
            arrowprops=dict(arrowstyle="-|>", color=LABEL_LINE, linewidth=1.3, shrinkA=2, shrinkB=1),
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#131819", edgecolor=LABEL_LINE, linewidth=0.8),
        )
        axes.plot([target[0]], [target[1]], "o", color=LABEL_LINE, markersize=4)
    figure.savefig(path, facecolor=figure.get_facecolor(), transparent=transparent, pil_kwargs={"quality": 88})
    plt.close(figure)
    print("wrote", path)


def load_assembly(glb_path, exclude=()):
    scene = trimesh.load(glb_path)
    meshes = {}
    for node in scene.graph.nodes_geometry:
        transform, geometry_name = scene.graph[node]
        mesh = scene.geometry[geometry_name].copy()
        mesh.apply_transform(transform)
        meshes[node] = mesh
    return {name: mesh for name, mesh in meshes.items() if name not in exclude}


def coloured(meshes, names=None):
    selected = meshes if names is None else {name: meshes[name] for name in names if name in meshes}
    return [(mesh, COLOURS.get(name, DEFAULT_PART_COLOUR)) for name, mesh in selected.items()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mechanical", required=True, type=pathlib.Path)
    parser.add_argument("--assembly-glb", required=True, type=pathlib.Path)
    parser.add_argument("--output", required=True, type=pathlib.Path)
    arguments = parser.parse_args()
    output = arguments.output
    output.mkdir(parents=True, exist_ok=True)

    assembly = load_assembly(arguments.assembly_glb)
    outside = ["HSG-T", "HSG-B", "BC1", "W1", "W2", "KNOB1", "CAP1", "LP1", "LP2", "AD1", "PAD1", "CP1", "CP1-STEM", "J1-NOSE", "J2"]
    render(coloured(assembly, outside), output / "device-hero.webp", elevation=28, azimuth=-130, width_inches=12)
    render(coloured(assembly, outside), output / "device-front-left.webp", elevation=22, azimuth=-35, width_inches=10)

    # Controls: top view and rear view with labels at the interface positions (section 6).
    top_labels = [
        ((80.0, 0.0, 27.6), "Start/Stop + red ring\nSW1 · GPIO3 / GPIO17", (0.0, 0.95)),
        ((84.0, 22.8, 20.0), "Left volume wheel W1/E1\nGPIO7 A · GPIO39 B", (0.36, 0.62)),
        ((84.0, -22.8, 20.0), "Right volume wheel W2/E2\nGPIO1 A · GPIO2 B", (0.36, -0.62)),
        ((52.0, 0.0, 27.8), "Filter knob R · M · B (rear to front)\nSW2 · GPIO18 / 21 / 38", (-0.16, 0.95)),
        ((64.0, 0.0, 27.0), "RGB status light D1/LP1\nGPIO48 R · 47 G · 14 B", (-0.10, -0.95)),
        ((103.0, 0.0, 27.0), "Thumb rest over\nthe chestpiece", (0.30, 0.0)),
    ]
    render(coloured(assembly, ["HSG-T", "W1", "W2", "KNOB1", "CAP1", "LP1", "CP1"]), output / "controls-top.webp",
           elevation=90, azimuth=-90, width_inches=12, labels=top_labels, margin=(0.24, 0.75))
    rear_labels = [
        ((0.0, 5.5, 17.3), "USB-C J2\ncharge · flash · console\nGPIO19 / 20", (-0.75, 0.75)),
        ((0.0, -11.0, 18.1), "3.5 mm jack J1\nheadphone / aux out\ndetect GPIO11", (0.75, 0.75)),
        ((-0.8, -3.0, 15.9), "Charge light D2/LP2\ngreen while charging", (0.0, -0.75)),
    ]
    render(coloured(assembly, ["HSG-T", "HSG-B", "BC1", "LP2", "J1-NOSE", "J2", "W1", "W2", "CAP1", "KNOB1"]),
           output / "controls-rear.webp", elevation=8, azimuth=180, width_inches=10, labels=rear_labels, margin=(0.75, 0.75))

    # Inside view: top shell removed.
    inside = [name for name in assembly if name not in ("HSG-T", "LP1", "CAP1", "KNOB1", "CP1", "CP1-STEM", "PAD1")]
    render(coloured(assembly, inside), output / "device-inside.webp", elevation=40, azimuth=-130, width_inches=12)

    # Printed parts, one image each, from the STL exports in print orientation.
    exports = next(path for path in (arguments.mechanical / "exports/rev-B", arguments.mechanical / "exports/rev-A") if path.is_dir())
    manifest = json.loads((exports / "manifest.json").read_text())
    for part in manifest["parts"]:
        if not part.get("stl"):
            continue
        mesh = trimesh.load(exports / part["stl"])
        reference = part["reference"]
        render([(mesh, COLOURS.get(reference, PETG_GRAY))], output / f"part-{reference}.webp",
               elevation=35, azimuth=-60, width_inches=5)


if __name__ == "__main__":
    main()
