# Designing for FDM printing

The numbers here assume a 0.4 mm nozzle and 0.2 mm layers; `guide('printer')` has the user's
actual build volume, nozzle and materials, and wins where it differs. Ask when a part's
material matters (outdoor, engine bay, flexible, food).

## Orientation decides everything

Choose the print orientation first and model the part in it, on Z=0.

- **Strength**: layers split apart under tension across them. Lay the part so the main load
  runs along the layers: hooks, clips, handles and snap arms print lying down.
- **Surface**: the face on the bed is flat and takes the plate texture; the top face shows
  layer lines on shallow slopes. Put the visible face up or vertical.
- **Supports**: prefer an orientation and a shape that need none.
- Export in that orientation and write in the export `note` and PRINTING.md that the user
  should keep it: a slicer's auto-orient lays tall parts down.

## Shapes that print without supports

| Feature | Rule |
|---|---|
| Overhang | Up to 45 deg from vertical prints clean; 45-60 deg prints rough. Beyond that, redesign. |
| Bottom edges | Chamfer (0.4-1 mm), not fillet: a fillet starts horizontal. A chamfer also hides elephant's foot. |
| Horizontal holes | Fine up to about 6 mm. Larger: use a teardrop or flat-roofed hole. |
| Bridges | Flat spans up to about 20 mm between two supports print acceptably; longer ones sag. |
| Roofs over pockets | Give the pocket a 45 deg roof, or split the part so the pocket opens upward. |
| Counterbore under a ceiling | Add a one-layer sacrificial bridge, or chamfer the step at 45 deg. |

When a pocket's ceiling would be a long bridge, a flat face with a shallow locating groove
often does the job better than a recess.

## Dimensions that depend on the process

| What | Value |
|---|---|
| Wall thickness | Multiples of 0.4 mm line width: 1.2 minimum, 1.6-2.4 for structural walls |
| Floor / roof | Multiples of 0.2 mm; 0.8-1.2 minimum |
| Smallest positive feature | 0.8 mm (two lines); embossed text 0.6 mm stroke, 0.6-0.8 mm tall |
| Sliding fit (removable parts) | 0.2-0.3 mm per side |
| Loose fit (drop-in, cups in a tray) | 0.4-0.5 mm per side |
| Press fit | 0.0-0.1 mm per side, and expect to tune it with a test piece |
| Holes | Print 0.1-0.2 mm undersize: add 0.2 mm to the diameter for bolts |
| Bolt clearance holes | M3 3.4, M4 4.5, M5 5.5 mm |
| Heat-set insert holes | M3 4.0 x 5.7 deep, M4 5.6 x 8.1, M5 6.4 x 9.5 mm (check the insert's datasheet) |
| Snap-fit arm | At least 5x longer than thick, root filleted, printed lying down |
| Inlaid second colour | 0.6 mm deep in the base, proud 0.6-0.8 mm; both multiples of the layer height |

Keep every clearance as a named parameter (`FIT`, `LOCK_FIT`) so one edit retunes it after a
test print.

## Fits against real objects

Anything that must match a physical object gets a **test piece** first: the thinnest slice
of the model that contains the fit (a 12 mm ring of a sleeve, one clip, the socket without
the body). It prints in minutes and settles the clearance before a multi-hour print. Export
it as its own model, and tell the user what to check when they try it.

## Size and splitting

Parts longer than the bed need its diagonal (flat parts only) or a split.
Split along a face that prints flat on the bed, and join with a dovetail, pins with
0.2 mm clearance, or bolts. `check()` reports parts that exceed the build volume.

## Material notes

- **PLA**: stiff, easy, softens around 55 C: indoors only, never inside a car.
- **PETG**: tougher, slightly flexible, good to about 70 C, outdoor-safe; strings, and bonds
  hard to smooth PEI (use the textured plate).
- **ASA/ABS**: for cars and sun; warps, so add generous chamfers and avoid large flat bases
  with sharp corners.
- **TPU**: gaskets and bumpers; walls of 1.2 mm and up, no fine detail.
