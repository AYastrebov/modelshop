"""The MCP face of modelshop.

A small set of tools in the "code mode" style: the agent edits Python files in a
project and executes them with `run`; everything CAD-specific is a Python API
(build123d plus the `studio` helpers) that it learns from `guide`, instead of
one MCP tool per operation.
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context, Image
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from PIL import Image as PILImage
from pydantic import Field

from . import auth, runner_client
from .api import store
from .config import VERSION, settings
from .store import MANIFEST, OUTCOMES, PRINTS, SPEC, StoreError, kind_of, now

INSTRUCTIONS = """\
modelshop is a home service for designing 3D-printable parts with code. Projects live on \
the server: you edit Python (build123d) scripts there with read_file/write_file/edit_file, \
execute them with `run` (which returns the output and rendered images of the geometry), and \
`publish` when a version is ready, so it shows up in the web UI.

Call `guide()` at the start of every session before doing anything else: it explains the \
project layout, the workflow, the `studio` helper API and the print-design rules. \
Nothing needs to be installed on the machine you run on.
"""

# Error text from build123d and the OCC kernel rarely says what to do next.
HINTS = [
    (r"Failed creating a (fillet|chamfer)|BRep_API: command not done|StdFail_NotDone",
     "The fillet/chamfer is too large for a neighbouring face, or the selection holds an edge you did not "
     "mean. Print len(edges), try `part.solid().max_fillet(edges)`, and fillet before cutting small features."),
    (r"No depth provided", "In algebra mode Hole/CounterBoreHole need an explicit depth=."),
    (r"Face can only be created with closed wires", "Close the outline: Polyline(..., close=True), or add the missing edge."),
    (r"cannot import name '\w+' from 'build123d'|has no attribute '(is_empty|drawing_view|SlotCurve|Drafting)'",
     "That name is from a newer build123d than the sandbox has. guide('build123d') lists the names that work here."),
    (r"No module named", "The sandbox has no network and cannot install packages: guide('packages')."),
    (r"Null TopoDS_Shape|Standard_NullObject|the shape has no solids",
     "An operation ran on an empty shape: an earlier cut removed everything, an intersection found no overlap, "
     "or an offset was larger than the part. Print .volume after each step to find where it becomes 0."),
    (r"'NoneType' object has no attribute", "A selection or an `a & b` intersection returned nothing. "
     "Print what the previous step produced before using it."),
    (r"sweep created an invalid|Sweep", "Split the path into pieces of 180 degrees or less, or loft through the same sections."),
    (r"not watertight", "fit() and Assembly need closed solids: check the part with len(part.solids()) and part.is_valid."),
    (r"list index out of range", "A selector returned fewer items than the index assumes: print len(...) of the selection."),
]
STOP_AFTER = 4

MAX_OUTPUT = 14_000
MAX_IMAGES = 8
MAX_EDGE = 1568

mcp = MCPServer("modelshop", instructions=INSTRUCTIONS, version=VERSION)


def _wrap(exc: StoreError) -> ToolError:
    return ToolError(str(exc))


def _base_url(ctx: Context | None) -> str:
    """The address this client used to reach us, so links work from its network."""
    if settings.public_url:
        return settings.public_url
    try:
        headers = ctx.headers or {}
        host = headers.get("x-forwarded-host") or headers.get("host")
        if host:
            return f"{headers.get('x-forwarded-proto', 'http')}://{host}"
    except Exception:
        pass
    return "http://localhost:8090"


def _agent_image(path: Path) -> Image:
    """Downscale an image to what a model can usefully see."""
    with PILImage.open(path) as img:
        img.load()
        photo = path.suffix.lower() in {".jpg", ".jpeg"}
        try:
            from PIL import ImageOps
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass
        img.thumbnail((MAX_EDGE, MAX_EDGE))
        buffer = io.BytesIO()
        if photo:
            img.convert("RGB").save(buffer, "JPEG", quality=85)
            return Image(data=buffer.getvalue(), format="jpeg")
        img.convert("RGBA" if img.mode in {"RGBA", "LA", "P"} else "RGB").save(buffer, "PNG", optimize=True)
        return Image(data=buffer.getvalue(), format="png")


def _clip(text: str, limit: int = MAX_OUTPUT) -> str:
    if len(text) <= limit:
        return text
    head, tail = limit // 5, limit - limit // 5
    return (f"{text[:head]}\n... [{len(text) - limit} characters omitted; the full log is in "
            f".studio/runs/<run id>/output.log] ...\n{text[-tail:]}")


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


# ---- guides ---------------------------------------------------------------

def _guide_topics() -> dict[str, Path]:
    return {p.stem: p for p in sorted(settings.guides.glob("*.md"))}


@mcp.tool(structured_output=False)
async def guide(
    topic: Annotated[str, Field(description="Guide name. 'start' lists all topics.")] = "start",
) -> str:
    """Read the modelshop instructions. Call guide() first in every session.

    'start' covers the workflow and lists the other topics (the spec, project layout, the
    studio helper API, build123d practice, the owner's printer, print-design
    rules, measuring from photos, documentation templates, installed packages).
    """
    topics = _guide_topics()
    if topic == "packages":
        packages = await runner_client.packages()
        body = topics["packages"].read_text(encoding="utf-8") if "packages" in topics else ""
        listing = "\n".join(packages) if packages else "(the runner did not answer)"
        return f"{body}\n\n## Installed in the runner\n\n```\n{listing}\n```\n"
    if topic not in topics:
        raise ToolError(f"no guide named {topic!r}. Topics: {', '.join(topics)}")
    text = topics[topic].read_text(encoding="utf-8")
    if topic == "printer":
        learned = store.calibration().strip()
        text += ("\n## Learned from test prints on this printer\n\n"
                 + (learned or "(nothing recorded yet; `log_print` adds to this list)") + "\n")
    return text


# ---- projects -------------------------------------------------------------

@mcp.tool(structured_output=False)
def list_projects() -> str:
    """List all projects with their status, tags and one-line description."""
    projects = store.list()
    if not projects:
        return "No projects yet. Create one with create_project."
    lines = []
    for p in projects:
        tags = f" [{', '.join(p['tags'])}]" if p["tags"] else ""
        lines.append(f"- {p['slug']}: {p['title']} ({p['status']}, {p['model_count']} models, "
                     f"updated {p['updated'][:10]}){tags}\n  {p['description']}".rstrip())
    return "\n".join(lines)


@mcp.tool(structured_output=False)
def create_project(
    slug: Annotated[str, Field(description="Folder name: lowercase letters, digits and '-', e.g. 'desk-cable-clip'")],
    title: Annotated[str, Field(description="Human title shown in the web UI")],
    description: Annotated[str, Field(description="One or two sentences: what the part is and what it is for")] = "",
    tags: Annotated[list[str], Field(description="A few lowercase tags, e.g. ['car', 'petg']")] = [],
) -> str:
    """Create an empty project with the standard layout (project.yaml, refs/, out/)."""
    try:
        store.create(slug, title, description, tags)
    except StoreError as exc:
        raise _wrap(exc)
    return (f"Created project {slug!r} with an empty {SPEC}. Next: fill in the spec with the user "
            f"(guide('spec')) before writing any geometry. Reference photos go to refs/.")


@mcp.tool(structured_output=False)
def get_project(
    project: Annotated[str, Field(description="Project slug")],
    ctx: Context,
) -> str:
    """Show a project: manifest, file tree, exported models, recent runs, and how to upload files."""
    try:
        detail = store.detail(project)
        manifest = store.read_text(project, MANIFEST)
    except StoreError as exc:
        raise _wrap(exc)
    base = _base_url(ctx)
    out = [f"# {detail['title']} ({project}, {detail['status']})",
           f"Web page: {base}/p/{project}", "", f"## {MANIFEST}", "```yaml", manifest.strip(), "```", "",
           "## Files"]
    for f in detail["files"]:
        out.append(f"{f['path']}  ({_size(f['size'])})")
    if not detail["files"]:
        out.append("(none)")
    out += ["", "## Models in out/"]
    for m in detail["models"]:
        dims = " x ".join(f"{d:g}" for d in m["dims"]) + " mm" if m["dims"] else "not measured"
        formats = ", ".join(f["format"] for f in m["files"])
        note = f" - {m['note']}" if m["note"] else ""
        out.append(f"- {m['name']} [{formats}] {dims}{note}")
    if not detail["models"]:
        out.append("(none yet)")
    out += ["", "## Recent runs"]
    for r in detail["runs"][:8]:
        out.append(f"- {r['id']}  exit {r['exit_code']}  {r['duration']} s  {r['label']}")
    if not detail["runs"]:
        out.append("(none)")
    spec = (detail.get("spec") or "").strip()
    out += ["", f"## {SPEC}"]
    if not spec:
        out.append(f"MISSING. Write it with the user before modelling: guide('spec').")
    else:
        unconfirmed = [line for line in spec.splitlines()
                       if line.startswith("|") and line.rstrip().rstrip("|").strip().lower().endswith(("no", "pending"))]
        out.append(f"{len(spec.splitlines())} lines; read it with read_file."
                   + (f" {len(unconfirmed)} measurements are not confirmed by the user yet." if unconfirmed else ""))
    prints = (detail.get("prints") or "")
    entries = ["## " + e.strip() for e in prints.split("\n## ")[1:]]
    out += ["", f"## {PRINTS} (print results, newest first)"]
    out += entries[:3] if entries else ["(no prints recorded; use log_print when the user reports one)"]
    if len(entries) > 3:
        out.append(f"... {len(entries) - 3} older entries in {PRINTS}")
    ticket = auth.make_ticket(project)
    out += ["", "## Moving binary files",
            "Upload a local file (photo, reference STL/STEP) from a shell, valid for 12 hours:",
            f"  curl -fsS -T <local-file> '{base}/api/upload/{ticket}/{project}/refs/<name>'",
            "Download any project file:",
            f"  curl -fsSO '{base}/api/dl/{auth.make_ticket(project, 'download')}/{project}/<path>'"]
    return "\n".join(out)


# ---- files ----------------------------------------------------------------

@mcp.tool(structured_output=False)
def read_file(
    project: Annotated[str, Field(description="Project slug")],
    path: Annotated[str, Field(description="Path inside the project, e.g. 'model.py' or 'refs/photo1.jpg'")],
    offset: Annotated[int, Field(description="First line to return, 1-based", ge=1)] = 1,
    limit: Annotated[int, Field(description="Maximum number of lines", ge=1, le=5000)] = 800,
) -> list[Any]:
    """Read a text file, or look at an image (photos and renders come back as pictures).

    Meshes and STEP files are binary: inspect those from a `run` script instead.
    """
    try:
        file = store.resolve(project, path)
        if not file.is_file():
            raise StoreError(f"no such file: {path}", 404)
        if kind_of(path) == "image" and file.suffix.lower() != ".svg":
            return [f"{path} ({_size(file.stat().st_size)})", _agent_image(file)]
        text = store.read_text(project, path)
    except StoreError as exc:
        raise _wrap(exc)
    lines = text.splitlines()
    chunk = lines[offset - 1: offset - 1 + limit]
    body = "\n".join(chunk)
    if offset > 1 or offset - 1 + limit < len(lines):
        body += f"\n\n[lines {offset}-{offset - 1 + len(chunk)} of {len(lines)}]"
    return [body]


@mcp.tool(structured_output=False)
def write_file(
    project: Annotated[str, Field(description="Project slug")],
    path: Annotated[str, Field(description="Path inside the project; folders are created as needed")],
    content: Annotated[str, Field(description="The whole new content of the file")],
) -> str:
    """Create or overwrite a text file in a project (scripts, README.md, PRINTING.md, project.yaml)."""
    try:
        target = store.write_text(project, path, content)
    except StoreError as exc:
        raise _wrap(exc)
    return f"Wrote {path} ({len(content.splitlines())} lines, {_size(target.stat().st_size)})."


@mcp.tool(structured_output=False)
def edit_file(
    project: Annotated[str, Field(description="Project slug")],
    path: Annotated[str, Field(description="Path inside the project")],
    old_string: Annotated[str, Field(description="Exact text to replace; must be unique unless replace_all")],
    new_string: Annotated[str, Field(description="Replacement text")],
    replace_all: Annotated[bool, Field(description="Replace every occurrence")] = False,
) -> str:
    """Replace text in a file. Prefer this over write_file for changing parameters and small fixes."""
    try:
        count = store.edit_text(project, path, old_string, new_string, replace_all)
    except StoreError as exc:
        raise _wrap(exc)
    return f"Edited {path}: {count} replacement{'s' if count != 1 else ''}."


# ---- execution ------------------------------------------------------------

@mcp.tool(structured_output=False)
async def run(
    project: Annotated[str, Field(description="Project slug")],
    script: Annotated[str | None, Field(description="A .py file in the project to execute, e.g. 'model.py'")] = None,
    code: Annotated[str | None, Field(description="Inline Python to execute instead of a script file")] = None,
    args: Annotated[list[str], Field(description="Command-line arguments for the script")] = [],
    timeout: Annotated[int, Field(description="Seconds before the run is killed", ge=5, le=1800)] = 300,
) -> list[Any]:
    """Execute Python in the server sandbox, with the project folder as the working directory.

    Give either `script` (a file you wrote with write_file) or `code` (inline, for
    quick measurements, inspecting a reference mesh, listing or moving files,
    reading API docs with help()). The sandbox has build123d, trimesh, numpy,
    scipy, shapely, matplotlib and the `studio` helpers, and no network access.

    Returns the exit code, the combined stdout/stderr, and every image produced
    with studio.render(), studio.section() or studio.attach(), so you can look at
    the geometry. Always look at the renders before telling the user a part is done.
    """
    if bool(script) == bool(code):
        raise ToolError("give exactly one of `script` or `code`")
    try:
        store.project_dir(project)
        result = await runner_client.run(project, script=script, code=code, args=args, timeout=timeout)
    except StoreError as exc:
        raise _wrap(exc)

    if result["timed_out"]:
        status = f"TIMED OUT after {result['timeout']} s (killed)"
    else:
        status = f"exit code {result['exit_code']}"
    header = f"{status}, {result['duration']} s, run {result['id']}"
    output = result["output"].strip() or "(no output)"
    notes = []
    summary = next((e for e in reversed(result["events"]) if e.get("type") == "summary"), {})
    failing = result["exit_code"] != 0 or summary.get("failed", 0) > 0
    if result["exit_code"] != 0:
        hints = [hint for pattern, hint in HINTS if re.search(pattern, result["output"])]
        if hints:
            notes.append("Hints:\n" + "\n".join(f"- {h}" for h in hints[:3]))
    if failing:
        label = script or "inline code"
        streak = 0
        for past in store.runs(project, limit=STOP_AFTER + 2):
            if past["label"] != label or not (past["exit_code"] != 0 or past["failed"]):
                break
            streak += 1
        if streak >= STOP_AFTER:
            notes.append(
                f"STOP: {streak} runs of {label} in a row have failed. Further attempts at the same approach "
                "rarely succeed. Tell the user what fails (quote the failing line), what you tried, and the "
                "options you see: a different construction, a relaxed requirement, or a measurement to recheck. "
                "Continue when they have chosen.")
    content: list[Any] = [f"{header}\n\n{_clip(output)}" + ("\n\n" + "\n\n".join(notes) if notes else "")]

    images = [e for e in result["events"] if e.get("type") == "image"]
    seen: set[str] = set()
    shown = 0
    for event in reversed(images):                 # the last render of each file wins
        if event["path"] in seen:
            continue
        seen.add(event["path"])
        if shown >= MAX_IMAGES:
            continue
        try:
            file = store.resolve(project, event["path"])
            picture = _agent_image(file)
        except Exception as exc:
            content.append(f"[could not attach {event['path']}: {exc}]")
            continue
        content.append(f"{event['path']}: {event.get('caption', '')}")
        content.append(picture)
        shown += 1
    if len(seen) > shown:
        content.append(f"[{len(seen) - shown} more images were produced; view them with read_file]")
    return content


@mcp.tool(structured_output=False)
def log_print(
    project: Annotated[str, Field(description="Project slug")],
    model: Annotated[str, Field(description="Which exported model was printed, e.g. 'lid_fit_test'")],
    outcome: Annotated[str, Field(description="ok, too_tight, too_loose, broke, print_failed or other")],
    notes: Annotated[str, Field(description="What the user observed, in their words, with numbers where they gave any")],
    parameters: Annotated[str, Field(description="The parameter values that printed this, e.g. 'FIT=0.20, WALL=1.6, PETG'")] = "",
    lesson: Annotated[str, Field(description="A finding that holds for this printer and material beyond this project, e.g. 'PETG press fit needs 0.25 mm per side'. Leave empty if there is none.")] = "",
) -> str:
    """Record the result of a real print. Call it whenever the user reports how a print went, before changing the model.

    The entry goes to the project's PRINTS.md, which every later session sees in
    get_project. A `lesson` is also added to the printer notes that
    guide('printer') returns, so other projects start from it.
    """
    if outcome not in OUTCOMES:
        raise ToolError(f"outcome must be one of: {', '.join(sorted(OUTCOMES))}")
    try:
        entry = store.log_print(project, model, outcome, notes, parameters, lesson)
    except StoreError as exc:
        raise _wrap(exc)
    return f"Recorded in {PRINTS}:\n\n{entry}" + ("\nThe lesson was added to the printer notes." if lesson.strip() else "")


@mcp.tool(structured_output=False)
async def publish(
    project: Annotated[str, Field(description="Project slug")],
    message: Annotated[str, Field(description="What changed in this version, one line")],
    ctx: Context,
    cover: Annotated[str | None, Field(description="Image to use as the gallery cover, e.g. 'out/previews/assembly.png'")] = None,
) -> str:
    """Mark the current state as a finished version: it is committed and shown as published in the web UI.

    It refuses unless the last run backs it: the script ran after the last edit
    and did not crash, every exported part went through check(), no claim fails,
    every warning is fixed or accepted with a reason, and no measurement in
    SPEC.md is still pending. README.md must describe the part. Publishing measures every model in out/, commits
    the sources to the project's git history, and returns the page link to give
    to the user.
    """
    try:
        detail = store.detail(project)
        problems = []
        if not detail["models"]:
            problems.append("out/ has no models (stl, 3mf or step)")
        if not (detail["readme"] or "").strip():
            problems.append("README.md is missing")
        # Projects made here start with a spec and must show their checks; folders imported
        # from elsewhere have neither and are published as they are.
        if detail.get("spec") is not None or (settings.projects / project / "out" / "report.json").is_file():
            problems += store.verification(project)
            unconfirmed = [line for line in (detail.get("spec") or "").splitlines()
                           if line.startswith("|") and line.rstrip().rstrip("|").strip().lower() == "pending"]
            if unconfirmed:
                problems.append(f"{len(unconfirmed)} measurements in SPEC.md are still pending the user's confirmation")
        if problems:
            raise ToolError("Not published:\n- " + "\n- ".join(problems))
        index_run = await runner_client.index(project, cover=True)
        store.update_manifest(project, status="published", published_at=now(), cover=cover)
        commit = store.commit(project, message)
        summary = store.summary(project)
    except StoreError as exc:
        raise _wrap(exc)
    lines = [f"Published {project}: {summary['model_count']} models."]
    lines.append(f"Commit {commit}." if commit else "Sources unchanged since the last commit.")
    if index_run["exit_code"] != 0:
        lines.append("Warning: measuring the models failed:\n" + _clip(index_run["output"], 2000))
    lines.append(f"Page: {_base_url(ctx)}/p/{project}")
    return "\n".join(lines)


def build_app():
    """The ASGI app for the MCP endpoint, to be mounted by the main app."""
    # Access is controlled by the bearer token, not by Host/Origin allowlists: the
    # service is reached under several names (IP address, local name, VPN name, public domain).
    security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    return mcp.streamable_http_app(
        streamable_http_path="/", stateless_http=True, json_response=True,
        transport_security=security, max_request_body_size=16 * 1024 * 1024)
