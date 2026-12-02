"""Fit check for parts that go together: overlap, and free play along each axis."""
from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np

from ._core import to_mesh

AXES = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0),
        "+Z": (0, 0, 1), "-Z": (0, 0, -1)}
# Meshes approximate curved faces, so two parts in exact contact overlap by slivers.
NOISE_MM3 = 0.05


def _manifold(obj: Any):
    import manifold3d
    mesh = to_mesh(obj, tolerance=0.005, angular_tolerance=0.1)
    if not mesh.is_watertight:
        raise ValueError("fit() needs closed solids; this part is not watertight")
    return manifold3d.Manifold(manifold3d.Mesh(
        vert_properties=np.asarray(mesh.vertices, dtype=np.float32),
        tri_verts=np.asarray(mesh.faces, dtype=np.uint32))), mesh.bounds


def _overlap(a, b, shift=(0.0, 0.0, 0.0)) -> float:
    moved = b.translate(list(shift)) if any(shift) else b
    return float((a ^ moved).volume())


def _play(a, b, direction, limit: float, step: float) -> float:
    """How far b can move along `direction` before it digs into a (capped at `limit`)."""
    d = np.array(direction, dtype=float)
    if _overlap(a, b, tuple(d * limit)) <= NOISE_MM3:
        return limit
    lo, hi = 0.0, limit
    while hi - lo > step:
        mid = (lo + hi) / 2
        if _overlap(a, b, tuple(d * mid)) <= NOISE_MM3:
            lo = mid
        else:
            hi = mid
    return round(lo, 2)


def fit(
    parts: dict[str, Any],
    expect: dict[tuple[str, str], float | dict[str, float]] | None = None,
    tolerance: float = 0.06,
    limit: float = 2.0,
) -> dict[str, Any]:
    """Quick fit check of an assembly: collisions, and play between parts that are close.

    `parts` is {name: shape}, each placed where it sits in the assembly. Every
    pair is checked for collision; every pair within `limit` mm, or named in
    `expect`, gets its play measured along +X, -X, +Y, -Y, +Z, -Z.
    `expect={("body", "lid"): 0.2}` states the intended play (see
    Assembly.play). It is shorthand for Assembly(parts).no_collision() plus
    .play() per pair; use Assembly directly for distances, keep-outs and motion.
    """
    from ._assembly import Assembly

    asm = Assembly(parts)
    if len(asm.parts) < 2:
        raise ValueError("fit() needs at least two named parts")
    expect = {tuple(k): v for k, v in (expect or {}).items()}
    for pair in expect:
        asm._need(*pair)
    plays: dict[str, Any] = {}
    engaged = False
    for first, second in combinations(asm.parts, 2):
        wanted = expect.get((first, second), expect.get((second, first)))
        if not asm._near(first, second, limit) and wanted is None:
            continue
        engaged = True
        plays[f"{first}/{second}"] = asm.play(first, second, wanted, tolerance, limit)
    if not engaged:
        print(f"[fit] no two parts are within {limit} mm of each other: are they in their assembled positions?")
    return {"play": plays}
