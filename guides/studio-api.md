# studio API

`studio` is the helper library inside the sandbox. Every function takes a build123d shape
(or a `BuildPart` context), a `trimesh.Trimesh`, or a path to a mesh file. Where several
parts are accepted, pass one, a list, or `{name: part}`.

```python
from studio import export, export_3mf, render, section, check, fit, Assembly, attach, to_mesh, load_mesh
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

## The run summary

Every `export`, `check` and claim is recorded. When the script ends it prints:

```
[summary] 3 exports, 3 parts checked, 9 claims: 8 pass, 1 FAIL; 0 open warnings, 1 accepted
          FAIL distance lid/tube: 0.4 mm (expected >= 1.0 mm)
          since the last run: drifted play body/lid: +X 0.19 -> 0.34
```

Read this before anything else. `since the last run` lists claims that regressed, got
fixed, or kept passing while their measured value moved, which is how you notice an edit
with a side effect. The summary is saved to `out/report.json`, and `publish` reads it.

## Assembly(parts): claims about how parts go together

```python
asm = Assembly({"body": body, "lid": lid_in_place, "tube": tube, "driver": screwdriver_path})
asm.no_collision()                                  # every pair
asm.play("body", "lid", 0.2)                        # clearance, as the user will feel it
asm.contact("body", "lid")                          # the lid rests on the rim
asm.distance("lid", "tube", min=1.0)                # smallest gap, with where it occurs
asm.clear_of("driver", "body", "lid")               # nothing blocks the screwdriver
asm.motion("lid", translate=("Z", 0, 8))            # the lid lifts off freely
```

`parts` holds every part placed where it sits in the assembled product. Include a plain
model of each real object the print mates with, at its measured size, and model keep-out
volumes (a tool path, a cable run, a finger hole) as solids. Each call measures, prints one
`[claim]` line and records the value whether it passes or fails.

| Claim | States that |
|---|---|
| `no_collision(*names, allow=[(a, b)])` | no two parts share volume (all parts by default) |
| `play(a, b, expect, tolerance=0.06, limit=2.0)` | `b` can move this far along each axis before hitting `a` |
| `contact(a, b)` | the parts touch without overlapping: a seat, a stop, a load-bearing face |
| `distance(a, b, min=, max=)` | the smallest gap is in range; reports the two closest points |
| `clear_of(keepout, *names)` | nothing enters a keep-out solid |
| `inside(inner, outer)` | `inner` lies wholly within the solid `outer` (the space available) |
| `press_fit(a, b, min_mm3=, max_mm3=, reason=)` | the parts interfere on purpose, by this much |
| `motion(part, rotate= or translate=, steps=12, expect_stop=)` | the part travels its range freely, or reaches a stop where expected |
| `solids(name, count=1)` | the part is one body (or exactly `count`) |
| `value(name, value, min=, max=)` | a number you computed stays in range: mass, height, a wall |

**play** reports +X, -X, +Y, -Y, +Z, -Z to 0.02 mm, capped at `limit` (shown as `free`).
`+Z free, -Z 0.0, X and Y 0.19` reads: drops in from above, sits on the rim, 0.19 mm of
clearance sideways. A part that should be captive but is `free` in a direction falls out
that way. `expect` is one number for every sideways direction that is not free, or
`{"+X": 0.2, "-Z": 0}`.

**motion** moves one part through a range and tests it against the others at `steps` + 1
positions. `rotate=(axis, from_deg, to_deg)` or `translate=(direction, from_mm, to_mm)`;
the axis is `"X"`, `"-Z"`, a direction, an `(origin, direction)` pair or a build123d
`Axis`. Without `expect_stop` the whole range must be free: an insertion path, a hinge
swing, a drawer. With `expect_stop=40` the part must travel freely and then meet
something at that position: a bayonet reaching its stop, a slide reaching its end. Use it
for every twist-lock, thread start, hinge and latch; play alone only tests straight lines.
Choose enough steps that no feature slips between two samples.

**Model the true sizes.** A press fit is two parts that overlap: state it with
`press_fit`, and keep it out of `no_collision` with `allow`. Enlarging a bore until the
collision check passes hides the fit you meant to verify.

Write a claim for every line under "Done when" in SPEC.md, and one for every collision
you fix, so it cannot come back unnoticed.

## fit(parts, expect=None, tolerance=0.06, limit=2.0)

Shorthand for `Assembly(parts)` with `play` on every pair that is close.

`expect={("body", "lid"): 0.2}` passes the intended play for a pair. Use it for the common
case of two or three parts; use `Assembly` when you need distances, keep-outs or motion.

## check(obj, name="part", bed=None, material="PETG", overhang_deg=45, min_wall=0.8, accept=None)

Prints a printability report for the part in its current orientation and returns it as a
dict: size, volume and solid mass, watertightness, separate bodies, bed contact area,
overhang area, sampled wall thickness, and `warnings`. `bed` defaults to the owner's build
volume. Wall thickness is sampled at 4000 surface points between faces that look at each
other, so it finds thin walls, webs and pins. A reading under `min_wall` is reported with
its coordinates and marked in red in `out/previews/check_<name>.png`, which comes back with
the run. Sampling can miss a very small feature: a clean report is not proof.

Every warning has a code: `not_watertight`, `bodies`, `bed_fit`, `off_bed`,
`small_contact`, `tall_narrow`, `overhang`, `thin`. A warning you have judged and decided
to live with is accepted in the script, with the reason and a limit it must stay within:

```python
check(lid, "lid", accept={"overhang": ("14 mm bridge under the lip, prints clean in PETG", 250)})
```

The limit is mm2 for `overhang` and mm for `thin`. Inside the limit the warning is listed
as accepted; beyond it, it warns again. An `accept` that no longer matches a warning is
reported so you can remove it. Accept only what you can justify to the user, and repeat
the reason in PRINTING.md.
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
