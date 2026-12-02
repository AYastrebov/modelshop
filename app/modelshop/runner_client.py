"""Client for the sandboxed runner container."""
from __future__ import annotations

from typing import Any

import httpx

from .config import settings
from .store import StoreError


async def run(project: str, *, script: str | None = None, code: str | None = None,
              args: list[str] | None = None, timeout: int = 300,
              label: str | None = None) -> dict[str, Any]:
    payload = {"project": project, "script": script, "code": code, "args": args or [],
               "timeout": timeout, "label": label}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout + 30, connect=5)) as client:
            response = await client.post(f"{settings.runner_url}/run", json=payload)
    except httpx.HTTPError as exc:
        raise StoreError(f"the runner is not reachable ({type(exc).__name__}: {exc})", 503) from exc
    if response.status_code != 200:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise StoreError(f"runner: {detail}", response.status_code)
    return response.json()


async def index(project: str, cover: bool = False) -> dict[str, Any]:
    """Refresh out/models.json (and render a cover when the project has no images)."""
    code = "import sys\nfrom studio.index import main\nsys.exit(main(sys.argv[1:]))\n"
    return await run(project, code=code, args=["--cover"] if cover else [], timeout=600,
                     label="index models")


async def health() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            return (await client.get(f"{settings.runner_url}/health")).json()
    except (httpx.HTTPError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


async def packages() -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            return (await client.get(f"{settings.runner_url}/packages")).json()["packages"]
    except (httpx.HTTPError, ValueError, KeyError):
        return []
