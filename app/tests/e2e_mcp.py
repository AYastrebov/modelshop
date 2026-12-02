"""End-to-end check through a real MCP client. Needs a running app + runner.

    MODELSHOP_URL=http://127.0.0.1:8090 MODELSHOP_TOKEN=... python tests/e2e_mcp.py
"""
import asyncio
import os
import sys

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = os.environ.get("MODELSHOP_URL", "http://127.0.0.1:8090")
TOKEN = os.environ.get("MODELSHOP_TOKEN", "")
SLUG = os.environ.get("MODELSHOP_E2E_SLUG", "e2e-test-box")

MODEL = '''"""Test box."""
from build123d import *
from studio import export, render, section, check, fit

W, D, H, WALL = 40.0, 30.0, 20.0, 2.0

def make_box():
    outer = Box(W, D, H, align=(Align.CENTER, Align.CENTER, Align.MIN))
    inner = Pos(0, 0, WALL) * Box(W - 2 * WALL, D - 2 * WALL, H, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return outer - inner

if __name__ == "__main__":
    box = make_box()
    export(box, "box", note="1x, as exported")
    render(box, "box", cut="Y")
    section(box, "box_section", axis="Y")
    check(box, "box")
    fit({"box": box, "plug": Pos(0, 0, WALL) * Box(W - 2 * WALL - 0.4, D - 2 * WALL - 0.4, 5, align=(Align.CENTER, Align.CENTER, Align.MIN))}, expect={("box", "plug"): 0.2})
'''


def show(result):
    kinds = []
    for block in result.content:
        if block.type == "text":
            print(block.text[:1500])
        kinds.append(block.type if block.type != "image" else f"image({len(block.data) * 3 // 4 // 1024} KB)")
    print("  -> blocks:", kinds, "| isError:", result.is_error if hasattr(result, "is_error") else result.isError)
    return result


async def main():
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    async with httpx.AsyncClient(headers=headers, timeout=600) as http:
        async with streamable_http_client(f"{URL}/mcp", http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                init = await session.initialize()
                print("server:", init.server_info.name, init.server_info.version)
                print("instructions:", (init.instructions or "")[:80], "...")
                tools = await session.list_tools()
                print("tools:", [t.name for t in tools.tools])
                call = session.call_tool
                show(await call("guide", {}))
                show(await call("create_project", {"slug": SLUG, "title": "E2E test box",
                                                    "description": "Throwaway project made by the end-to-end test.",
                                                    "tags": ["test"]}))
                show(await call("write_file", {"project": SLUG, "path": "model.py", "content": MODEL}))
                show(await call("edit_file", {"project": SLUG, "path": "model.py",
                                              "old_string": "H, WALL = 40.0, 30.0, 20.0, 2.0",
                                              "new_string": "H, WALL = 40.0, 30.0, 25.0, 2.0"}))
                show(await call("run", {"project": SLUG, "script": "model.py"}))
                show(await call("run", {"project": SLUG, "code": "import os; print(sorted(os.listdir('out')))\nraise SystemExit(3)"}))
                show(await call("run", {"project": SLUG, "code": "import time; time.sleep(30)", "timeout": 5}))
                show(await call("run", {"project": SLUG, "code": "import urllib.request as u\ntry:\n    u.urlopen('https://example.com', timeout=5); print('NETWORK OPEN')\nexcept Exception as e: print('network blocked:', type(e).__name__)"}))
                show(await call("read_file", {"project": SLUG, "path": "out/previews/box.png"}))
                show(await call("read_file", {"project": SLUG, "path": "../other/x"}))
                show(await call("publish", {"project": SLUG, "message": "first"}))
                show(await call("write_file", {"project": SLUG, "path": "README.md", "content": "# E2E test box\n\nA box.\n"}))
                show(await call("publish", {"project": SLUG, "message": "first version"}))
                show(await call("log_print", {"project": SLUG, "model": "box", "outcome": "too_tight",
                                              "notes": "Lid would not go on.", "parameters": "FIT=0.1",
                                              "lesson": "e2e: 0.1 mm per side is too tight"}))
                show(await call("guide", {"topic": "printer"}))
                show(await call("get_project", {"project": SLUG}))
                show(await call("list_projects", {}))
                # publish gate: an edit without a run, then a failing claim
                show(await call("edit_file", {"project": SLUG, "path": "model.py",
                                              "old_string": "- 0.4, D", "new_string": "- 0.1, D"}))
                show(await call("publish", {"project": SLUG, "message": "must be refused: not rerun"}))
                show(await call("run", {"project": SLUG, "script": "model.py"}))
                show(await call("publish", {"project": SLUG, "message": "must be refused: failing claim"}))
                # error hint, then the stop rule on the fourth failure in a row
                bad = "from build123d import *\nfillet(Box(10, 10, 2).edges(), 1.5)"
                for _ in range(4):
                    last = await call("run", {"project": SLUG, "code": bad})
                show(last)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
