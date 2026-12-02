# build123d practice

The sandbox runs build123d on OCP. The installed version is in `guide('packages')`. When
unsure about a signature, look it up in the sandbox instead of guessing:

```python
run(project, code="import build123d; help(build123d.offset)")
run(project, code="import build123d, inspect; print(inspect.signature(build123d.Mesher.add_shape))")
```

## Choosing an approach

- **Algebra mode** (`a + b`, `a - b`, `Pos(...) * shape`, `extrude(sketch, h)`) reads well for
  parts made of a few placed solids. **Builder mode** (`with BuildPart() as p:`) reads well
  when many features share work planes and locations. Use one mode within a function.
- Build the cross-section as a sketch and `extrude`, `revolve` or `sweep` it when the part
  has one. Reserve boolean stacks of primitives for genuinely blocky parts.
- Model the mating object too (the tube, the bolt, the phone), as a plain solid at nominal
  size. Subtract it, enlarged by the fit clearance, to make sockets, and reuse it in
  assembly renders and sections.
- For shapes that follow a measured curve, fit a `Spline` or a polyline through measured
  points kept in the parameter block, then `offset` and `sweep`. Print the fitted curve
  against the points with matplotlib and `attach()` it.
- Mesh references (a scanned or downloaded STL) stay meshes: measure them with trimesh,
  take outlines with `mesh.section(...)`, and rebuild the needed faces in build123d. Boolean
  operations on meshes go through `trimesh.boolean` (manifold3d) and give up STEP export.

## Things that go wrong

- **Alignment.** `Box`, `Cylinder` and sketches are centred on all axes by default. A part
  that must sit on the bed needs `align=(Align.CENTER, Align.CENTER, Align.MIN)`; forgetting
  it puts half the part below Z=0, which `check()` reports.
- **Fillets and chamfers fail** when the radius reaches the size of a neighbouring face or
  when the edge selection is wider than intended. Select narrowly
  (`part.edges().filter_by(Axis.Z)`, `.group_by(Axis.Z)[-1]`, `.sort_by(Axis.Z)[0]`), fillet
  the large radii first, and apply them before cutting small features nearby. If one still
  fails, halve the radius to find the limit.
- **Booleans between touching faces** (coplanar or tangent) can produce slivers or fail.
  Overlap tools by 0.01-0.1 mm, and extend cutters past the surface they cut.
- **Empty results.** After a subtraction, check `part.volume` and `len(part.solids())`:
  a cut that removed nothing, or split the part in two, exits 0 just the same. `check()`
  reports the number of bodies.
- **`offset` on complex shells** is slow and fragile. Prefer building the inner and outer
  profiles in 2D, where `offset` is reliable, and extruding or revolving both.
- **Threads** come from `bd_warehouse.thread` (`IsoThread`, `TrapezoidalThread`). They are
  heavy: build one, reuse it, and expect a few seconds per thread. For printed threads add
  0.2-0.3 mm radial clearance and chamfer the lead-in; for M3-M5 bolts prefer a plain hole
  for a heat-set insert or a captive nut pocket.
- **Text and logos** from SVG: `import_svg` returns faces and wires in SVG units (px);
  scale to millimetres explicitly and check the result's bounding box.
- **Slow runs.** Fuse with one `Part() + [list]`-style operation instead of a loop of
  pairwise unions, pattern with `Locations`, and keep fillets out of patterned features.
  Raise `timeout` on `run` only after trimming the model; the limit is 1800 s.
