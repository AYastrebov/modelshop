"""Shaded previews (pyvista, off-screen) and 2D cross-sections (matplotlib)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np

from ._core import PREVIEWS, _event, named, to_mesh

# Camera position as a direction from the model centre, and the view's "up".
VIEWS: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
    "iso":    ((-1.0, -1.25, 0.85), (0, 0, 1)),
    "iso2":   ((1.0, 1.25, 0.85), (0, 0, 1)),
    "below":  ((-1.0, -1.25, -0.85), (0, 0, 1)),
    "front":  ((0, -1, 0), (0, 0, 1)),
    "back":   ((0, 1, 0), (0, 0, 1)),
    "right":  ((1, 0, 0), (0, 0, 1)),
    "left":   ((-1, 0, 0), (0, 0, 1)),
    "top":    ((0, 0, 1), (0, 1, 0)),
    "bottom": ((0, 0, -1), (0, -1, 0)),
}
PALETTE = ["#d9dde3", "#ff7800", "#4a90d9", "#57b36a", "#c061cb", "#e5a50a", "#99c1f1", "#f66151"]
AXES = {"X": 0, "Y": 1, "Z": 2}


def _plane(spec: tuple[str, float] | str | None, bounds: np.ndarray):
    """('X', 12.0) -> (normal, origin). A bare axis letter cuts through the middle."""
    if spec is None:
        return None
    axis, offset = (spec, None) if isinstance(spec, str) else spec
    index = AXES[axis.upper()]
    centre = bounds.mean(axis=0)
    origin = centre.copy()
    if offset is not None:
        origin[index] = offset
    normal = np.zeros(3)
    normal[index] = 1.0
    return normal, origin


def render(
    objs: Any,
    name: str = "preview",
    views: Sequence[str] = ("iso", "front", "right", "top"),
    colors: dict[str, str] | Sequence[str] | None = None,
    cut: tuple[str, float] | str | None = None,
    size: tuple[int, int] = (760, 600),
    edges: bool = True,
    opacity: dict[str, float] | None = None,
    title: str | None = None,
) -> Path:
    """Render one or more parts to out/previews/<name>.png as a grid of views.

    `objs` is a shape/mesh, a list, or {name: shape}. Views: iso, iso2, below,
    front, back, right, left, top, bottom (orthographic except the iso ones).
    `cut=("Y", 0)` removes everything on the +Y side of that plane so the inside
    is visible; cut faces show red. `colors` maps part names to hex colours.
    """
    import pyvista as pv

    parts = {k: to_mesh(v) for k, v in named(objs).items()}
    unknown = [v for v in views if v not in VIEWS]
    if unknown:
        raise ValueError(f"unknown views {unknown}; choose from {sorted(VIEWS)}")
    if isinstance(colors, (list, tuple)):
        colors = dict(zip(parts, colors))
    colors = colors or {}
    opacity = opacity or {}

    all_bounds = np.array([m.bounds for m in parts.values()])
    bounds = np.array([all_bounds[:, 0].min(axis=0), all_bounds[:, 1].max(axis=0)])
    plane = _plane(cut, bounds)

    cols = min(len(views), 2)
    rows = int(np.ceil(len(views) / cols))
    plotter = pv.Plotter(off_screen=True, shape=(rows, cols),
                         window_size=(size[0] * cols, size[1] * rows), border=False)
    plotter.set_background("white")

    polys = {}
    for part_name, mesh in parts.items():
        poly = pv.wrap(mesh)
        if plane is not None:
            poly = poly.clip(normal=tuple(plane[0]), origin=tuple(plane[1]))
        polys[part_name] = poly
    shown = [p for p in polys.values() if p.n_points]
    if not shown:
        raise ValueError("nothing left to render (the cut removed every part)")

    for i, view in enumerate(views):
        plotter.subplot(i // cols, i % cols)
        for j, (part_name, poly) in enumerate(polys.items()):
            if not poly.n_points:
                continue
            color = colors.get(part_name, PALETTE[j % len(PALETTE)])
            plotter.add_mesh(
                poly, color=color, smooth_shading=False, specular=0.15, ambient=0.25,
                opacity=opacity.get(part_name, 1.0),
                backface_params={"color": "#c0392b"} if plane is not None else None,
            )
            if edges:
                lines = poly.extract_feature_edges(
                    feature_angle=28, boundary_edges=True, non_manifold_edges=False,
                    manifold_edges=False)
                if lines.n_points:
                    plotter.add_mesh(lines, color="#20242a", line_width=1.4)
        direction, up = VIEWS[view]
        centre = bounds.mean(axis=0)
        reach = float(np.linalg.norm(bounds[1] - bounds[0])) or 1.0
        direction = np.array(direction, dtype=float)
        direction /= np.linalg.norm(direction)
        if plane is not None and view.startswith(("iso", "below")):
            # look at the cut face, not at the back of the half that is left
            axis_index = int(np.argmax(plane[0]))
            direction[axis_index] = abs(direction[axis_index])
        plotter.camera_position = [tuple(centre + direction * reach * 3), tuple(centre), up]
        if not view.startswith(("iso", "below")):
            plotter.enable_parallel_projection()
        plotter.reset_camera()
        plotter.camera.zoom(1.15)
        plotter.add_text(view, position="upper_left", font_size=11, color="#444444")
        plotter.add_axes(line_width=2, labels_off=False, viewport=(0.82, 0.0, 1.0, 0.18))

    dims = bounds[1] - bounds[0]
    caption = title or name
    caption += f"   {dims[0]:.1f} x {dims[1]:.1f} x {dims[2]:.1f} mm"
    if plane is not None:
        axis = "XYZ"[int(np.argmax(plane[0]))]
        caption += f"   cut {axis}={plane[1][int(np.argmax(plane[0]))]:.1f}"
    plotter.subplot(0, 0)
    plotter.add_text(caption, position="lower_left", font_size=10, color="#222222")

    PREVIEWS.mkdir(parents=True, exist_ok=True)
    path = PREVIEWS / f"{name}.png"
    plotter.screenshot(str(path))
    plotter.close()
    _event("image", path=str(path), caption=caption)
    print(f"[render] {path}")
    return path


def _loops(mesh, normal: np.ndarray, origin: np.ndarray, keep: tuple[int, int]) -> list[np.ndarray]:
    path = mesh.section(plane_normal=normal, plane_origin=origin)
    if path is None:
        return []
    return [np.asarray(loop)[:, keep] for loop in path.discrete if len(loop) >= 3]


def section(
    objs: Any,
    name: str = "section",
    axis: str = "Y",
    offset: float | None = None,
    colors: dict[str, str] | None = None,
    dims: bool = True,
    grid: float | None = None,
) -> Path:
    """Draw the cross-section through one or more parts to out/previews/<name>.png.

    The cutting plane is perpendicular to `axis` at `offset` (default: the middle
    of the parts). The drawing is to scale with a millimetre grid, so wall
    thicknesses and clearances can be read off it. Returns the image path.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.path import Path as MplPath
    from matplotlib.patches import PathPatch

    parts = {k: to_mesh(v) for k, v in named(objs).items()}
    index = AXES[axis.upper()]
    keep = tuple(i for i in range(3) if i != index)
    all_bounds = np.array([m.bounds for m in parts.values()])
    bounds = np.array([all_bounds[:, 0].min(axis=0), all_bounds[:, 1].max(axis=0)])
    normal, origin = _plane((axis, offset) if offset is not None else axis, bounds)
    colors = colors or {}

    span = (bounds[1] - bounds[0])[list(keep)]
    scale = 11.0 / max(span.max(), 1e-6)
    fig, ax = plt.subplots(figsize=(max(span[0] * scale, 4) + 1.2, max(span[1] * scale, 3) + 1.0))
    drawn = False
    for j, (part_name, mesh) in enumerate(parts.items()):
        loops = _loops(mesh, normal, origin, keep)
        if not loops:
            continue
        drawn = True
        verts, codes = [], []
        for loop in loops:
            verts.extend(loop.tolist())
            codes.extend([MplPath.MOVETO] + [MplPath.LINETO] * (len(loop) - 2) + [MplPath.CLOSEPOLY])
        color = colors.get(part_name, PALETTE[(j + 1) % len(PALETTE)])
        patch = PathPatch(MplPath(verts, codes), facecolor=color, edgecolor="#20242a",
                          linewidth=0.9, alpha=0.85, label=part_name)
        patch.get_path().should_simplify = False
        ax.add_patch(patch)
    if not drawn:
        plt.close(fig)
        raise ValueError(
            f"the plane {axis.upper()}={origin[index]:.2f} does not cut any part "
            f"(parts span {bounds[0][index]:.2f}..{bounds[1][index]:.2f} on {axis.upper()})")

    lo, hi = bounds[0][list(keep)], bounds[1][list(keep)]
    pad = 0.06 * span.max()
    ax.set_xlim(lo[0] - pad, hi[0] + pad)
    ax.set_ylim(lo[1] - pad, hi[1] + pad)
    ax.set_aspect("equal")
    labels = "XYZ"
    ax.set_xlabel(f"{labels[keep[0]]} (mm)")
    ax.set_ylabel(f"{labels[keep[1]]} (mm)")
    if grid is None:
        grid = next(g for g in (1, 2, 5, 10, 20, 50, 100, 200) if span.max() / g <= 30)
    ax.xaxis.set_major_locator(plt.MultipleLocator(grid))
    ax.yaxis.set_major_locator(plt.MultipleLocator(grid))
    ax.grid(True, color="#bbbbbb", linewidth=0.4)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=7)
    caption = f"{name}: section at {axis.upper()}={origin[index]:.2f} mm, grid {grid} mm"
    if dims:
        caption += f", extent {span[0]:.1f} x {span[1]:.1f} mm"
    ax.set_title(caption, fontsize=9)
    if len(parts) > 1:
        ax.legend(fontsize=7, loc="upper right")

    PREVIEWS.mkdir(parents=True, exist_ok=True)
    path = PREVIEWS / f"{name}.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    _event("image", path=str(path), caption=caption)
    print(f"[section] {path}")
    return path
