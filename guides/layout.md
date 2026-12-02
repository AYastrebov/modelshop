# Project layout

```
<slug>/
  project.yaml     title, description, tags, status, cover (shown in the web UI)
  SPEC.md          requirements and measurements, agreed with the user before modelling
  PRINTS.md        results of real prints, written by the log_print tool
  README.md        what the part is, variants, assembly; rendered on the project page
  PRINTING.md      print settings and orientation, when they matter
  model.py         the model script; split into several scripts when parts are unrelated
  refs/            photos, measurements, reference meshes, datasheets
  out/             generated: *.stl, *.step, *.3mf, models.json
  out/previews/    generated: renders and sections (the gallery cover comes from here)
```

`out/` is disposable: every file in it is rebuilt by running the scripts, and it is left
out of the git history. Everything else is committed on `publish`. Files in `out/` whose
name starts with `_` are treated as scratch and hidden from the model list.

## project.yaml

```yaml
title: Cable clip for a 20 mm tube
description: Snap-on clip that holds two cables along a 20 mm handlebar or frame tube.
tags: [bike, petg]
status: draft            # set to published by the publish tool
created: 2026-12-01T10:00:00+00:00
cover: out/previews/assembly.png   # optional; default is the newest image in out/
refs_dirs: [refs]        # optional; folders listed under References in the web UI
```

Edit it with `edit_file`. Write `title` and `description` for a person browsing a gallery:
the description is one or two sentences saying what the thing is and what it fits.

## Model script

```python
"""Cable clip for a 20 mm tube. Run: model.py -> out/clip.stl, out/clip.step"""
from build123d import *
from studio import export, render, section, check, fit

# ---- parameters (mm) ----
TUBE_D = 20.0        # measured with calipers, refs/tube.jpg
FIT = 0.2            # radial clearance, tube <-> clip
WALL = 2.4           # 6 perimeters at 0.4 mm
WIDTH = 12.0
# -------------------------


def make_clip() -> Part:
    ...                      # geometry only; returns the part in print orientation
    return part


if __name__ == "__main__":
    clip = make_clip()
    export(clip, "clip", note="1x, PETG, as exported, no supports")
    render(clip, "clip")
    section(clip, "clip_section", axis="Z", offset=WIDTH / 2)
    check(clip, "clip")
    fit({"tube": make_tube(), "clip": clip}, expect={("tube", "clip"): FIT})
```

Conventions that keep projects readable across sessions and agents:

- **Parameters first**, in one block, each with its unit, meaning and source, under the
  names used in SPEC.md. Derived values are computed below the block, never typed in as numbers.
- **Model the mating object too** (`make_tube()` above): a plain solid at its measured size.
  It is what `fit()` checks the part against, and it belongs in the assembly render.
- **One function per part**, returning the part in the orientation it prints in, sitting on Z=0.
  Build assemblies for renders by placing copies (`Pos(...) * part`), leaving the part itself
  in print orientation.
- **Export under stable names.** The name is the model's identity in the web UI and the file
  the user reopens in their slicer; a renamed export looks like a new model. Use subfolders for
  variants: `export(part, "long/clip")`.
- **Test pieces are models too**: `export(ring, "test_fit_ring", note="12 mm slice to check the fit")`.
- Scripts in one project can import each other (the project root is on `PYTHONPATH`).
