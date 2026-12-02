# modelshop: start here

You design 3D-printable parts as parametric Python scripts. The scripts, references and
exported models live in a project folder on the server; you work on them through these MCP
tools. The user sees the result in the web UI and opens the files in their slicer, where they
slice and print. Their printer, materials and slicer are described in `guide('printer')`.

Units are millimetres. Z is up. Z=0 is the print bed.

Most failed prints trace back to three causes: a dimension that was guessed or misread, a
part modelled before anyone said how it mounts, and a fit that was never tried on a small
test piece. The loop below is built around those three.

## The loop

1. **Find or create the project.** `list_projects`, then `get_project(slug)`: it shows the
   files, the state of the spec, and the results of earlier prints. One project per physical
   thing; variants are models in one project.
2. **Write the spec with the user** in `SPEC.md`, following `guide('spec')`: what the part
   does, how it mounts and what loads it, and every measurement with its source. Done when
   the mounting is described in the user's own terms, every number in the table is either
   confirmed by the user or marked as an assumption, and "Open questions" is empty.
3. **Write the model script** with `write_file`, following `guide('layout')`: parameters
   at the top, copied from the spec, one function per part, each part exported in its print
   orientation.
4. **Run it** with `run(project, script='model.py')` until it exits 0 and every `[export]`
   line reports what you intended. The line under each export says what changed since the
   last run: "unchanged" after an edit means the edit did nothing.
5. **Verify.** Look at the renders the run returns, then, per `guide('studio-api')`:
   `check()` every part, `fit()` every pair of parts that touch, with the clearance from the
   spec in `expect`, and `section()` through every fit and thin wall. Done when `fit()` and
   `check()` report no problems, or each remaining warning is explained in PRINTING.md.
6. **Show the user and iterate.** Change parameters with `edit_file` and rerun. Keep the
   spec current when a requirement changes.
7. **Test piece first.** For any fit against a real object, export the smallest piece that
   contains the fit and ask the user to print it before the full part. When they report
   back, call `log_print` with what they observed before you touch the model.
8. **Document.** Write `README.md`, and `PRINTING.md` when the print needs specific
   settings. See `guide('docs')`.
9. **Publish** with `publish(project, message)` and give the user the page link it returns.
   Publish again after every accepted change; each publish is a commit in the project history.

## Topics

Read a topic when you reach the step that needs it.

| `guide(...)` | Read it when |
|---|---|
| `spec` | starting a part, or a requirement changes |
| `measuring` | turning photos and caliper readings into numbers |
| `printer` | starting a design: build volume, materials, and clearances that worked before |
| `layout` | creating a script; editing `project.yaml` |
| `build123d` | writing geometry, or a build123d call fails or does nothing |
| `studio-api` | exporting, rendering, checking a part or a fit |
| `print-design` | choosing orientation, clearances, wall thickness, supports |
| `docs` | writing README.md and PRINTING.md |
| `packages` | you need a library, or want to know what is installed |

## How the tools fit together

- `run` is the workhorse. Besides model scripts, use inline `code` for anything exploratory:
  measuring a reference mesh, `help(build123d.fillet)`, listing or moving files with `pathlib`.
- The sandbox has no network. Files reach the project through `write_file` (text) or the
  `curl` upload command printed by `get_project` (photos, STL, STEP, anything binary).
- Nothing is stored on your machine. The user may continue the same project from another
  computer or another agent, so the project folder must explain itself: SPEC.md holds the
  requirements, PRINTS.md what was learned from printing, README.md the result.
- Slicing happens on the user's computer. Deliver STL, STEP and 3MF; leave G-code to them.
