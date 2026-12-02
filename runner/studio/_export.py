"""Writing deliverables to out/ and keeping out/models.json up to date."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

import trimesh

from ._core import OUT, _event, _unwrap, is_cad, to_mesh

INDEX = OUT / "models.json"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _metrics(mesh: trimesh.Trimesh) -> dict[str, Any]:
    dims = [round(float(d), 2) for d in mesh.extents]
    watertight = bool(mesh.is_watertight)
    return {
        "dims": dims,
        "volume_cm3": round(float(abs(mesh.volume)) / 1000.0, 2) if watertight else None,
        "triangles": int(len(mesh.faces)),
        "watertight": watertight,
    }


def _update_index(name: str, entry: dict[str, Any]) -> None:
    index: dict[str, Any] = {}
    if INDEX.is_file():
        try:
            index = json.loads(INDEX.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            index = {}
    previous = index.get(name, {})
    files = sorted(set(previous.get("files", [])) | set(entry["files"]))
    index[name] = {**previous, **entry, "files": files}
    INDEX.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _check_name(name: str) -> None:
    parts = name.split("/")
    if not all(_NAME.match(p) for p in parts):
        raise ValueError(
            f"bad model name {name!r}: use letters, digits, '.', '_' and '-', "
            "with '/' for a subfolder of out/"
        )


def export(
    obj: Any,
    name: str,
    formats: Iterable[str] | None = None,
    note: str | None = None,
    tolerance: float = 0.01,
    angular_tolerance: float = 0.2,
) -> list[Path]:
    """Write `obj` to out/<name>.<ext> in its print orientation and index it.

    build123d shapes default to STL + STEP; meshes default to STL. Pass
    formats=("stl", "step", "3mf") to choose. `note` is shown next to the model
    in the web UI (orientation, quantity, material).
    """
    _check_name(name)
    obj = _unwrap(obj)
    cad = is_cad(obj)
    wanted = [f.lower().lstrip(".") for f in (formats or (("stl", "step") if cad else ("stl",)))]
    unknown = set(wanted) - {"stl", "step", "3mf"}
    if unknown:
        raise ValueError(f"unsupported formats: {sorted(unknown)}")
    if "step" in wanted and not cad:
        raise ValueError("STEP needs a build123d shape; meshes can only be written as stl/3mf")

    target = OUT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    mesh = to_mesh(obj, tolerance, angular_tolerance)
    written: list[Path] = []
    for fmt in wanted:
        path = target.with_name(f"{target.name}.{fmt}")
        if fmt == "step":
            from build123d import export_step
            export_step(obj, str(path))
        else:
            mesh.export(path)
        written.append(path)

    metrics = _metrics(mesh)
    entry = {**metrics, "files": [str(p.relative_to(OUT)) for p in written]}
    if note is not None:
        entry["note"] = note
    _update_index(name, entry)
    _event("export", name=name, files=[str(p) for p in written], **metrics)

    x, y, z = metrics["dims"]
    volume = f"{metrics['volume_cm3']} cm3" if metrics["volume_cm3"] is not None else "NOT WATERTIGHT"
    print(f"[export] {name}: {x} x {y} x {z} mm, {volume}, {metrics['triangles']} tris -> "
          + ", ".join(p.name for p in written))
    return written


def export_3mf(
    parts: dict[str, Any],
    name: str,
    note: str | None = None,
    tolerance: float = 0.01,
    angular_tolerance: float = 0.2,
) -> Path:
    """Write several named parts into one 3MF, each as its own object.

    Use it for multi-colour prints: the slicer shows every part separately, so
    each can get its own filament. Parts keep their relative positions.
    """
    _check_name(name)
    if not parts:
        raise ValueError("no parts given")
    scene = trimesh.Scene()
    for part_name, obj in parts.items():
        scene.add_geometry(to_mesh(obj, tolerance, angular_tolerance), geom_name=part_name,
                           node_name=part_name)
    path = OUT / f"{name}.3mf"
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.export(path)

    merged = trimesh.util.concatenate(list(scene.geometry.values()))
    metrics = _metrics(merged)
    metrics["watertight"] = all(g.is_watertight for g in scene.geometry.values())
    metrics["volume_cm3"] = (
        round(sum(abs(g.volume) for g in scene.geometry.values()) / 1000.0, 2)
        if metrics["watertight"] else None
    )
    entry = {**metrics, "files": [str(path.relative_to(OUT))], "parts": list(parts)}
    if note is not None:
        entry["note"] = note
    _update_index(name, entry)
    _event("export", name=name, files=[str(path)], **metrics)
    x, y, z = metrics["dims"]
    print(f"[export] {name}: {len(parts)} parts, {x} x {y} x {z} mm -> {path.name}")
    return path
