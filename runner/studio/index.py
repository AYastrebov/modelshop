"""Bring out/models.json up to date with whatever is in out/.

    python -m studio.index            # measure models that are missing or stale
    python -m studio.index --cover    # also render a preview when the project has none

modelshop runs this on publish and on import, so models written without
studio.export() (plain build123d export_stl, files copied in) still get their
dimensions and a cover image in the web UI.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ._core import OUT, PREVIEWS, load_mesh, to_mesh
from ._export import INDEX, _metrics

MESH = (".stl", ".3mf")
MODEL = MESH + (".step", ".stp")
IMAGES = (".png", ".jpg", ".jpeg", ".webp")


def main(argv: list[str]) -> int:
    cover = "--cover" in argv
    if not OUT.is_dir():
        print("[index] no out/ folder")
        return 0
    index: dict = {}
    if INDEX.is_file():
        try:
            index = json.loads(INDEX.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            index = {}

    groups: dict[str, list[Path]] = {}
    for path in sorted(OUT.rglob("*")):
        name = path.name.lower()
        if (not path.is_file() or path.name.startswith("_") or name.endswith(".gcode.3mf")
                or not name.endswith(MODEL)):
            continue
        stem = path.with_suffix("").relative_to(OUT).as_posix()
        groups.setdefault(stem, []).append(path)

    changed = False
    for stale in [name for name in index if name not in groups]:
        del index[stale]
        changed = True
    for stem, paths in groups.items():
        files = sorted(p.relative_to(OUT).as_posix() for p in paths)
        newest = max(p.stat().st_mtime for p in paths)
        entry = index.get(stem, {})
        if entry.get("files") == files and entry.get("mtime", 0) >= newest and "dims" in entry:
            continue
        entry = {**entry, "files": files, "mtime": newest}
        mesh_path = next((p for p in paths if p.suffix.lower() == ".stl"), None) \
            or next((p for p in paths if p.suffix.lower() == ".3mf"), None)
        if mesh_path is not None:
            try:
                entry.update(_metrics(load_mesh(mesh_path)))
                print(f"[index] {stem}: {entry['dims']} mm")
            except Exception as exc:  # a broken file must not stop the rest
                print(f"[index] {stem}: could not measure ({exc})")
                entry.setdefault("dims", None)
        else:
            # STEP only: write an STL beside it, for the web viewer and for slicers
            step = paths[0]
            try:
                from build123d import import_step
                mesh = to_mesh(import_step(str(step)), tolerance=0.01, angular_tolerance=0.2)
                stl = step.with_suffix(".stl")
                mesh.export(stl)
                entry.update(_metrics(mesh))
                entry["files"] = sorted(files + [stl.relative_to(OUT).as_posix()])
                entry["mtime"] = stl.stat().st_mtime
                print(f"[index] {stem}: {entry['dims']} mm (STL generated from STEP)")
            except Exception as exc:
                print(f"[index] {stem}: could not tessellate the STEP file ({exc})")
                entry.setdefault("dims", None)
        index[stem] = entry
        changed = True
    if changed:
        INDEX.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    has_image = any(p.suffix.lower() in IMAGES for p in OUT.rglob("*") if p.is_file())
    if cover and not has_image:
        from ._render import render
        meshes = [p for paths in groups.values() for p in paths if p.suffix.lower() == ".stl"][:6] \
            or [p for paths in groups.values() for p in paths if p.suffix.lower() == ".3mf"][:6]
        for path in meshes:
            try:
                name = path.with_suffix("").relative_to(OUT).as_posix().replace("/", "_")
                render(load_mesh(path), name, views=("iso", "front", "right", "top"))
            except Exception as exc:
                print(f"[index] no preview for {path}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
