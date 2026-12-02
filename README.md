# modelshop

A self-hosted workshop for designing 3D-printable parts with AI agents.

Your agent (Claude Code, or any MCP client) connects to the server, reads how to work there,
writes parametric Python CAD scripts, runs them in a sandbox and looks at the renders. You
browse the results in a web UI, preview them in 3D on a desktop or a phone, and open them in
your slicer. Projects live on the server as plain folders, so you can continue from any
machine and any agent.

![Project page with the bundled sample](docs/screenshot.png)

## What you get

- **MCP endpoint** with nine tools. The design follows
  [code mode](https://blog.cloudflare.com/code-mode/): the agent edits Python files and
  executes them with one `run` tool, which returns the output together with rendered views
  and cross-sections of the geometry. CAD operations are a Python API, not a tool each.
- **CAD sandbox**: build123d, trimesh, manifold3d, numpy, scipy, shapely, matplotlib and a
  small helper library (`studio`) for exporting, rendering, sectioning and print checks.
  It has no network access.
- **Guides for the agent**: workflow, project layout, build123d practice, print-design
  rules, measuring from photos, documentation templates. They are markdown files in
  `guides/` that you can edit; `guides/printer.md` describes your printer.
- **Web UI**: gallery, 3D viewer, README and print notes, previews, reference photos with
  upload from a phone, files, history, and an "Open in Bambu Studio / OrcaSlicer" button.
- **No database**: one folder per project, each with its own git history.

Slicing stays on your computer; the server produces STL, STEP and 3MF.

## Quick start

You need Docker with the compose plugin, about 3 GB of disk for the images, and 4 GB of RAM.

```sh
git clone https://github.com/AYastrebov/modelshop.git
cd modelshop
./init.sh                         # creates .env with a random token, and ./projects
docker compose up -d --build      # the first build takes several minutes
```

Open <http://localhost:8090> and sign in with the token that `init.sh` printed (it is
`MODELSHOP_TOKEN` in `.env`). A sample project, a small box with a lid, is built on the
first start so there is something to look at.

Then connect an agent:

```sh
claude mcp add --scope user --transport http modelshop http://localhost:8090/mcp \
  --header "Authorization: Bearer <your token>"
```

and ask it, for example: *"Use modelshop. In the sample-box project, make the box 120 mm wide
and show me the renders."* or *"Create a modelshop project for a wall hook for a 25 mm rail."*

Any MCP client that supports streamable HTTP with a bearer header works the same way.

## Where to run it

Settings are in `.env`; `.env.example` documents all of them.

**On a home server, for the local network.** Set `MODELSHOP_BIND=0.0.0.0` and open
`http://<server>:8090` from your devices. Traffic is plain HTTP, so use this on a network
you trust. If only your own devices can reach it, `MODELSHOP_PUBLIC_READ=true` lets you
browse without signing in.

**Behind a VPN** (Tailscale, WireGuard and the like). Keep `MODELSHOP_BIND=127.0.0.1` and
let the VPN's proxy forward to port 8090, or bind to the VPN address.

**On a VPS with a public address.** Use HTTPS. The bundled Caddy setup gets a certificate
automatically:

```sh
# in .env: MODELSHOP_DOMAIN=models.example.com   (DNS must point at the server)
docker compose -f compose.yaml -f compose.caddy.yaml up -d --build
```

Keep `MODELSHOP_PUBLIC_READ=false` there, so that viewing needs the token as well.

To deploy from your workstation to a server over SSH in one step:
`deploy/deploy.sh <ssh-host> [remote-dir]`.

## Security

Read this before exposing the service.

- The token is the only credential. Whoever has it can run Python in the sandbox, and read
  and change every project. Use HTTPS or a VPN whenever the network is not yours.
- The sandbox container has no internet or LAN access, no capabilities, a read-only image,
  and CPU, memory and process limits. It does see all projects. It is a container, not a
  virtual machine: this is built for running your own agents, not untrusted users.
- With `MODELSHOP_PUBLIC_READ=false` (the default) nothing is readable without the token or
  a signed-in browser session. Slicer buttons use links that expire after 12 hours.
- Agents read files that you put into projects (READMEs, photos). Treat a project you
  import from someone else like any other untrusted input to an agent.

## Using it

- **Your printer**: edit `guides/printer.md` and set `MODELSHOP_BED` in `.env`.
- **Reference photos**: upload them on a project's References tab (it works from a phone
  camera); the agent sees them through `read_file`.
- **Existing models**: `deploy/import_project.sh <folder> <slug> "Title"` on the server
  copies a folder in, measures the models and renders a cover.
- **More Python packages** for model scripts: add them to `runner/pyproject.toml`, run
  `uv lock` in `runner/`, rebuild.
- **Backups**: copy the projects folder (`MODELSHOP_DATA`). That is all the state there is.
- **Updating**: `git pull && docker compose up -d --build`.

## How it is built

`docs/ARCHITECTURE.md` has the details. In short:

```
agent ──MCP /mcp──▶ app (FastAPI) ──▶ runner (sandbox: build123d, trimesh, studio)
browser ──REST────▶ app (web UI)          │
                      └── projects folder ┘   plain files, one git repo per project
```

| Folder | What |
|---|---|
| `app/` | FastAPI: project store, REST API, MCP endpoint, serves the web UI |
| `runner/` | Sandbox image: job server and the `studio` library that scripts import |
| `web/` | Svelte 5 + three.js single-page UI |
| `guides/` | What the `guide` tool tells agents |
| `samples/` | Projects installed on the first start |
| `deploy/` | Caddy config, SSH deploy script, import script |

## Developing

```sh
(cd runner && MODELSHOP_PROJECTS=/tmp/projects uv run uvicorn runner_server.app:app --port 8001)
(cd app && MODELSHOP_PROJECTS=/tmp/projects MODELSHOP_RUNNER_URL=http://127.0.0.1:8001 \
   MODELSHOP_TOKEN=dev uv run uvicorn modelshop.main:app --port 8090)
(cd web && npm install && npm run dev)      # UI on :5173, proxies /api to :8090
MODELSHOP_TOKEN=dev app/.venv/bin/python app/tests/e2e_mcp.py   # end to end through MCP
```

Started like this, the runner is an ordinary process with network access; the isolation
comes from `compose.yaml`.

## Status

A personal project, shared as it is. It has been run on x86-64 Linux; the dependencies also
publish arm64 builds, which are untested here. The Caddy setup and the OrcaSlicer button
have not been tried against a real deployment yet.

## License

MIT, see `LICENSE`.
