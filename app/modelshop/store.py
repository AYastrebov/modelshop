"""Projects on disk. The folder tree is the source of truth; nothing is cached."""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
MANIFEST = "project.yaml"
HIDDEN_DIRS = {".git", ".studio", "__pycache__", ".venv", "node_modules"}
HIDDEN_FILES = {".DS_Store", ".gitignore"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
MODEL_EXT = {".stl": "stl", ".3mf": "3mf", ".step": "step", ".stp": "step"}
TEXT_EXT = {".py", ".md", ".txt", ".yaml", ".yml", ".json", ".toml", ".csv", ".svg", ".scad", ".cfg", ".ini"}
GITIGNORE = "out/\n.studio/\n__pycache__/\n.venv/\n.DS_Store\n"
MAX_TEXT = 2_000_000
SPEC = "SPEC.md"
PRINTS = "PRINTS.md"
SPEC_TEMPLATE = """# Spec: {title}

<!-- Fill this in with the user BEFORE modelling. guide('spec') explains each section. -->

## Purpose

## How it mounts and what loads it

## Measurements

| Name | Value (mm) | Source | Confirmed by the user |
|---|---|---|---|

## Assumptions

## Open questions

## Done when
"""
OUTCOMES = {"ok", "too_tight", "too_loose", "broke", "print_failed", "other"}


class StoreError(Exception):
    """A problem the caller can fix; the message is shown to agents and users."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _stamp(value: Any) -> str | None:
    """YAML turns bare timestamps into datetime objects; the API speaks ISO strings."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat(timespec="seconds")
    return str(value)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def kind_of(path: str) -> str:
    name = path.lower()
    if name.endswith(".gcode.3mf"):
        return "other"
    suffix = PurePosixPath(name).suffix
    if suffix in IMAGE_EXT:
        return "image"
    if suffix in MODEL_EXT:
        return "model"
    if suffix in TEXT_EXT:
        return "text"
    return "other"


class Store:
    def __init__(self, root: Path):
        self.root = root

    # ---- paths -----------------------------------------------------------

    def project_dir(self, slug: str) -> Path:
        if not SLUG.match(slug or ""):
            raise StoreError(
                f"bad project slug {slug!r}: lowercase letters, digits and '-', up to 63 characters")
        path = self.root / slug
        if not (path / MANIFEST).is_file():
            raise StoreError(f"no such project: {slug}", 404)
        return path

    def resolve(self, slug: str, rel: str, *, writable: bool = False) -> Path:
        """Map a project-relative path to a real one, refusing anything outside the project."""
        project = self.project_dir(slug)
        rel = (rel or "").strip()
        pure = PurePosixPath(rel)
        if not rel or pure.is_absolute() or ".." in pure.parts or "\\" in rel or "\x00" in rel:
            raise StoreError(f"bad path {rel!r}: give a path relative to the project root")
        if writable and pure.parts[0] in {".git", ".studio"}:
            raise StoreError(f"{pure.parts[0]}/ is managed by modelshop and cannot be written")
        path = (project / pure).resolve()
        if not path.is_relative_to(project.resolve()):
            raise StoreError(f"path escapes the project: {rel!r}")
        return path

    # ---- manifest --------------------------------------------------------

    def read_manifest(self, slug: str) -> dict[str, Any]:
        path = self.project_dir(slug) / MANIFEST
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise StoreError(f"{slug}/{MANIFEST} is not valid YAML: {exc}") from exc
        if not isinstance(data, dict):
            raise StoreError(f"{slug}/{MANIFEST} must be a mapping")
        return data

    def write_manifest(self, slug: str, data: dict[str, Any]) -> None:
        path = self.root / slug / MANIFEST
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")

    def update_manifest(self, slug: str, **changes: Any) -> dict[str, Any]:
        data = self.read_manifest(slug)
        for key, value in changes.items():
            if value is None:
                continue
            if key == "tags":
                value = [str(t).strip() for t in value if str(t).strip()]
            if key == "status" and value not in {"draft", "published"}:
                raise StoreError("status must be 'draft' or 'published'")
            if key == "cover" and value:
                if not self.resolve(slug, value).is_file():
                    raise StoreError(f"cover file not found: {value}")
            data[key] = value
        self.write_manifest(slug, data)
        return data

    # ---- listing ---------------------------------------------------------

    def slugs(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(p.name for p in self.root.iterdir()
                      if SLUG.match(p.name) and (p / MANIFEST).is_file())

    def walk(self, slug: str) -> list[dict[str, Any]]:
        project = self.project_dir(slug)
        entries = []
        stack = [project]
        while stack:
            folder = stack.pop()
            for child in sorted(folder.iterdir()):
                if child.is_symlink():
                    continue
                if child.is_dir():
                    if child.name not in HIDDEN_DIRS:
                        stack.append(child)
                elif child.name not in HIDDEN_FILES:
                    stat = child.stat()
                    rel = child.relative_to(project).as_posix()
                    entries.append({"path": rel, "size": stat.st_size,
                                    "mtime": _iso(stat.st_mtime), "kind": kind_of(rel)})
        entries.sort(key=lambda e: e["path"])
        return entries

    def _models(self, slug: str, files: list[dict[str, Any]]) -> list[dict[str, Any]]:
        index: dict[str, Any] = {}
        index_path = self.root / slug / "out" / "models.json"
        if index_path.is_file():
            try:
                index = json.loads(index_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                index = {}
        groups: dict[str, list[dict[str, Any]]] = {}
        for entry in files:
            path = PurePosixPath(entry["path"])
            if entry["kind"] != "model" or path.parts[0] != "out" or path.name.startswith("_"):
                continue
            stem = path.with_suffix("").relative_to("out").as_posix()
            groups.setdefault(stem, []).append(
                {"path": entry["path"], "format": MODEL_EXT[path.suffix.lower()], "size": entry["size"]})
        order = {"3mf": 0, "stl": 1, "step": 2}
        models = []
        for name in sorted(groups, key=lambda n: (list(index).index(n) if n in index else 10**6, n)):
            group = sorted(groups[name], key=lambda f: order[f["format"]])
            meta = index.get(name, {})
            viewable = [f for f in group if f["format"] in {"stl", "3mf"}]
            # multi-part 3MF shows the parts in colour; a plain part views faster as STL
            view = next((f for f in viewable if f["format"] == "3mf" and meta.get("parts")), None) \
                or next((f for f in viewable if f["format"] == "stl"), None) \
                or (viewable[0] if viewable else None)
            models.append({
                "name": name,
                "note": meta.get("note"),
                "files": group,
                "view_path": view["path"] if view else None,
                "dims": meta.get("dims"),
                "volume_cm3": meta.get("volume_cm3"),
            })
        return models

    def _previews(self, files: list[dict[str, Any]]) -> list[str]:
        images = [f for f in files if f["kind"] == "image" and f["path"].startswith("out/")]
        images.sort(key=lambda f: f["mtime"], reverse=True)
        return [f["path"] for f in images]

    def summary(self, slug: str, files: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        manifest = self.read_manifest(slug)
        files = self.walk(slug) if files is None else files
        previews = self._previews(files)
        cover = manifest.get("cover")
        if not cover or not any(f["path"] == cover for f in files):
            # a shaded render makes a better card than a section drawing
            renders = [p for p in previews if "section" not in p.rsplit("/", 1)[-1].lower()]
            cover = (renders or previews or [None])[0]
        updated = max((f["mtime"] for f in files), default=_stamp(manifest.get("created")) or now())
        return {
            "slug": slug,
            "title": str(manifest.get("title") or slug),
            "description": str(manifest.get("description") or ""),
            "tags": [str(t) for t in manifest.get("tags") or []],
            "status": manifest.get("status") if manifest.get("status") in {"draft", "published"} else "draft",
            "created": _stamp(manifest.get("created")) or updated,
            "updated": updated,
            "published_at": _stamp(manifest.get("published_at")),
            "cover": cover,
            "model_count": len(self._models(slug, files)),
        }

    def list(self) -> list[dict[str, Any]]:
        items = []
        for slug in self.slugs():
            try:
                items.append(self.summary(slug))
            except StoreError:
                continue
        items.sort(key=lambda p: p["updated"], reverse=True)
        return items

    def detail(self, slug: str) -> dict[str, Any]:
        manifest = self.read_manifest(slug)
        files = self.walk(slug)
        project = self.root / slug
        ref_dirs = [str(d).strip("/") for d in manifest.get("refs_dirs") or ["refs"]]

        def text(name: str) -> str | None:
            path = project / name
            return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None

        return {
            **self.summary(slug, files),
            "readme": text("README.md"),
            "printing": text("PRINTING.md"),
            "report": self.report(slug),
            "spec": text(SPEC),
            "prints": text(PRINTS),
            "models": self._models(slug, files),
            "previews": self._previews(files),
            "refs": [f for f in files if any(f["path"].startswith(d + "/") for d in ref_dirs)],
            "files": files,
            "runs": self.runs(slug),
            "history": self.history(slug),
        }

    def runs(self, slug: str, limit: int = 20) -> list[dict[str, Any]]:
        runs_dir = self.root / slug / ".studio" / "runs"
        if not runs_dir.is_dir():
            return []
        runs = []
        for run in sorted(runs_dir.iterdir(), reverse=True)[:limit]:
            try:
                data = json.loads((run / "result.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            run = {k: data.get(k) for k in ("id", "started", "duration", "exit_code", "label")}
            summary = next((e for e in reversed(data.get("events") or []) if e.get("type") == "summary"), None)
            run["failed"] = (summary or {}).get("failed", 0)
            runs.append(run)
        return runs

    def report(self, slug: str) -> dict[str, Any] | None:
        """What the last run verified (out/report.json), for the project page."""
        path = self.root / slug / "out" / "report.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return {
            "time": _iso(data["time"]) if isinstance(data.get("time"), (int, float)) else None,
            "crashed": bool(data.get("crashed")),
            "counts": data.get("counts") or {},
            "claims": [{"id": c.get("id", ""), "ok": bool(c.get("ok")), "value": c.get("value"),
                        "expected": c.get("expected") or "", "detail": c.get("detail") or ""}
                       for c in data.get("claims") or []],
            "checks": [{"name": c.get("name", ""), "warnings": c.get("warnings") or []}
                       for c in data.get("checks") or []],
        }

    def verification(self, slug: str) -> list[str]:
        """Reasons the latest run does not back a publish. Empty means it does."""
        project = self.project_dir(slug)
        path = project / "out" / "report.json"
        if not path.is_file():
            return ["no verification report: run the model script, with check() on every part "
                    "and fit() or Assembly claims on everything that mates"]
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return ["out/report.json is unreadable: run the model script again"]
        counts = report.get("counts", {})
        problems = []
        scripts = [f for f in project.glob("**/*.py")
                   if not any(part in HIDDEN_DIRS for part in f.relative_to(project).parts)]
        if scripts and max(f.stat().st_mtime for f in scripts) > path.stat().st_mtime + 1:
            problems.append("a script changed after the last run: run it again so the checks describe this version")
        if report.get("crashed"):
            problems.append("the last run stopped on an error")
        if counts.get("failed"):
            failing = [c["id"] for c in report.get("claims", []) if not c.get("ok")]
            problems.append(f"{counts['failed']} failing claims: " + "; ".join(failing[:5]))
        if counts.get("open_warnings"):
            problems.append(f"{counts['open_warnings']} open warnings: fix them, or accept each with a reason "
                            "in check(..., accept={code: reason})")
        if not counts.get("checked") and not counts.get("claims"):
            problems.append("nothing was checked: the run exported models without check(), fit() or claims")
        elif counts.get("unchecked"):
            problems.append("exported without check(): " + ", ".join(counts["unchecked"]))
        return problems

    # ---- files -----------------------------------------------------------

    def create(self, slug: str, title: str, description: str = "", tags: list[str] | None = None) -> None:
        if not SLUG.match(slug or ""):
            raise StoreError(
                f"bad project slug {slug!r}: lowercase letters, digits and '-', up to 63 characters")
        project = self.root / slug
        if project.exists():
            raise StoreError(f"project already exists: {slug}", 409)
        for sub in ("refs", "out"):
            (project / sub).mkdir(parents=True)
        self.write_manifest(slug, {
            "title": title.strip() or slug,
            "description": description.strip(),
            "tags": [t.strip() for t in tags or [] if t.strip()],
            "status": "draft",
            "created": now(),
        })
        (project / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
        (project / SPEC).write_text(SPEC_TEMPLATE.format(title=title.strip() or slug), encoding="utf-8")
        self._git(slug, "init", "-q", "-b", "main")

    # ---- print log and calibration ----------------------------------------

    @property
    def calibration_path(self) -> Path:
        """What test prints have taught about this printer; shared by all projects."""
        return self.root / ".modelshop" / "calibration.md"

    def calibration(self) -> str:
        path = self.calibration_path
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def log_print(self, slug: str, model: str, outcome: str, notes: str,
                  parameters: str = "", lesson: str = "") -> str:
        """Append a print result to the project's PRINTS.md, and a lesson to the calibration file."""
        if outcome not in OUTCOMES:
            raise StoreError(f"outcome must be one of {sorted(OUTCOMES)}")
        project = self.project_dir(slug)
        path = project / PRINTS
        title = self.read_manifest(slug).get("title") or slug
        text = path.read_text(encoding="utf-8") if path.is_file() else (
            f"# Print log: {title}\n\nNewest first. Every test print and its result, so the next "
            "session starts from what was learned.\n")
        head, sep, rest = text.partition("\n## ")
        entry = [f"## {now()[:10]} - {model} - {outcome.replace('_', ' ')}", "", notes.strip()]
        if parameters.strip():
            entry += ["", f"Parameters: {parameters.strip()}"]
        if lesson.strip():
            entry += ["", f"Lesson: {lesson.strip()}"]
        body = "\n".join(entry) + "\n"
        path.write_text(head.rstrip() + "\n\n" + body + (("\n## " + rest) if sep else ""), encoding="utf-8")
        if lesson.strip():
            cal = self.calibration_path
            cal.parent.mkdir(parents=True, exist_ok=True)
            with open(cal, "a", encoding="utf-8") as fh:
                fh.write(f"- {now()[:10]} ({slug}, {model}): {lesson.strip()}\n")
        return body

    def read_text(self, slug: str, rel: str) -> str:
        path = self.resolve(slug, rel)
        if not path.is_file():
            raise StoreError(f"no such file: {rel}", 404)
        if path.stat().st_size > MAX_TEXT:
            raise StoreError(f"{rel} is too large to read as text ({path.stat().st_size} bytes)")
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise StoreError(
                f"{rel} is not a text file; inspect binary files from a `run` script") from exc

    def write_text(self, slug: str, rel: str, content: str) -> Path:
        path = self.resolve(slug, rel, writable=True)
        if path.is_dir():
            raise StoreError(f"{rel} is a directory")
        if rel == MANIFEST:
            try:
                parsed = yaml.safe_load(content)
            except yaml.YAMLError as exc:
                raise StoreError(f"{MANIFEST} would not be valid YAML: {exc}") from exc
            if not isinstance(parsed, dict):
                raise StoreError(f"{MANIFEST} must be a YAML mapping")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def edit_text(self, slug: str, rel: str, old: str, new: str, replace_all: bool = False) -> int:
        content = self.read_text(slug, rel)
        count = content.count(old)
        if not old:
            raise StoreError("old_string is empty")
        if count == 0:
            raise StoreError(f"old_string not found in {rel}; read the file and copy the text exactly")
        if count > 1 and not replace_all:
            raise StoreError(
                f"old_string occurs {count} times in {rel}; add context to make it unique "
                "or pass replace_all=true")
        self.write_text(slug, rel, content.replace(old, new) if replace_all else content.replace(old, new, 1))
        return count if replace_all else 1

    def delete(self, slug: str, rel: str) -> None:
        path = self.resolve(slug, rel, writable=True)
        if rel == MANIFEST:
            raise StoreError(f"{MANIFEST} cannot be deleted")
        if not path.is_file():
            raise StoreError(f"no such file: {rel}", 404)
        path.unlink()

    # ---- git -------------------------------------------------------------

    def _git(self, slug: str, *args: str, check: bool = True) -> str:
        proc = subprocess.run(
            ["git", "-c", "user.name=modelshop", "-c", "user.email=modelshop@localhost",
             "-c", "safe.directory=*", "-c", "commit.gpgsign=false", *args],
            cwd=self.root / slug, capture_output=True, text=True, timeout=120)
        if check and proc.returncode != 0:
            raise StoreError(f"git {args[0]} failed: {proc.stderr.strip() or proc.stdout.strip()}", 500)
        return proc.stdout

    def commit(self, slug: str, message: str) -> str | None:
        """Commit the sources (out/ is ignored). Returns the short hash, or None if nothing changed."""
        project = self.project_dir(slug)
        if not (project / ".git").is_dir():
            if not (project / ".gitignore").is_file():
                (project / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
            self._git(slug, "init", "-q", "-b", "main")
        self._git(slug, "add", "-A")
        if not self._git(slug, "status", "--porcelain").strip():
            return None
        self._git(slug, "commit", "-q", "-m", message.strip() or "update")
        return self._git(slug, "rev-parse", "--short", "HEAD").strip()

    def history(self, slug: str, limit: int = 30) -> list[dict[str, str]]:
        if not (self.root / slug / ".git").is_dir():
            return []
        out = self._git(slug, "log", f"-{limit}", "--pretty=format:%h%x1f%cI%x1f%s", check=False)
        history = []
        for line in out.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 3:
                history.append({"hash": parts[0], "date": parts[1], "message": parts[2]})
        return history
