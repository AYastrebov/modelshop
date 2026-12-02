# Spec: Sample parts box

## Purpose

A small box with a lid for screws and other loose parts on a workbench. It doubles as the
example project for modelshop.

## How it mounts and what loads it

The lid is pressed on from above by hand and lifted off the same way. A lip on the
underside of the lid sits inside the box opening and keeps the lid from sliding. Nothing
loads the parts beyond handling, so both print flat on the bed with no supports.

## Measurements

| Name | Value (mm) | Source | Confirmed by the user |
|---|---|---|---|
| WIDTH x DEPTH x HEIGHT | 80 x 55 x 32 | chosen, no mating object | yes |
| FIT | 0.20 | usual sliding fit for a 0.4 mm nozzle | ASSUMED, verify with `lid_fit_test` |

## Assumptions

PLA or PETG, 0.4 mm nozzle, 0.2 mm layers, used indoors.

## Open questions

None.

## Done when

- The lid goes on by hand and does not fall off when the box is turned over and shaken lightly.
- The claims in `model.py` pass: no collision, the lid rests on the rim, 0.2 mm of play in
  X and Y, and the lid lifts off without catching.
