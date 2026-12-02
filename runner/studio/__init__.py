"""studio: helpers for modelling scripts that run inside modelshop.

Everything is in millimetres, Z is up, and Z=0 is the print bed.

    from studio import export, render, section, check, attach, to_mesh, load_mesh

    export(part, "bracket", note="print flat, no supports")   # out/bracket.stl + .step
    render(part, "bracket")                                   # out/previews/bracket.png
    section(part, "bracket_section", axis="Y")                # 2D cut with a mm grid
    check(part)                                               # printability report

Images made by render(), section() and attach() are returned to the agent with
the run result. The API reference is in the `studio-api` guide.
"""
from ._core import OUT, PREVIEWS, attach, load_mesh, to_mesh
from ._export import export, export_3mf
from ._render import render, section
from ._check import check

__all__ = [
    "OUT", "PREVIEWS", "attach", "check", "export", "export_3mf",
    "load_mesh", "render", "section", "to_mesh",
]
