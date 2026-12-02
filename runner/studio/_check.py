"""Printability report for FDM parts."""
from __future__ import annotations

from typing import Any

import numpy as np

from ._core import _event, to_mesh

DENSITY = {"PLA": 1.24, "PETG": 1.27, "ABS": 1.05, "ASA": 1.07, "TPU": 1.21, "PA": 1.14, "PC": 1.20}


def _default_bed() -> tuple[float, float, float]:
    """Build volume from MODELSHOP_BED ("256x256x256"), set by the service owner."""
    import os
    import re
    try:
        x, y, z = (float(v) for v in re.split(r"[x, ]+", os.environ.get("MODELSHOP_BED", "256x256x256").strip()))
        return (x, y, z)
    except ValueError:
        return (256.0, 256.0, 256.0)


def _wall_thickness(mesh, samples: int, seed: int = 0) -> dict[str, Any] | None:
    """Sample the local thickness by casting rays inward from random surface points.

    Only hits on a face that looks back at the start point count (normals roughly
    opposed), so the reading is a wall, a pin or a web, and not the wedge behind a
    chamfer or a sharp edge.
    """
    try:
        points, face_index = mesh.sample(samples, return_index=True, seed=seed)
    except TypeError:
        points, face_index = mesh.sample(samples, return_index=True)
    normals = mesh.face_normals[face_index]
    origins = points - normals * 1e-3
    try:
        locations, ray_index, hit_faces = mesh.ray.intersects_location(
            origins, -normals, multiple_hits=False)
    except Exception:
        return None
    if len(locations) == 0:
        return None
    distances = np.linalg.norm(locations - origins[ray_index], axis=1)
    opposed = np.einsum("ij,ij->i", normals[ray_index], mesh.face_normals[hit_faces]) < -0.7
    keep = opposed & (distances > 0.02)
    if not keep.any():
        return None
    distances, where = distances[keep], points[ray_index][keep]
    thinnest = int(np.argmin(distances))
    return {
        "min": round(float(distances.min()), 2),
        "min_at": [round(float(c), 1) for c in where[thinnest]],
        "p01": round(float(np.percentile(distances, 1)), 2),
        "p05": round(float(np.percentile(distances, 5)), 2),
        "median": round(float(np.median(distances)), 2),
        "_thin": (distances, where),
    }


def _mark(mesh, points: np.ndarray, name: str) -> None:
    """Render the part see-through with the thin spots in red, so their place is obvious."""
    import pyvista as pv

    from ._core import PREVIEWS
    plotter = pv.Plotter(off_screen=True, window_size=(900, 700))
    plotter.set_background("white")
    plotter.add_mesh(pv.wrap(mesh), color="#d9dde3", opacity=0.35)
    size = max(float(np.linalg.norm(mesh.extents)) / 90.0, 0.3)
    plotter.add_mesh(pv.PolyData(points), color="#e01b24", point_size=size * 12,
                     render_points_as_spheres=True)
    plotter.add_text(f"{name}: thin spots in red", position="upper_left", font_size=11, color="#444444")
    plotter.add_axes()
    plotter.camera_position = "iso"
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    path = PREVIEWS / f"check_{name.replace('/', '_')}.png"
    plotter.screenshot(str(path))
    plotter.close()
    _event("image", path=str(path), caption=f"{name}: where the walls are under the minimum")
    print(f"        thin spots marked in {path}")


