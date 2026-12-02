"""Printability report for FDM parts."""
from __future__ import annotations

from typing import Any

import numpy as np

from ._core import _event, to_mesh
from ._report import record_check

CODES = {"not_watertight", "bodies", "bed_fit", "off_bed", "small_contact", "tall_narrow", "overhang", "thin"}
LOWER_IS_WORSE = {"thin", "small_contact"}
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
    accept: dict[str, Any] | None = None,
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

    found: list[tuple[str, str, float]] = []      # (code, message, measured value for a limit)
    if not watertight:
        found.append(("not_watertight", "mesh is not watertight: slicers may fill or drop regions", 0))
    if bodies > 1:
        found.append(("bodies", f"{bodies} separate bodies: intended, or parts that should be fused?", bodies))
    if not result["fits_bed"]:
        found.append(("bed_fit", f"does not fit the {bed[0]:.0f} x {bed[1]:.0f} x {bed[2]:.0f} mm build volume", 0))
    if abs(lo[2]) > 0.01:
        found.append(("off_bed", f"lowest point is at Z={lo[2]:.2f}, not on the bed (Z=0)", abs(float(lo[2]))))
    if contact < 0.02 * dims[0] * dims[1] or contact < 20:
        found.append(("small_contact",
                      f"small bed contact ({contact:.0f} mm2): consider a brim or another orientation", contact))
    if dims[2] > 4 * max(min(dims[0], dims[1]), 1e-6) and contact < 600:
        found.append(("tall_narrow", "tall and narrow: add a brim, or print lying down if strength allows", 0))
    if overhang_area > 25:
        found.append(("overhang",
                      f"{overhang_area:.0f} mm2 of overhang steeper than {overhang_deg:.0f} deg: "
                      "needs supports, a chamfer, or a new orientation (bridges count here too)", overhang_area))
    wall = result["wall_thickness"]
    thin_points = None
    if wall:
        distances, where = wall.pop("_thin")
        if wall["min"] < min_wall:
            thin_points = where[distances < min_wall]
            x, y, z = wall["min_at"]
            share = 100.0 * len(thin_points) / len(distances)
            found.append(("thin",
                          f"thin feature: {wall['min']} mm near ({x}, {y}, {z}), under the {min_wall} mm minimum "
                          f"({share:.1f}% of samples). It may not print or may snap: section() through it",
                          wall["min"]))

    # A warning can be accepted with a reason, and a limit it must stay within.
    accept = dict(accept or {})
    unknown = set(accept) - CODES
    if unknown:
        raise ValueError(f"accept has unknown warning codes {sorted(unknown)}; codes are {sorted(CODES)}")
    recorded, warnings = [], []
    for code, message, measured in found:
        entry: dict[str, Any] = {"code": code, "message": message}
        if code in accept:
            reason, limit = accept[code] if isinstance(accept[code], (tuple, list)) else (accept[code], None)
            if not str(reason).strip():
                raise ValueError(f"accept['{code}'] needs a reason")
            worse = limit is not None and (measured < limit if code in LOWER_IS_WORSE else measured > limit)
            if worse:
                message += f" [beyond the accepted limit of {limit}]"
                entry["message"] = message
            else:
                entry["accepted"] = str(reason)
        recorded.append(entry)
        warnings.append(message if "accepted" not in entry else f"accepted ({entry['accepted']}): {message}")
    stale = sorted(set(accept) - {code for code, _, _ in found})
    result["warnings"] = [e["message"] for e in recorded if "accepted" not in e]
    result["accepted"] = [e["code"] for e in recorded if "accepted" in e]
    record_check(name, recorded, stale)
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
        for entry in recorded:
            label = f"accepted ({entry['accepted']})" if "accepted" in entry else "WARNING"
            print(f"        {label} [{entry['code']}]: {entry['message']}")
        for code in stale:
            print(f"        accept['{code}'] is no longer needed: remove it")
        if thin_points is not None:
            try:
                _mark(mesh, thin_points, name)
            except Exception as exc:          # the picture is a convenience, never a failure
                print(f"        (could not draw the thin spots: {exc})")
        if not recorded:
            print("        no warnings")
    return result
