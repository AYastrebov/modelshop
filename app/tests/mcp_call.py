"""Call one modelshop MCP tool from a shell.

    MODELSHOP_URL=... MODELSHOP_TOKEN=... python tests/mcp_call.py run '{"project": "x", "script": "model.py"}' [image-dir]
"""
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main() -> int:
    tool, args = sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    image_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    headers = {"Authorization": f"Bearer {os.environ.get('MODELSHOP_TOKEN', '')}"}
    url = os.environ.get("MODELSHOP_URL", "http://127.0.0.1:8090")
    async with httpx.AsyncClient(headers=headers, timeout=1900) as http:
        async with streamable_http_client(f"{url}/mcp", http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                result = await session.call_tool(tool, args)
    n = 0
    for block in result.content:
        if block.type == "text":
            print(block.text)
        elif block.type == "image":
            n += 1
            if image_dir:
                image_dir.mkdir(parents=True, exist_ok=True)
                ext = block.mime_type.split("/")[-1] if hasattr(block, "mime_type") else block.mimeType.split("/")[-1]
                path = image_dir / f"{tool}-{n}.{ext}"
                path.write_bytes(base64.b64decode(block.data))
                print(f"[image saved: {path}]")
            else:
                print("[image]")
    return 1 if getattr(result, "is_error", False) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