def check(
    obj: Any,
    name: str = "part",
    bed: tuple[float, float, float] | None = None,
    material: str = "PETG",
    overhang_deg: float = 45.0,
    min_wall: float = 0.8,
    thickness_samples: int = 4000,
    quiet: bool = False,
) -> dict[str, Any]:
    """Report how printable `obj` is in its current orientation. Returns a dict.

    Checks: watertightness, separate bodies, size against the build volume (MODELSHOP_BED,
    256 mm cube by default), whether it sits on Z=0, bed contact area, overhangs steeper than
    `overhang_deg` from vertical, and sampled wall thickness. `warnings` lists
    what needs attention. Thickness is a random sample, so treat it as a hint
    and confirm thin spots with section().
    """
    bed = bed or _default_bed()
    mesh = to_mesh(obj)
    lo, hi = mesh.bounds
    dims = hi - lo
    normals = mesh.face_normals
    areas = mesh.area_faces
    face_z = mesh.triangles_center[:, 2]

    on_bed = (face_z < lo[2] + 0.05) & (normals[:, 2] < -0.99)
    contact = float(areas[on_bed].sum())
    # normal.z below this = too steep; the margin keeps faces at exactly the limit (45 deg chamfers) out
    threshold = -np.sin(np.radians(overhang_deg)) - 0.02
    overhang = (normals[:, 2] < threshold) & ~on_bed
    overhang_area = float(areas[overhang].sum())

    watertight = bool(mesh.is_watertight)
    bodies = int(mesh.body_count) if watertight else len(mesh.split(only_watertight=False))
    volume = float(abs(mesh.volume)) / 1000.0 if watertight else None
    density = DENSITY.get(material.upper(), 1.25)

    result: dict[str, Any] = {
        "name": name,
        "dims": [round(float(d), 2) for d in dims],
        "z_min": round(float(lo[2]), 3),
        "watertight": watertight,
        "bodies": bodies,
        "volume_cm3": round(volume, 2) if volume is not None else None,
        "mass_g_solid": round(volume * density, 1) if volume is not None else None,
        "material": material.upper(),
        "bed_contact_mm2": round(contact, 1),
        "overhang_mm2": round(overhang_area, 1),
        "overhang_pct": round(100.0 * overhang_area / max(float(areas.sum()), 1e-9), 1),
        "wall_thickness": _wall_thickness(mesh, thickness_samples) if thickness_samples else None,
        "fits_bed": bool(np.all(np.sort(dims[:2]) <= np.sort(bed[:2])) and dims[2] <= bed[2]),
    }

    warnings: list[str] = []
    if not watertight:
        warnings.append("mesh is not watertight: slicers may fill or drop regions")
    if bodies > 1:
        warnings.append(f"{bodies} separate bodies: intended, or parts that should be fused?")
    if not result["fits_bed"]:
        warnings.append(f"does not fit the {bed[0]:.0f} x {bed[1]:.0f} x {bed[2]:.0f} mm build volume")
    if abs(lo[2]) > 0.01:
        warnings.append(f"lowest point is at Z={lo[2]:.2f}, not on the bed (Z=0)")
    if contact < 0.02 * dims[0] * dims[1] or contact < 20:
        warnings.append(f"small bed contact ({contact:.0f} mm2): consider a brim or another orientation")
    if dims[2] > 4 * max(min(dims[0], dims[1]), 1e-6) and contact < 600:
        warnings.append("tall and narrow: add a brim, or print lying down if strength allows")
    if overhang_area > 25:
        warnings.append(
            f"{overhang_area:.0f} mm2 of overhang steeper than {overhang_deg:.0f} deg: "
            "needs supports, a chamfer, or a new orientation (bridges count here too)")
    wall = result["wall_thickness"]
    thin_points = None
    if wall:
        distances, where = wall.pop("_thin")
        if wall["min"] < min_wall:
            thin_points = where[distances < min_wall]
            x, y, z = wall["min_at"]
            share = 100.0 * len(thin_points) / len(distances)
            warnings.append(
                f"thin feature: {wall['min']} mm near ({x}, {y}, {z}), under the {min_wall} mm minimum "
                f"({share:.1f}% of samples). It may not print or may snap: section() through it")
    result["warnings"] = warnings
    _event("check", **result)

    if not quiet:
        x, y, z = result["dims"]
        print(f"[check] {name}: {x} x {y} x {z} mm")
        if volume is not None:
            print(f"        volume {result['volume_cm3']} cm3, {result['mass_g_solid']} g solid {result['material']}")
        print(f"        bed contact {result['bed_contact_mm2']} mm2, overhang {result['overhang_mm2']} mm2 "
              f"({result['overhang_pct']}% of surface)")
        if wall:
            print(f"        wall thickness (sampled): min {wall['min']}, 1% {wall['p01']}, "
                  f"5% {wall['p05']}, median {wall['median']} mm")
        for warning in warnings:
            print(f"        WARNING: {warning}")
        if thin_points is not None:
            try:
                _mark(mesh, thin_points, name)
            except Exception as exc:          # the picture is a convenience, never a failure
                print(f"        (could not draw the thin spots: {exc})")
        if not warnings:
            print("        no warnings")
    return result
