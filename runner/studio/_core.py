"""Shared pieces: paths, the run event log, and conversion to meshes."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

OUT = Path("out")
PREVIEWS = OUT / "previews"

MESH_SUFFIXES = {".stl", ".3mf", ".obj", ".ply", ".glb", ".off"}


def _event(kind: str, **data: Any) -> None:
    """Record something for the run result. A no-op outside a modelshop run."""
    run_dir = os.environ.get("STUDIO_RUN_DIR")
    if not run_dir:
        return
    with open(Path(run_dir) / "events.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": kind, **data}, default=str) + "\n")


def is_cad(obj: Any) -> bool:
    """True for build123d/OCP shapes (anything that can tessellate itself)."""
    return hasattr(obj, "tessellate") and hasattr(obj, "wrapped")


def _unwrap(obj: Any) -> Any:
    """Builder contexts (BuildPart, BuildSketch, ...) hold their shape in an attribute."""
    for attr in ("part", "sketch", "line"):
        inner = getattr(obj, attr, None)
        if inner is not None and is_cad(inner):
            return inner
    return obj


def to_mesh(obj: Any, tolerance: float = 0.01, angular_tolerance: float = 0.2) -> trimesh.Trimesh:
    """Turn a build123d shape, a trimesh object, or a mesh file path into one Trimesh.

    `tolerance` is the maximum chord error in mm when tessellating CAD shapes.
    """
    obj = _unwrap(obj)
    if isinstance(obj, trimesh.Trimesh):
        return obj
    if isinstance(obj, trimesh.Scene):
        return obj.to_geometry() if hasattr(obj, "to_geometry") else obj.dump(concatenate=True)
    if isinstance(obj, (str, os.PathLike)):
        return load_mesh(obj)
    if is_cad(obj):
        vertices, triangles = obj.tessellate(tolerance, angular_tolerance)
        if not triangles:
            raise ValueError("shape has no faces to mesh (is it empty, or only a sketch/wire?)")
        mesh = trimesh.Trimesh(
            vertices=np.array([(v.X, v.Y, v.Z) for v in vertices], dtype=float),
            faces=np.array(triangles, dtype=np.int64),
            process=True,
        )
        return mesh
    if isinstance(obj, (list, tuple)):
        return trimesh.util.concatenate([to_mesh(o, tolerance, angular_tolerance) for o in obj])
    raise TypeError(f"cannot convert {type(obj).__name__} to a mesh")


def load_mesh(path: str | os.PathLike) -> trimesh.Trimesh:
    """Load STL/3MF/OBJ/PLY as a single Trimesh (multi-part files are merged)."""
    path = Path(path)
    if path.suffix.lower() not in MESH_SUFFIXES:
        raise ValueError(f"{path.name}: not a mesh file; STEP files load with build123d.import_step()")
    loaded = trimesh.load(path, force="mesh")
    if not isinstance(loaded, trimesh.Trimesh) or len(loaded.faces) == 0:
        raise ValueError(f"{path}: no mesh geometry found")
    return loaded


def attach(image: Any, caption: str | None = None, name: str | None = None) -> Path:
    """Send an image back to the agent with the run result.

    `image` is a PNG/JPEG path, a matplotlib Figure, or a PIL Image. Figures and
    PIL images are saved to out/previews/<name>.png first.
    """
    if isinstance(image, (str, os.PathLike)):
        path = Path(image)
        if not path.is_file():
            raise FileNotFoundError(path)
    else:
        PREVIEWS.mkdir(parents=True, exist_ok=True)
        path = PREVIEWS / f"{name or 'figure'}.png"
        if hasattr(image, "savefig"):          # matplotlib Figure
            image.savefig(path, dpi=110, bbox_inches="tight")
        elif hasattr(image, "save"):           # PIL Image
            image.save(path)
        else:
            raise TypeError(f"cannot attach {type(image).__name__}")
    _event("image", path=str(path), caption=caption or path.stem)
    return path


def named(objs: Any) -> dict[str, Any]:
    """Normalise one object, a list, or a dict into {name: object}."""
    if isinstance(objs, dict):
        return dict(objs)
    if isinstance(objs, (list, tuple)):
        return {f"part{i + 1}": o for i, o in enumerate(objs)}
    return {"part": objs}
