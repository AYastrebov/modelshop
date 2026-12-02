# build123d practice

The sandbox runs build123d on OCP; `guide('packages')` lists the exact version. The online
documentation describes the newest code, which is ahead of the installed release, so look
signatures up here instead of trusting memory or the website:

```python
run(project, code="import build123d; help(build123d.offset)")
run(project, code="import build123d as b; print(hasattr(b, 'SlotArc'), hasattr(b.Box(1,1,1), 'is_empty'))")
```

Names that differ between releases. The left column works in build123d 0.13; the right
column is what newer documentation calls the same thing.

| In 0.13 | Newer name |
|---|---|
| `shape.is_null` | `shape.is_empty` |
| `shape.project_to_viewport(...)` | `shape.drawing_view(...)` |
| `Draft` (drafting settings) | `Drafting` |
| `SlotArc` | `SlotCurve` |
| `project(...)` | `project_to_plane`, `project_to_shape` |
| `IntersectingLine` | `PolarLine(start, other, direction=...)` |
| `make_brake_formed` | `BuildSheet` |

## The kernel fails quietly

A script that exits 0 has not necessarily built what you meant. OpenCascade returns a
result for most failed operations instead of raising:

- A cut that removes everything returns an empty shape. A cut that misses returns the
  input unchanged. A union of shapes that do not overlap returns two solids.
- `part.is_valid` can say True for broken geometry, and False is always worth acting on.
- Known weak spots, where a boolean may return the wrong body or nothing: cutting a
  helical groove, a radial hole through a revolved body, a plane cut exactly through an
  existing edge, fusing lofts that meet tangentially, shelling a loft, mirroring a revolved
  part, filleting two interior edges in one call.

So measure after every step that matters. `export()` does it for the finished part (the
"changed/unchanged" line, the solid count, validity). Inside a script, assert the
intermediate results that the design depends on:

```python
body = body - pocket
assert len(body.solids()) == 1, "the pocket split the body"
assert body.volume < before - 100, "the pocket did not cut"
```

When an operation from the weak-spot list misbehaves, change the construction rather than
the numbers: build the profile in 2D and extrude or revolve it, overlap tools by 0.05 mm,
move a cutting plane off the edge, or cut with a simple solid instead of a swept one.

## Choosing an approach

- **Do the work in 2D.** Sketch the cross-section, then `extrude`, `revolve` or `sweep`.
  2D booleans, offsets and fillets are faster and fail far less often than their 3D
  counterparts. Reserve stacks of 3D primitives for genuinely blocky parts.
- **Fillets and chamfers last**, after the booleans, and small features after large ones.
- **Algebra mode** (`a + b`, `a - b`, `Pos(...) * shape`) reads well for parts made of a few
  placed solids. **Builder mode** (`with BuildPart() as p:`) reads well when many features
  share work planes and locations. Use one mode within a function.
- **One boolean for many tools.** `base - [loc * tool for loc in locations]` is about ten
  times faster than subtracting in a loop, and gives the same result. Use `GridLocations`,
  `PolarLocations` and `HexLocations` to make the list.
- **Model the mating object** (the tube, the bolt, the phone) as a plain solid at its
  measured size. Subtract it, enlarged by the clearance, to make sockets, and hand it to
  `fit()` and the assembly render.
- For shapes that follow a measured curve, fit a `Spline` or polyline through measured
  points kept in the parameter block, then `offset` and `sweep`. Plot the curve against the
  points with matplotlib and `attach()` it.
- Mesh references (a scanned or downloaded STL) stay meshes: measure them with trimesh,
  take outlines with `mesh.section(...)`, and rebuild the needed faces in build123d.

## Things that go wrong

**Placement**

- `Box`, `Cylinder` and sketches are centred on all axes by default. A part that sits on
  the bed needs `align=(Align.CENTER, Align.CENTER, Align.MIN)`.
- In builder mode an object joins the builder the moment it is created.
  `Cylinder(1, 5).moved(...)` inside `with BuildPart()` adds the cylinder at the origin and
  moves a copy nobody uses. Place it with `with Locations(...)`, or build it with
  `mode=Mode.PRIVATE` and add the moved result.
- A sketch is drawn in its own local XY plane. `Plane(face)` puts the origin at the centre
  of the face; `extrude` follows the face normal, so a negative amount cuts into the part.
- `mirror` defaults to `Plane.XZ` through the origin. Name the plane.
- Holes: in algebra mode `Hole(radius)` raises "No depth provided"; give `depth`. Through
  holes without a depth work in builder mode only. `Hole`, `CounterBoreHole` and
  `CounterSinkHole` cut along local -Z.

**Selecting edges and faces**

- Never index an unsorted list (`edges()[3]`): the order changes between runs of the kernel.
  Select by geometry: `part.edges().filter_by(Axis.Z)`, `.group_by(Axis.Z)[-1]`,
  `.sort_by(Axis.Z)[0]`, `.filter_by(GeomType.CIRCLE)`, `.filter_by_position(Axis.Z, 5, 10)`.
- Select through a face to narrow down: `part.faces().sort_by(Axis.Z)[-1].edges()`.
- `filter_by(Axis.Z)` returns straight edges only, and that includes the seam line of every
  vertical hole. Count what you selected (`print(len(edges))`) before filleting it.
- `part.edges(Select.LAST)` returns the edges the last operation created, in both modes.
  It is the reliable way to fillet "the hole I just made".

**Fillets, chamfers, offsets**

- A fillet fails when the radius reaches the size of the neighbouring face. The error
  names the cure: `part.solid().max_fillet(edges)` returns the largest radius that works.
  Use a fraction of it.
- Self-touching shapes (two bodies meeting at an edge or a single point) break later
  operations. Overlap parts you fuse, and leave a real gap between parts you do not.
- `offset` with `openings=[face]` makes a shell. It is slow and fragile on lofted or
  heavily filleted bodies: shell first, fillet after, or build inner and outer profiles in
  2D and extrude both.
- Split a helix into sections of 180 degrees or less before sweeping along it. If a sweep
  fails, try a loft through the same sections.

**Imports and text**

- `import_svg` returns wires and faces in SVG units. Scale to millimetres explicitly and
  check the bounding box.
- `import_stl` returns one faceted face, useful as a visual reference, not as a solid.
  Use `studio.load_mesh` to measure STL files.
- `Text` needs a font that exists in the sandbox; a missing font only logs a warning and
  falls back. `build123d.available_fonts()` lists what is there.
- Threads come from `bd_warehouse.thread` (`IsoThread`, `TrapezoidalThread`). They are
  heavy: build one and reuse it. For printed threads add 0.2-0.3 mm radial clearance and a
  lead-in chamfer; for M3-M5 bolts prefer a heat-set insert or a captive nut pocket.

**Speed**

- Repeated identical parts: `copy.copy(part)` shares the geometry.
- Keep parts that stay separate in a `Compound(children=[...])` instead of fusing them.
- Raise `timeout` on `run` only after trimming the model; the limit is 1800 s.
