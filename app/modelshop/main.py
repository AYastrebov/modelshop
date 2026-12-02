"""modelshop: REST API + MCP endpoint + web UI in one ASGI app."""
from __future__ import annotations

import asyncio
import logging
import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from . import auth, mcp_server, runner_client
from .api import router, store
from .config import VERSION, settings
from .store import GITIGNORE, MANIFEST, StoreError, now

log = logging.getLogger("modelshop")


class McpAuth:
    """Bearer-token gate in front of the MCP endpoint."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            if not auth.token_ok(headers.get("authorization")):
                response = JSONResponse({"error": "missing or wrong bearer token"}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class McpPath:
    """Clients are configured with /mcp; the mounted MCP app answers at /mcp/."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/mcp":
            scope = {**scope, "path": "/mcp/", "raw_path": b"/mcp/"}
        await self.app(scope, receive, send)


class Compress:
    """gzip for everything that shrinks: UI assets, JSON, STL/STEP. Images and 3MF are already compressed."""

    SKIP = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".3mf", ".zip", ".gz", ".woff2")

    def __init__(self, app: ASGIApp):
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=1024, compresslevel=5)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "").lower() if scope["type"] == "http" else ""
        plain = (not path or path.endswith(self.SKIP) or "/thumb/" in path
                 or path.startswith("/mcp"))
        await (self.app if plain else self.gzip)(scope, receive, send)


mcp_app = mcp_server.build_app()


async def seed_samples() -> None:
    """On the very first start, install the bundled sample projects and build them."""
    marker = settings.projects / ".seeded"
    if (not settings.seed_samples or marker.exists() or store.slugs()
            or not settings.samples.is_dir()):
        return
    slugs = []
    for sample in sorted(settings.samples.iterdir()):
        if (sample / MANIFEST).is_file():
            shutil.copytree(sample, settings.projects / sample.name)
            (settings.projects / sample.name / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
            store.update_manifest(sample.name, created=now())
            slugs.append(sample.name)
    marker.write_text("sample projects were installed once; delete them freely\n", encoding="utf-8")
    for _ in range(60):                       # the runner may still be starting
        if (await runner_client.health()).get("ok"):
            break
        await asyncio.sleep(2)
    for slug in slugs:
        try:
            if (settings.projects / slug / "model.py").is_file():
                await runner_client.run(slug, script="model.py", timeout=600, label="build sample")
            await runner_client.index(slug, cover=True)
            store.update_manifest(slug, status="published", published_at=now())
            store.commit(slug, "Sample project")
        except StoreError as exc:
            log.warning("could not build sample %s: %s", slug, exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.projects.mkdir(parents=True, exist_ok=True)
    seeding = asyncio.create_task(seed_samples())
    async with mcp_server.mcp.session_manager.run():
        yield
    seeding.cancel()


api = FastAPI(title="modelshop", version=VERSION, lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


@api.exception_handler(StoreError)
async def store_error(request: Request, exc: StoreError) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


api.include_router(router)


api.mount("/mcp", McpAuth(mcp_app))


@api.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    """Static files of the web UI, with index.html for client-side routes."""
    if path.startswith("api/"):
        return JSONResponse({"detail": "not found"}, status_code=404)
    web = settings.web
    file = (web / path).resolve()
    if path and file.is_file() and file.is_relative_to(web):
        immutable = path.startswith("assets/")
        return FileResponse(file, headers={
            "Cache-Control": "public, max-age=31536000, immutable" if immutable else "no-cache"})
    index = web / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return PlainTextResponse("modelshop is running, but the web UI is not built (web/dist).", status_code=200)


app = McpPath(Compress(api))
