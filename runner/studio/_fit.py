"""Fit check for parts that go together: overlap, and free play along each axis."""
from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np

from ._core import _event, named, to_mesh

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
    step: float = 0.02,
    quiet: bool = False,
) -> dict[str, Any]:
    """Check how parts sit together in their assembled positions.

    `parts` is {name: shape}, each placed where it sits in the assembly. For
    every pair whose bounding boxes come within `limit` mm, reports:

    - overlap: volume the two parts share. Anything above noise is a collision.
    - play: how far the second part can move along +X, -X, +Y, -Y, +Z, -Z
      before it collides with the first, up to `limit` mm. A seated lid has 0
      play downwards and its clearance sideways; a part with `limit` in a
      direction is free to leave that way.

    `expect` states the intended play and turns the check into a test:
    `{("body", "lid"): 0.2}` means 0.2 mm in every sideways direction that is
    not free (X and Y), `{("body", "lid"): {"+X": 0.2, "-Z": 0}}` names
    directions. A mismatch beyond `tolerance` is listed in `problems`.
    """
    shapes = named(parts)
    if len(shapes) < 2:
        raise ValueError("fit() needs at least two named parts")
    solids = {name: _manifold(obj) for name, obj in shapes.items()}
    expect = {tuple(k): v for k, v in (expect or {}).items()}
    for pair in expect:
        missing = [n for n in pair if n not in solids]
        if missing:
            raise ValueError(f"expect names unknown parts: {missing}; parts are {list(solids)}")

    pairs, problems = [], []
    for first, second in combinations(solids, 2):
        (a, a_box), (b, b_box) = solids[first], solids[second]
        gap = np.maximum(a_box[0] - b_box[1], b_box[0] - a_box[1]).max()
        wanted = expect.get((first, second), expect.get((second, first)))
        if gap > limit and wanted is None:
            continue
        overlap = round(_overlap(a, b), 2)
        entry: dict[str, Any] = {"parts": [first, second], "overlap_mm3": overlap}
        if overlap > NOISE_MM3:
            problems.append(f"{first} and {second} collide: {overlap} mm3 overlap")
        else:
            entry["play"] = {axis: _play(a, b, vector, limit, step) for axis, vector in AXES.items()}
            if wanted is not None:
                targets = wanted if isinstance(wanted, dict) else {
                    axis: wanted for axis, value in entry["play"].items()
                    if axis[1] in "XY" and value < limit}
                if not targets:
                    problems.append(f"{first}/{second}: expected {wanted} mm of play, but the parts "
                                    "are free in X and Y (not engaged)")
                for axis, target in targets.items():
                    actual = entry["play"][axis]
                    if abs(actual - target) > tolerance:
                        problems.append(f"{first}/{second}: play {axis} is {actual} mm, expected {target} mm")
        pairs.append(entry)

    result = {"pairs": pairs, "problems": problems, "limit": limit}
    _event("fit", **result)
    if not quiet:
        if not pairs:
            print(f"[fit] no two parts are within {limit} mm of each other: are they in their assembled positions?")
        for entry in pairs:
            first, second = entry["parts"]
            if "play" in entry:
                play = "  ".join(f"{axis} {'free' if value >= limit else value}"
                                 for axis, value in entry["play"].items())
                print(f"[fit] {first} <-> {second}: no collision; play of {second} (mm): {play}")
            else:
                print(f"[fit] {first} <-> {second}: COLLISION, {entry['overlap_mm3']} mm3 overlap")
        for problem in problems:
            print(f"      PROBLEM: {problem}")
    return result
