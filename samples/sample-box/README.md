# Sample parts box

A small box with a press-on lid, bundled with modelshop as a starting point. It shows the
whole loop on a part that prints in under an hour: parameters at the top of the script, one
function per part, exports in print orientation, renders, a section through the fit, and a
printability check.

![assembly](out/previews/assembly.png)

## Parts

| Model | Qty | What it is |
|---|---|---|
| `body` | 1 | The box, 80 x 55 x 32 mm outside |
| `lid` | 1 | Lid with a 5 mm lip that presses into the body |
| `lid_fit_test` | 1 | Optional: the top 8 mm of the body, for trying the lid fit first |

## The fit

The lid's lip is smaller than the body opening by `FIT` on every side (0.2 mm by default).
The section below is cut through the middle of the closed box; the gap between lip and wall
is that clearance.

![section](out/previews/fit_section.png)

## Changing it

Everything is set in the parameter block of `model.py`:

- `WIDTH`, `DEPTH`, `HEIGHT`: outside size of the body.
- `FIT`: make it smaller if the lid is loose, larger if it does not go on.
- `WALL`, `FLOOR`, `LID_T`: thicknesses, in multiples of the line width and layer height.

Ask your agent, for example: "In the sample-box project, make the box 120 mm wide and 20 mm
tall, then show me the renders."
