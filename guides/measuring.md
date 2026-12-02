# From photos and measurements to parameters

A model is only as good as the numbers behind it, and photos alone give proportions, not
dimensions. The reliable sources, best first:

1. **A caliper reading**, stated by the user or legible in a photo of the caliper display.
2. **A datasheet or standard** (bolt sizes, tube diameters, connector drawings).
3. **A reference mesh or STEP** of the mating part in `refs/`, measured with trimesh.
4. **A photo with a known scale in the same plane** (a ruler, a coin, a known part).

## Working with the user's photos

- List `refs/` with `get_project`, then view each photo with `read_file`. Photos arrive
  downscaled; ask for a closer shot when a display or marking is unreadable.
- **Read back every number you take from a photo.** Caliper displays are easy to misread
  (a 6 for an 8, a missed decimal, the wrong jaw position). Send the user one list: the
  photo, what is being measured as you understand it, and the value you read. A reading
  counts once the user has confirmed it; until then it is `pending` in SPEC.md.
- Write down what each photo establishes before modelling, and ask for what is missing in
  one message: a numbered list of the readings you need, each with where to put the caliper
  jaws. People measure the wrong thing when the request is vague ("width" of a curved rail:
  outer, inner, or along the surface?).
- For curved profiles, ask for chord and depth pairs, or for a photo taken square-on against
  graph paper or beside a ruler, then trace points from it.
- Readings from a photo of a caliper are good to about 0.1 mm; anything scaled from a photo
  is good to a few percent at best. Put the fit-critical ones into a test piece.

The user uploads photos from the web UI's References tab (it works from a phone), or you
upload local files with the `curl` command printed by `get_project`.

## Recording the numbers

Every measured value goes into the SPEC.md table first, then into the script's parameter
block under the same name, with its source:

```python
RAIL_W = 65.2        # outer width at the end, caliper, refs/rail_width.jpg
RAIL_T = 2.1         # wall thickness, caliper (stated by the user)
ARC_R = 345.0        # ASSUMED from the nominal wheel size; confirm with the test section
```

Mark assumptions as `ASSUMED` so the next session knows which numbers are soft, and list
them in the README.

## Measuring a reference mesh

```python
from studio import load_mesh, section, render
ref = load_mesh("refs/original.stl")
print(ref.extents, ref.bounds)                 # overall size and position
render(ref, "ref")                             # what is it, and how does it lie?
section(ref, "ref_y", axis="Y")                # profile to read dimensions from
outline = ref.section(plane_origin=ref.centroid, plane_normal=[0, 0, 1])
print(outline.bounds)                          # exact extents of that slice
```

Downloaded models often carry a licence that allows printing but not redistribution: note
the source and licence in the README, and keep such files in `refs/`.
