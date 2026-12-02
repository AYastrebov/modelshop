# Printing: sample parts box

Any FDM printer, 0.4 mm nozzle, 0.2 mm layers, PLA or PETG. The default profile is fine.

| File | Orientation | Supports | Notes |
|---|---|---|---|
| `body.stl` | as exported, open side up | none | |
| `lid.stl` | as exported, outer face on the bed | none | do not flip it: the lip would need supports |
| `lid_fit_test.stl` | as exported | none | optional; print it with the lid to check the fit |

If the lid is too tight or too loose, change `FIT` in `model.py` by 0.05 mm and print the
lid again; the body does not change.
