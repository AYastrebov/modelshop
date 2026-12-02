"""REST API used by the web UI, and by agents for binary uploads."""
from __future__ import annotations

import hashlib
import mimetypes
import re
import tempfile
import zipfile
from urllib.parse import quote
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from . import auth, runner_client
from .config import VERSION, settings
from .store import Store, StoreError, _iso, kind_of

router = APIRouter(prefix="/api")
store = Store(settings.projects)

MAX_UPLOAD = 1024 * 1024 * 1024
MEDIA = {".stl": "model/stl", ".3mf": "model/3mf", ".step": "model/step", ".stp": "model/step",
         ".md": "text/markdown; charset=utf-8", ".py": "text/plain; charset=utf-8",
         ".yaml": "text/plain; charset=utf-8", ".yml": "text/plain; charset=utf-8",
         ".toml": "text/plain; charset=utf-8"}
# Uploaded files are shown inline; make sure none of them can script the UI's origin.
RAW_HEADERS = {"X-Content-Type-Options": "nosniff",
               "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}
SAFE_NAME = re.compile(r"[^A-Za-z0-9._ ()\-Ѐ-ӿ]+")


class ProjectPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    cover: str | None = None
    status: str | None = None


def _entry(slug: str, path: Path) -> dict[str, Any]:
    stat = path.stat()
    rel = path.relative_to(store.project_dir(slug).resolve()).as_posix()
    return {"path": rel, "size": stat.st_size, "mtime": _iso(stat.st_mtime), "kind": kind_of(rel)}


async def _save_stream(request: Request, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    size = 0
    try:
        with open(partial, "wb") as fh:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "file is larger than 1 GB")
                fh.write(chunk)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


@router.get("/info")
async def info(request: Request) -> dict[str, Any]:
    return {"name": "modelshop", "version": VERSION, "auth_required": settings.auth_required,
            "public_read": settings.public_read or not settings.auth_required,
            "authenticated": auth.read_ok(request), "slicer": settings.slicer,
            "bed": list(settings.bed)}


@router.get("/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "runner": await runner_client.health()}


@router.get("/auth/check", status_code=204, dependencies=[Depends(auth.require_token)])
async def auth_check() -> Response:
    return Response(status_code=204)


class Login(BaseModel):
    token: str


@router.post("/auth/login", status_code=204)
async def login(body: Login, request: Request) -> Response:
    """Exchange the access token for a session cookie, so the browser can load images and files."""
    if not auth.token_ok(f"Bearer {body.token}"):
        raise HTTPException(401, "wrong token")
    response = Response(status_code=204)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(auth.COOKIE, auth.make_session(), max_age=auth.SESSION_TTL, httponly=True,
                        samesite="lax", secure=secure, path="/")
    return response


@router.post("/auth/logout", status_code=204)
async def logout() -> Response:
    response = Response(status_code=204)
    response.delete_cookie(auth.COOKIE, path="/")
    return response


@router.get("/projects", dependencies=[Depends(auth.require_read)])
def list_projects() -> list[dict[str, Any]]:
    return store.list()


@router.get("/projects/{slug}", dependencies=[Depends(auth.require_read)])
def get_project(slug: str) -> dict[str, Any]:
    return store.detail(slug)


@router.patch("/projects/{slug}", dependencies=[Depends(auth.require_token)])
def patch_project(slug: str, patch: ProjectPatch) -> dict[str, Any]:
    changes = patch.model_dump(exclude_unset=True)
    if "cover" in changes and changes["cover"] is None:
        changes["cover"] = ""           # explicit null clears the cover
    store.update_manifest(slug, **changes)
    return store.summary(slug)


@router.get("/projects/{slug}/link/{path:path}", dependencies=[Depends(auth.require_read)])
def get_link(slug: str, path: str) -> dict[str, str]:
    """A time-limited URL for one file that works without a session: for slicers and curl."""
    if not store.resolve(slug, path).is_file():
        raise HTTPException(404, f"no such file: {path}")
    quoted = "/".join(quote(part, safe="") for part in path.split("/"))
    return {"url": f"/api/dl/{auth.make_ticket(slug, 'download')}/{slug}/{quoted}"}


@router.get("/dl/{ticket}/{slug}/{path:path}")
def get_with_ticket(ticket: str, slug: str, path: str) -> FileResponse:
    if not auth.ticket_ok(slug, ticket, "download"):
        raise HTTPException(401, "download link is invalid or expired")
    return get_raw(slug, path, download=1)


@router.get("/projects/{slug}/raw/{path:path}", dependencies=[Depends(auth.require_read)])
def get_raw(slug: str, path: str, download: int = 0) -> FileResponse:
    file = store.resolve(slug, path)
    if not file.is_file():
        raise HTTPException(404, f"no such file: {path}")
    media = MEDIA.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] \
        or "application/octet-stream"
    return FileResponse(file, media_type=media, filename=file.name,
                        content_disposition_type="attachment" if download else "inline",
                        headers=RAW_HEADERS)


THUMB_WIDTHS = (320, 640, 1600)


def _make_thumb(source: Path, target: Path, width: int) -> None:
    from PIL import Image, ImageOps
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((width, width * 2))
        if img.mode not in {"RGB", "RGBA"}:
            img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        img.save(partial, "WEBP", quality=82, method=4)
        partial.replace(target)


@router.get("/projects/{slug}/thumb/{path:path}", dependencies=[Depends(auth.require_read)])
def get_thumb(slug: str, path: str, w: int = 640) -> FileResponse:
    """A downscaled WebP of an image, cached under .studio/thumbs/."""
    file = store.resolve(slug, path)
    if not file.is_file() or kind_of(path) != "image":
        raise HTTPException(404, f"no such image: {path}")
    if file.suffix.lower() in {".svg", ".gif"}:
        return get_raw(slug, path)
    width = min(THUMB_WIDTHS, key=lambda candidate: abs(candidate - w))
    stat = file.stat()
    key = hashlib.sha1(f"{path}|{stat.st_mtime_ns}|{stat.st_size}|{width}".encode()).hexdigest()
    thumb = store.project_dir(slug) / ".studio" / "thumbs" / f"{key}.webp"
    if not thumb.is_file():
        try:
            _make_thumb(file, thumb, width)
        except Exception:
            return get_raw(slug, path)
    return FileResponse(thumb, media_type="image/webp",
                        headers={**RAW_HEADERS, "Cache-Control": "public, max-age=86400"})


@router.put("/projects/{slug}/raw/{path:path}", dependencies=[Depends(auth.require_token)])
async def put_raw(slug: str, path: str, request: Request) -> dict[str, Any]:
    target = store.resolve(slug, path, writable=True)
    await _save_stream(request, target)
    return _entry(slug, target)


@router.put("/upload/{ticket}/{slug}/{path:path}")
async def put_with_ticket(ticket: str, slug: str, path: str, request: Request) -> dict[str, Any]:
    """Upload for agents: the ticket comes from the MCP `get_project` tool."""
    if not auth.ticket_ok(slug, ticket):
        raise HTTPException(401, "upload ticket is invalid or expired; call get_project for a new one")
    target = store.resolve(slug, path, writable=True)
    await _save_stream(request, target)
    return _entry(slug, target)


@router.delete("/projects/{slug}/raw/{path:path}", status_code=204,
               dependencies=[Depends(auth.require_token)])
def delete_raw(slug: str, path: str) -> Response:
    store.delete(slug, path)
    return Response(status_code=204)


@router.post("/projects/{slug}/upload", dependencies=[Depends(auth.require_token)])
async def upload(slug: str, files: list[UploadFile] = File(...), dir: str = "refs") -> list[dict[str, Any]]:
    saved = []
    for item in files:
        name = SAFE_NAME.sub("_", Path(item.filename or "file").name).strip(" .") or "file"
        target = store.resolve(slug, f"{dir.strip('/')}/{name}", writable=True)
        stem, suffix, n = target.stem, target.suffix, 1
        while target.exists():
            n += 1
            target = target.with_name(f"{stem}-{n}{suffix}")
        target.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        with open(target, "wb") as fh:
            while chunk := await item.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    fh.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(413, "file is larger than 1 GB")
                fh.write(chunk)
        saved.append(_entry(slug, target))
    return saved


@router.post("/projects/{slug}/index", dependencies=[Depends(auth.require_token)])
async def reindex(slug: str, commit: str | None = None) -> dict[str, Any]:
    """Measure the models in out/, render a cover if there is no image, optionally commit."""
    store.project_dir(slug)
    result = await runner_client.index(slug, cover=True)
    committed = store.commit(slug, commit) if commit else None
    return {"exit_code": result["exit_code"], "output": result["output"][-4000:],
            "commit": committed, "project": store.summary(slug)}


@router.get("/projects/{slug}/archive.zip", dependencies=[Depends(auth.require_read)])
def archive(slug: str) -> FileResponse:
    project = store.project_dir(slug)
    tmp = tempfile.NamedTemporaryFile(prefix="modelshop-", suffix=".zip", delete=False)
    tmp.close()
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive_file:
        for entry in store.walk(slug):
            archive_file.write(project / entry["path"], f"{slug}/{entry['path']}")
    return FileResponse(tmp.name, media_type="application/zip", filename=f"{slug}.zip",
                        background=BackgroundTask(Path(tmp.name).unlink, missing_ok=True))

