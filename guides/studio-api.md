# studio API

`studio` is the helper library inside the sandbox. Every function takes a build123d shape
(or a `BuildPart` context), a `trimesh.Trimesh`, or a path to a mesh file. Where several
parts are accepted, pass one, a list, or `{name: part}`.

```python
from studio import export, export_3mf, render, section, check, fit, attach, to_mesh, load_mesh
```

Every image these functions write is attached to the result of the `run` call, so you see it
without a second tool call. At most 8 images are returned per run; the rest stay in
`out/previews/` for `read_file`.

## export(obj, name, formats=None, note=None, tolerance=0.01, angular_tolerance=0.2)

Writes `out/<name>.<ext>` and records size, volume and `note` in `out/models.json`, which
feeds the model list in the web UI. build123d shapes default to STL + STEP; meshes to STL.
`formats=("stl", "step", "3mf")` chooses. `note` is the one line the user reads next to the
download button: quantity, material, orientation, supports. `name` may contain `/` for a
subfolder. Lower `tolerance` (0.005) for small curved parts that look faceted.

Each export prints two lines. The second compares with the previous export of the same
name: `new model`, `unchanged since the last export`, or `changed: volume 17.5 -> 18.2 cm3
(+4.0%)`. Read it after every edit: `unchanged` means the edit had no effect, and a
volume that moved the wrong way means a cut or union did something else than intended.
`WARNING` lines flag a part that fell into several solids or that the kernel calls
invalid. A shape with no solid at all raises.

## export_3mf(parts, name, note=None)

Writes `{name: part}` into one 3MF as separate objects that keep their relative positions.
Use it for multi-colour prints: in the slicer each object gets its own filament.

## render(objs, name="preview", views=("iso", "front", "right", "top"), colors=None, cut=None, size=(760, 600), edges=True, opacity=None, title=None)

Shaded render to `out/previews/<name>.png`, one tile per view. Views: `iso`, `iso2` (from
the opposite corner), `below`, `front`, `back`, `left`, `right`, `top`, `bottom`. The
straight-on views are orthographic, so proportions can be compared across tiles.

- `cut=("Y", 0)` removes the +Y side of the plane Y=0 and shows the inside; cut surfaces are
  red. A bare `"X"` cuts through the middle.
- `colors={"lid": "#ff7800"}` and `opacity={"body": 0.4}` are per part name.
- Render assemblies as a dict so each part gets its own colour:
  `render({"body": body, "lid": Pos(0, 0, 30) * lid}, "assembly", cut="Y")`.

## section(objs, name="section", axis="Y", offset=None, colors=None, grid=None)

To-scale 2D drawing of the cut perpendicular to `axis` at `offset` (default: the middle),
with a millimetre grid, written to `out/previews/<name>.png`. This is the tool for reading
wall thickness, clearances between mating parts, and thread or snap profiles: render the
mating parts together in their assembled positions and look at the gap.

## fit(parts, expect=None, tolerance=0.06, limit=2.0)

The check for parts that go together. `parts` is `{name: shape}` with every part placed
where it sits in the assembly, including a plain model of the real object the print mates
with. For each pair that comes close it reports:

- **Collision**: the volume the two parts share. Two solids occupying the same space will
  not assemble, however good the render looks.
- **Play**: how far the second part can move along +X, -X, +Y, -Y, +Z and -Z before it
  collides, measured to 0.02 mm and capped at `limit` (shown as `free`).

```
[fit] body <-> lid: no collision; play of lid (mm): +X 0.19  -X 0.19  +Y 0.19  -Y 0.19  +Z free  -Z 0.0
```

Read it as the user will feel it: the lid drops in from above (+Z free), sits on the rim
(-Z 0) and has 0.19 mm of clearance sideways. A part that should be captive but shows
`free` in a direction will fall out that way.

`expect` states the intended play and makes the run report a `PROBLEM` when the model
disagrees: `expect={("body", "lid"): 0.2}` checks every sideways direction (X and Y) that
is not free; `{("body", "lid"): {"+X": 0.2, "-Z": 0}}` names directions. Take the numbers
from SPEC.md. Play is measured along the axes only, so rotate a twist-lock or a thread
into its end positions and check each.

## check(obj, name="part", bed=None, material="PETG", overhang_deg=45, min_wall=0.8)

Prints a printability report for the part in its current orientation and returns it as a
dict: size, volume and solid mass, watertightness, separate bodies, bed contact area,
overhang area, sampled wall thickness, and `warnings`. `bed` defaults to the owner's build
volume. Wall thickness is sampled at 4000 surface points between faces that look at each
other, so it finds thin walls, webs and pins. A reading under `min_wall` is reported with
its coordinates and marked in red in `out/previews/check_<name>.png`, which comes back with
the run. Sampling can miss a very small feature: a clean report is not proof.
The mass assumes a solid part; real prints with infill weigh less.

## attach(image, caption=None, name=None)

Adds your own image to the run result: a PNG/JPEG path, a matplotlib `Figure`, or a PIL
image. Use it for custom plots (a profile curve, an overlay of the model on a reference
mesh outline, an annotated photo).

## to_mesh(obj, tolerance=0.01, angular_tolerance=0.2), load_mesh(path)

`to_mesh` converts anything accepted above into one `trimesh.Trimesh`. `load_mesh` reads
STL/3MF/OBJ/PLY and merges multi-part files. STEP files load with
`build123d.import_step(path)`.

```python
ref = load_mesh("refs/original_clip.stl")
print(ref.extents, ref.bounds, ref.is_watertight)      # first look at a reference part
```
