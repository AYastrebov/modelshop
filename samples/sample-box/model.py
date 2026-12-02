"""Small parts box with a press-on lid. The starter project bundled with modelshop.

Run: model.py -> out/body.*, out/lid.*, out/lid_fit_test.stl, previews in out/previews/
"""
from build123d import Axis, Pos, RectangleRounded, Rot, chamfer, extrude
from studio import Assembly, check, export, render, section

# ---- parameters (mm) ---------------------------------------------------------
WIDTH = 80.0         # outside, X
DEPTH = 55.0         # outside, Y
HEIGHT = 32.0        # body height without the lid
CORNER_R = 8.0       # outside corner radius
WALL = 1.6           # 4 perimeters with a 0.4 mm nozzle
FLOOR = 1.2          # 6 layers at 0.2 mm

LID_T = 1.6          # lid plate thickness
LIP_H = 5.0          # how far the lid's lip reaches into the body
LIP_W = 1.6          # lip wall thickness
FIT = 0.20           # clearance per side between lip and body: lower = tighter
EDGE = 0.6           # chamfer on the edges that touch the bed (hides elephant's foot)
# ------------------------------------------------------------------------------

INNER_W = WIDTH - 2 * WALL
INNER_D = DEPTH - 2 * WALL
INNER_R = CORNER_R - WALL


def slab(width: float, depth: float, radius: float, height: float):
    """A rounded rectangle extruded upwards from Z=0."""
    return extrude(RectangleRounded(width, depth, radius), height)


def make_body():
    """The box, open side up, sitting on the bed."""
    body = slab(WIDTH, DEPTH, CORNER_R, HEIGHT)
    body -= Pos(0, 0, FLOOR) * slab(INNER_W, INNER_D, INNER_R, HEIGHT)
    return chamfer(body.edges().group_by(Axis.Z)[0], EDGE)


def make_lid(lip_height: float = LIP_H):
    """The lid in print orientation: outer face on the bed, lip pointing up."""
    lip_w, lip_d, lip_r = INNER_W - 2 * FIT, INNER_D - 2 * FIT, INNER_R - FIT
    plate = chamfer(slab(WIDTH, DEPTH, CORNER_R, LID_T).edges().group_by(Axis.Z)[0], EDGE)
    lip = slab(lip_w, lip_d, lip_r, lip_height)
    lip -= slab(lip_w - 2 * LIP_W, lip_d - 2 * LIP_W, lip_r - LIP_W, lip_height)
    return plate + Pos(0, 0, LID_T) * lip


def make_fit_test():
    """Top 8 mm of the body: prints in a few minutes and settles FIT before the full box."""
    ring = slab(WIDTH, DEPTH, CORNER_R, 8.0) - slab(INNER_W, INNER_D, INNER_R, 8.0)
    return chamfer(ring.edges().group_by(Axis.Z)[0], EDGE)


if __name__ == "__main__":
    body, lid, fit_test = make_body(), make_lid(), make_fit_test()

    export(body, "body", note="1x, as exported, no supports")
    export(lid, "lid", note="1x, as exported (outer face down), no supports")
    export(fit_test, "lid_fit_test", formats=("stl",),
           note="optional: 8 mm ring of the body, to try the lid fit first")

    # the lid turned over and placed on the body, for the pictures only
    closed = {"body": body, "lid": Pos(0, 0, HEIGHT + LID_T) * Rot(180, 0, 0) * lid}
    render(closed, "assembly", views=("iso", "front"), colors={"lid": "#ff7800"})
    render(closed, "assembly_cut", views=("iso",), cut="Y", colors={"lid": "#ff7800"})
    section(closed, "fit_section", axis="Y")

    check(body, "body")
    check(lid, "lid")
    check(fit_test, "lid_fit_test")
    # the claims from SPEC.md: the lid drops in from above, rests on the rim,
    # has FIT of play sideways, and lifts off again without catching
    asm = Assembly(closed)
    asm.no_collision()
    asm.contact("body", "lid")
    asm.play("body", "lid", FIT)
    asm.motion("lid", translate=("Z", 0, LIP_H + 2))
