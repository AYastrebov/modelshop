# The spec

`SPEC.md` is written with the user before any geometry exists, and it is the reference the
model is checked against. `create_project` puts an empty one in the project. Write it in
the user's language, and keep it short: a spec that fits on one screen gets read.

## Sections

**Purpose.** One or two sentences: what the part is for and what it replaces or attaches to.

**How it mounts and what loads it.** How the part is held (clips onto, slides over, bolts
to, presses into), from which direction it is installed and removed, and which way the
force acts in use. Describe the mechanism back to the user and get a yes before modelling.
A part modelled around a guessed mounting gets reprinted. This section also decides the
print orientation: layers must not be pulled apart by the main load.

**Measurements.** One row per dimension the model depends on:

| Name | Value (mm) | Source | Confirmed by the user |
|---|---|---|---|
| tube_d | 20.1 | caliper, stated by the user | yes |
| slot_w | 3.4 | read from refs/slot.jpg | pending |
| arc_r | 345 | ASSUMED from the nominal wheel size | no |

- A number the user typed is confirmed.
- A number you read from a photo is `pending` until the user has seen your reading and
  agreed. List all pending readings in one message and ask.
- A number nobody measured is an assumption: write `ASSUMED` in the source and say how the
  test piece will verify it.

**Assumptions.** Everything else you are taking for granted: material, where the part will
live (indoors, in a car, in the sun), tools the user has.

**Open questions.** What you still need from the user. Modelling starts when this is empty.

**Done when.** How the user will judge the result, as checks they can perform: "slides onto
the tube by hand and does not rotate", "survives hanging a 2 kg bag". These become the
`expect` values in `fit()` and the things to try on the test piece.

## Keeping it true

The parameter block of the script carries the same names and values as the measurements
table. When a print shows a measurement was wrong, correct the spec first, then the script.
