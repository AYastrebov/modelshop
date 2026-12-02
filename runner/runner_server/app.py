"""Job server: runs modelling scripts inside the sandbox container.

The app container is the only client. A job is a Python file inside a project
folder, executed as a subprocess with the project as its working directory.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

PROJECTS = Path(os.environ.get("MODELSHOP_PROJECTS", "/projects")).resolve()
MAX_TIMEOUT = int(os.environ.get("MODELSHOP_MAX_TIMEOUT", "1800"))
MAX_PARALLEL = int(os.environ.get("MODELSHOP_MAX_PARALLEL", "2"))
OUTPUT_LIMIT = 200_000          # bytes of stdout+stderr kept per run
KEEP_RUNS = 30
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")

app = FastAPI(title="modelshop runner")
_slots = asyncio.Semaphore(MAX_PARALLEL)


class RunRequest(BaseModel):
    project: str
    script: str | None = Field(None, description="path of a .py file inside the project")
    code: str | None = Field(None, description="inline Python, run from the project root")
    args: list[str] = []
    timeout: int = 300
    label: str | None = None


def _project_dir(slug: str) -> Path:
    if not SLUG.match(slug):
        raise HTTPException(400, f"bad project slug: {slug!r}")
    path = PROJECTS / slug
    if not path.is_dir():
        raise HTTPException(404, f"no such project: {slug}")
    return path


def _prune(runs: Path) -> None:
    old = sorted((p for p in runs.iterdir() if p.is_dir()), key=lambda p: p.name)[:-KEEP_RUNS]
    for run in old:
        for child in run.iterdir():
            child.unlink(missing_ok=True)
        run.rmdir()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "projects": str(PROJECTS), "python": sys.version.split()[0]}


@app.get("/packages")
def packages() -> dict:
    from importlib.metadata import distributions
    return {"packages": sorted(f"{d.metadata['Name']}=={d.version}" for d in distributions())}


@app.post("/run")
async def run(req: RunRequest) -> dict:
    project = _project_dir(req.project)
    if bool(req.script) == bool(req.code):
        raise HTTPException(400, "give exactly one of `script` or `code`")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    run_dir = project / ".studio" / "runs" / run_id
    run_dir.mkdir(parents=True)

    if req.script:
        script = (project / req.script).resolve()
        if not script.is_relative_to(project) or not script.is_file():
            raise HTTPException(404, f"no such script in the project: {req.script}")
        if script.suffix != ".py":
            raise HTTPException(400, "only .py scripts can be run")
        label = req.label or req.script
    else:
        script = run_dir / "inline.py"
        script.write_text(req.code, encoding="utf-8")
        label = req.label or "inline code"

    timeout = max(1, min(req.timeout, MAX_TIMEOUT))
    env = {
        **os.environ,
        "STUDIO_RUN_DIR": str(run_dir),
        "STUDIO_PROJECT": req.project,
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "MPLBACKEND": "Agg",
        "PYVISTA_OFF_SCREEN": "true",
        # scripts import their neighbours and the project root
        "PYTHONPATH": os.pathsep.join(filter(None, [str(project), os.environ.get("PYTHONPATH")])),
    }
    log_path = run_dir / "output.log"
    started = time.time()
    timed_out = False
    async with _slots:
        with open(log_path, "wb") as log:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, str(script), *req.args,
                cwd=project, env=env, stdout=log, stderr=asyncio.subprocess.STDOUT,
                stdin=asyncio.subprocess.DEVNULL, start_new_session=True,
            )
            try:
                await asyncio.wait_for(proc.wait(), timeout)
            except asyncio.TimeoutError:
                timed_out = True
            finally:
                # also on a normal exit: kill whatever the script left running
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await proc.wait()
    duration = round(time.time() - started, 2)

    raw = log_path.read_bytes()
    truncated = len(raw) > OUTPUT_LIMIT
    if truncated:
        half = OUTPUT_LIMIT // 2
        raw = raw[:half] + b"\n... [output truncated] ...\n" + raw[-half:]
    output = raw.decode("utf-8", errors="replace")

    events = []
    events_path = run_dir / "events.jsonl"
    if events_path.is_file():
        for line in events_path.read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    result = {
        "id": run_id,
        "label": label,
        "started": datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds"),
        "duration": duration,
        "exit_code": -9 if timed_out else proc.returncode,
        "timed_out": timed_out,
        "timeout": timeout,
        "output_truncated": truncated,
        "events": events,
    }
    (run_dir / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    _prune(run_dir.parent)
    return {**result, "output": output}
