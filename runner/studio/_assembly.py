"""Claims about parts in their assembled positions.

    asm = Assembly({"body": body, "lid": lid_in_place, "tube": tube})
    asm.no_collision()
    asm.play("body", "lid", 0.2)
    asm.distance("lid", "tube", min=1.0)
    asm.motion("lid", translate=("Z", 0, 8))

Every call measures, prints one `[claim]` line and records the value, pass or
fail. The run summary lists failures and what drifted since the last run.
"""
from __future__ import annotations

from itertools import combinations
from typing import Any, Iterable, Sequence

import numpy as np

from ._core import _unwrap, is_cad, named, to_mesh
from ._fit import AXES, NOISE_MM3, _manifold, _overlap, _play
from ._report import record_claim

UNIT = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def _axis(spec: Any) -> tuple[np.ndarray, np.ndarray]:
    """'Z', a direction tuple, (origin, direction) or a build123d Axis -> (origin, unit direction)."""
    if isinstance(spec, str):
        sign = -1.0 if spec.startswith("-") else 1.0
        return np.zeros(3), sign * np.array(UNIT[spec.lstrip("+-").upper()])
    if hasattr(spec, "position") and hasattr(spec, "direction"):
        origin = np.array([spec.position.X, spec.position.Y, spec.position.Z], dtype=float)
        direction = np.array([spec.direction.X, spec.direction.Y, spec.direction.Z], dtype=float)
    elif len(spec) == 2 and hasattr(spec[0], "__len__"):
        origin, direction = np.array(spec[0], dtype=float), np.array(spec[1], dtype=float)
    else:
        origin, direction = np.zeros(3), np.array(spec, dtype=float)
    return origin, direction / np.linalg.norm(direction)


def _rotation(origin: np.ndarray, direction: np.ndarray, degrees: float) -> np.ndarray:
    """3x4 matrix that rotates about an axis through `origin` (Rodrigues' formula)."""
    angle = np.radians(degrees)
    x, y, z = direction
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    rot = np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * (k @ k)
    return np.column_stack([rot, origin - rot @ origin])


