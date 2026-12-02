# README.md and PRINTING.md

Both are rendered on the project page and read by the user, often on a phone next to the
printer. Write them in the language the user writes to you in. State facts once; the model
list on the page already shows each file's size and note.

## README.md

```markdown
# <Title>

<Two or three sentences: what it is, what it fits, how it mounts.>

![assembly](out/previews/assembly.png)

## Parts

| Model | Qty | What it is |
|---|---|---|
| `bracket` | 1 | Main bracket |
| `test_fit_ring` | 1 | 12 mm slice for checking the fit before the full print |

## Assembly

<Numbered steps, with the hardware needed: 2x M5x16, zip tie, glue.>

## Dimensions and assumptions

<The measurements the model is built on and where they came from. List anything ASSUMED
and how the user can verify it.>

## Changing it

<Which parameters in model.py to edit for the likely adjustments: fit too tight, other
tube diameter, longer variant.>

## Sources

<Reference models with author, link and licence.>
```

Relative image links work: `out/previews/x.png`, `refs/photo.jpg`.

## PRINTING.md

Write it when the result depends on settings the default profile would get wrong. Name
settings as the user's slicer shows them, and list only the ones that differ from the stock
profile, each with its reason.

```markdown
# Printing: <Title>

Printer: <model>, 0.4 mm nozzle. Start from the stock 0.20 mm profile for the material.

## Parts

| File | Material | Orientation | Supports | Brim | Notes |
|---|---|---|---|---|---|
| `bracket.stl` | PETG | as exported | none | 5 mm | keep the seam on the back |

## Settings that differ from the profile

| Setting | Value | Why |
|---|---|---|
| Wall loops | 4 | the clip arm must be solid |

## After printing

<Support removal, inserts, test-fit steps.>
```