class Assembly:
    """Named parts, each placed where it sits in the assembled product.

    Include a plain model of every real object the print mates with (the tube,
    the bolt, the socket) at its measured size, and model keep-out volumes (the
    path of a screwdriver, a cable, a finger) as solids too.
    """

    def __init__(self, parts: dict[str, Any]):
        self.parts = {name: _unwrap(obj) for name, obj in named(parts).items()}
        if len(self.parts) < 1:
            raise ValueError("Assembly needs named parts: Assembly({'body': body, 'lid': lid})")
        self._solids: dict[str, Any] = {}

    # ---- helpers ---------------------------------------------------------

    def _need(self, *names: str) -> None:
        missing = [n for n in names if n not in self.parts]
        if missing:
            raise KeyError(f"no part named {missing}; parts are {list(self.parts)}")

    def _solid(self, name: str):
        self._need(name)
        if name not in self._solids:
            self._solids[name] = _manifold(self.parts[name])
        return self._solids[name]

    def _near(self, a: str, b: str, margin: float = 0.0) -> bool:
        (_, box_a), (_, box_b) = self._solid(a), self._solid(b)
        return float(np.maximum(box_a[0] - box_b[1], box_b[0] - box_a[1]).max()) <= margin

    def _shared(self, a: str, b: str) -> float:
        if not self._near(a, b):
            return 0.0
        return round(_overlap(self._solid(a)[0], self._solid(b)[0]), 2)

    # ---- claims ----------------------------------------------------------

    def no_collision(self, *names: str, allow: Iterable[Sequence[str]] = ()) -> bool:
        """No two parts share volume. Checks every pair among `names` (default: all parts).

        `allow` lists pairs that are meant to overlap; state those with press_fit().
        """
        names = names or tuple(self.parts)
        skip = {frozenset(pair) for pair in allow}
        fine = True
        for a, b in combinations(names, 2):
            if frozenset((a, b)) in skip:
                continue
            shared = self._shared(a, b)
            ok = shared <= NOISE_MM3
            fine &= ok
            record_claim(f"no_collision {a}/{b}", ok, f"{shared} mm3 shared", "0")
        return fine

    def press_fit(self, a: str, b: str, min_mm3: float = 0.0, max_mm3: float | None = None,
                  reason: str = "") -> bool:
        """The two parts are modelled at their true sizes and are meant to interfere by this much."""
        shared = self._shared(a, b)
        ok = shared >= min_mm3 and (max_mm3 is None or shared <= max_mm3)
        bounds = f">= {min_mm3}" + (f" and <= {max_mm3}" if max_mm3 is not None else "")
        record_claim(f"press_fit {a}/{b}", ok, f"{shared} mm3 shared", f"{bounds} mm3", reason)
        return ok

    def clear_of(self, keepout: str, *names: str) -> bool:
        """Nothing enters the keep-out solid (a tool path, a cable run, a finger hole)."""
        names = names or tuple(n for n in self.parts if n != keepout)
        fine = True
        for name in names:
            shared = self._shared(keepout, name)
            ok = shared <= NOISE_MM3
            fine &= ok
            record_claim(f"clear_of {keepout}/{name}", ok, f"{shared} mm3 inside the keep-out", "0")
        return fine

    def distance(self, a: str, b: str, min: float | None = None, max: float | None = None) -> float:
        """Smallest gap between two parts, with the points where it occurs."""
        self._need(a, b)
        first, second = self.parts[a], self.parts[b]
        where = ""
        if is_cad(first) and is_cad(second):
            gap, p, q = first.distance_to_with_closest_points(second)
            where = (f"between ({p.X:.1f}, {p.Y:.1f}, {p.Z:.1f}) on {a} and "
                     f"({q.X:.1f}, {q.Y:.1f}, {q.Z:.1f}) on {b}")
        else:                                   # meshes: nearest vertex to the other surface
            import trimesh
            mesh_a, mesh_b = to_mesh(first), to_mesh(second)
            gap = float(np.min([
                np.abs(trimesh.proximity.ProximityQuery(mesh_b).on_surface(mesh_a.vertices)[1]).min(),
                np.abs(trimesh.proximity.ProximityQuery(mesh_a).on_surface(mesh_b.vertices)[1]).min()]))
            where = "approximate: measured between mesh vertices"
        gap = round(float(gap), 3)
        ok = (min is None or gap >= min - 1e-6) and (max is None or gap <= max + 1e-6)
        if self._shared(a, b) > NOISE_MM3:
            ok, where = False, "the parts collide, so the gap is meaningless"
        expected = " and ".join(filter(None, [f">= {min}" if min is not None else "",
                                              f"<= {max}" if max is not None else ""]))
        record_claim(f"distance {a}/{b}", ok, f"{gap} mm", expected + (" mm" if expected else ""), where)
        return gap

    def contact(self, a: str, b: str, tolerance: float = 0.02) -> bool:
        """The parts touch without overlapping: a seat, a stop, a face that carries load."""
        self._need(a, b)
        shared = self._shared(a, b)
        first, second = self.parts[a], self.parts[b]
        gap = float(first.distance_to(second)) if is_cad(first) and is_cad(second) else (
            0.0 if self._near(a, b, tolerance) else 1.0)
        ok = shared <= NOISE_MM3 and gap <= tolerance
        record_claim(f"contact {a}/{b}", ok, f"gap {gap:.3f} mm, {shared} mm3 shared",
                     f"gap <= {tolerance} mm and no overlap")
        return ok

    def inside(self, inner: str, outer: str) -> bool:
        """`inner` lies completely within the solid `outer` (the space available, an envelope)."""
        small, big = self._solid(inner)[0], self._solid(outer)[0]
        outside = round(float(small.volume()) - _overlap(big, small), 2)
        ok = outside <= NOISE_MM3
        record_claim(f"inside {inner}/{outer}", ok, f"{max(outside, 0.0)} mm3 sticks out", "0")
        return ok

    def play(self, a: str, b: str, expect: float | dict[str, float] | None = None,
             tolerance: float = 0.06, limit: float = 2.0, step: float = 0.02) -> dict[str, float] | None:
        """How far `b` can move along each axis before it collides with `a`.

        `expect` is a number (every sideways direction, X and Y, that is not
        free) or {"+X": 0.2, "-Z": 0}. `limit` mm of travel counts as free.
        """
        shared = self._shared(a, b)
        if shared > NOISE_MM3:
            record_claim(f"play {a}/{b}", False, f"{shared} mm3 shared", "no collision",
                         "the parts collide as placed")
            return None
        solid_a, solid_b = self._solid(a)[0], self._solid(b)[0]
        play = {axis: _play(solid_a, solid_b, vector, limit, step) for axis, vector in AXES.items()}
        shown = {axis: ("free" if value >= limit else value) for axis, value in play.items()}
        if expect is None:
            record_claim(f"play {a}/{b}", True, play, "", f"of {b}: " + "  ".join(
                f"{axis} {value}" for axis, value in shown.items()))
            return play
        targets = expect if isinstance(expect, dict) else {
            axis: expect for axis, value in play.items() if axis[1] in "XY" and value < limit}
        off = [f"{axis} is {shown[axis]}, expected {target}" for axis, target in targets.items()
               if abs(play[axis] - target) > tolerance]
        if not targets:
            off.append(f"expected {expect} mm sideways, but {b} is free in X and Y (not engaged)")
        record_claim(f"play {a}/{b}", not off, play,
                     ", ".join(f"{axis} {target}" for axis, target in targets.items()) or str(expect),
                     "; ".join(off) or f"of {b}: " + "  ".join(f"{k} {v}" for k, v in shown.items()))
        return play

    def motion(self, part: str, rotate: tuple[Any, float, float] | None = None,
               translate: tuple[Any, float, float] | None = None, steps: int = 12,
               against: Iterable[str] | None = None, expect_stop: float | None = None,
               tolerance: float | None = None) -> float | None:
        """Move one part through a range and check the other parts stay out of its way.

        `rotate=(axis, from_deg, to_deg)` or `translate=(direction, from_mm, to_mm)`,
        applied to the part as placed; the axis is "X"/"Y"/"Z", a direction, an
        (origin, direction) pair or a build123d Axis. The range is sampled at
        `steps` + 1 poses, so use enough steps that no feature slips between two.

        Without `expect_stop` the whole range must be free (an insertion path, a
        hinge swing). With `expect_stop` the part must travel freely and then hit
        something at that position, within `tolerance` (a bayonet reaching its
        stop, a slide reaching its end). Returns the position where the collision
        starts, or None if the range is free.
        """
        if (rotate is None) == (translate is None):
            raise ValueError("give exactly one of rotate=(axis, from, to) or translate=(direction, from, to)")
        spec, start, end = rotate or translate
        origin, direction = _axis(spec)
        unit = "deg" if rotate else "mm"
        mover = self._solid(part)[0]
        others = [n for n in (against or self.parts) if n != part]

        def shared_at(position: float) -> tuple[float, str]:
            matrix = _rotation(origin, direction, position) if rotate else \
                np.column_stack([np.eye(3), direction * position])
            moved = mover.transform(matrix)
            worst, name = 0.0, ""
            for other in others:
                volume = float((self._solid(other)[0] ^ moved).volume())
                if volume > worst:
                    worst, name = volume, other
            return worst, name

        positions = np.linspace(start, end, steps + 1)
        hit, hit_part, last_free = None, "", None
        for position in positions:
            volume, name = shared_at(float(position))
            if volume > NOISE_MM3:
                hit, hit_part = float(position), name
                break
            last_free = float(position)
        kind = "rotate" if rotate else "translate"
        claim_id = f"motion {part} {kind} {start:g}..{end:g} {unit}"
        if hit is not None and last_free is not None:      # narrow down where it starts
            lo, hi = last_free, hit
            for _ in range(7):
                mid = (lo + hi) / 2
                if shared_at(mid)[0] > NOISE_MM3:
                    hi = mid
                else:
                    lo = mid
            hit = round(hi, 2)
        if expect_stop is None:
            record_claim(claim_id, hit is None,
                         "free" if hit is None else f"collides with {hit_part} from {hit} {unit}",
                         "free over the whole range")
        else:
            tolerance = tolerance if tolerance is not None else abs(end - start) / steps
            ok = hit is not None and abs(hit - expect_stop) <= tolerance
            record_claim(claim_id, ok,
                         "no stop: free over the whole range" if hit is None
                         else f"stops against {hit_part} at {hit} {unit}",
                         f"a stop at {expect_stop} +/- {tolerance:g} {unit}")
        return hit

    def solids(self, name: str, count: int = 1) -> bool:
        """The part is this many separate bodies: catches a part cut in two, or halves that never joined."""
        self._need(name)
        part = self.parts[name]
        found = len(part.solids()) if is_cad(part) else int(to_mesh(part).body_count)
        record_claim(f"solids {name}", found == count, found, str(count))
        return found == count

    def value(self, name: str, value: float, min: float | None = None, max: float | None = None) -> bool:
        """A number that must stay in range: mass, an overall height, a wall thickness you computed."""
        ok = (min is None or value >= min) and (max is None or value <= max)
        expected = " and ".join(filter(None, [f">= {min}" if min is not None else "",
                                              f"<= {max}" if max is not None else ""]))
        record_claim(f"value {name}", ok, round(float(value), 3), expected)
        return ok
