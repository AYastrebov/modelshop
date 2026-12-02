<div align="center">

<img src="web/public/favicon.svg" width="76" alt="">

# modelshop

A self-hosted workshop where AI agents design 3D-printable parts for you.

[![License: MIT](https://img.shields.io/badge/license-MIT-ff7800.svg)](LICENSE)
[![MCP](https://img.shields.io/badge/protocol-MCP-1d1d20.svg)](https://modelcontextprotocol.io)
[![Docker Compose](https://img.shields.io/badge/deploy-docker%20compose-2496ed.svg)](compose.yaml)
[![CAD: build123d](https://img.shields.io/badge/CAD-build123d-57b36a.svg)](https://github.com/gumyr/build123d)

[Quick start](#quick-start) · [Connect an agent](#connect-an-agent) · [Configuration](#configuration) · [Deploying](#deploying) · [Security](#security) · [Architecture](docs/ARCHITECTURE.md)

</div>

![A project page: 3D viewer on the left, description and files on the right](docs/screenshot.png)

You describe a part to your agent: a bracket, say, or a clip for a tube you measured with
calipers. The agent writes a parametric Python script on your server, runs it, looks at the
renders and fixes what is off. You open the result in a browser, turn it around in 3D and
send it to your slicer.

modelshop is the server side of that. It gives the agent a CAD environment and instructions
over [MCP](https://modelcontextprotocol.io), keeps every project as a plain folder, and
serves a web UI that also works on a phone. Because the files live on the server, you can
start a part on a laptop with one agent and finish it on another machine with a different
one.

## What a session looks like

Models are ordinary Python. This is a trimmed excerpt from the sample project that ships
with modelshop, a small box with a press-on lid:

```python
WIDTH, DEPTH, HEIGHT = 80.0, 55.0, 32.0
WALL = 1.6           # 4 perimeters with a 0.4 mm nozzle
FIT = 0.20           # clearance per side between lip and body: lower = tighter

def make_body():
    body = slab(WIDTH, DEPTH, CORNER_R, HEIGHT)
    body -= Pos(0, 0, FLOOR) * slab(INNER_W, INNER_D, INNER_R, HEIGHT)
    return chamfer(body.edges().group_by(Axis.Z)[0], EDGE)

export(body, "body", note="1x, as exported, no supports")
render(closed, "assembly_cut", cut="Y")
section(closed, "fit_section", axis="Y")
check(body, "body")
```

When the agent runs the script, the tool result contains the printed output and the images
below, so it can see whether the lid actually fits before telling you the part is done.

| Render with a cut plane | Section through the fit, on a millimetre grid |
|---|---|
| ![Cutaway render of the box with its lid](docs/sample-render.png) | ![Cross-section showing the lid lip inside the box wall](docs/sample-section.png) |

Two more checks run in the same script. `check()` reports on printability: size against
your build volume, bed contact, overhangs, and walls or pins that are too thin, marked in a
picture. An `Assembly` takes the parts in their assembled positions and lets the agent
state what must be true as claims, each measured on every run:

```python
asm = Assembly({"body": body, "lid": lid_in_place})
asm.no_collision()
asm.contact("body", "lid")                    # the lid rests on the rim
asm.play("body", "lid", FIT)                  # 0.2 mm of clearance sideways
asm.motion("lid", translate=("Z", 0, 7))      # and it lifts off without catching
```

```
[claim] ok   play body/lid (expected +X 0.2, -X 0.2, +Y 0.2, -Y 0.2); of lid: +X 0.19  -X 0.19  +Y 0.19  -Y 0.19  +Z free  -Z 0.0
[claim] ok   motion lid translate 0..7 mm: free (expected free over the whole range)
[summary] 3 exports, 3 parts checked, 4 claims: 4 pass, 0 FAIL; 0 open warnings
```

There are claims for distances, keep-out volumes such as a screwdriver path, press fits,
and rotations that must reach a stop, like a bayonet. The summary also says what changed
since the previous run, which catches the edit that quietly did nothing or broke a fit
elsewhere. `publish` refuses while a claim fails or a warning is unexplained.

## Features

- An MCP endpoint with ten tools. The agent edits files and calls a single `run` tool; CAD
  work is a Python API it reads about in the built-in guides. This is the
  [code mode](https://blog.cloudflare.com/code-mode/) approach, and it keeps the tool list
  short enough to stay out of the agent's way.
- A sandbox with build123d, trimesh, manifold3d, numpy, scipy, shapely and matplotlib. It
  has no network access.
- Guides the agent reads before it starts: the workflow, project layout, build123d
  practice, design rules for FDM printing, how to turn photos and caliper readings into
  parameters. They are markdown files you can edit.
- A process that keeps the agent honest. Each project starts with a short spec that you
  confirm: how the part mounts, and every measurement with its source. Results of test
  prints are logged, and clearances that worked on your printer are offered to the next
  project.
- A web UI with a gallery, a 3D viewer for STL and 3MF, rendered README and print notes,
  reference photos you can upload from a phone camera, and an "Open in Bambu Studio" or
  "Open in OrcaSlicer" button.
- No database. A project is a folder, and each one has its own git history, with a commit
  every time the agent publishes a version.

Slicing stays on your computer. The server produces STL, STEP and 3MF.

## Quick start

You need a Linux machine with Docker and the compose plugin, about 3 GB of disk for the images and 4 GB of RAM.

```sh
git clone https://github.com/AYastrebov/modelshop.git
cd modelshop
./init.sh                                        # writes .env with a random token, creates ./projects
docker compose pull && docker compose up -d      # published images from ghcr.io
```

To build the images from the checkout instead, run `docker compose up -d --build`. The
first build takes several minutes.

Open <http://localhost:8090> and sign in with the token that `init.sh` printed. It is also
in `.env` as `MODELSHOP_TOKEN`. The sample box is built on the first start, so the gallery
is not empty.

## Connect an agent

With Claude Code:

```sh
claude mcp add --scope user --transport http modelshop http://localhost:8090/mcp \
  --header "Authorization: Bearer <your token>"
```

Other MCP clients need the same two things: the URL `http://<host>:8090/mcp` (streamable
HTTP) and an `Authorization: Bearer <token>` header. In a JSON config that is usually:

```json
{
  "mcpServers": {
    "modelshop": {
      "type": "http",
      "url": "http://localhost:8090/mcp",
      "headers": { "Authorization": "Bearer <your token>" }
    }
  }
}
```

Then ask for something:

> Use modelshop. In the sample-box project, make the box 120 mm wide and 20 mm tall, then
> show me the renders.

> Create a modelshop project for a wall hook that hangs on a 25 mm rail. I'll upload a
> photo of the rail with the caliper on it.

The agent calls `guide` first, which tells it how to work: where files go, how to check a
part, when to ask you for a measurement.

### The tools

| Tool | What it does |
|---|---|
| `guide` | Returns the instructions: workflow, layout, helper API, print-design rules |
| `list_projects`, `create_project`, `get_project` | Find, create and inspect projects |
| `read_file`, `write_file`, `edit_file` | Work on scripts and docs; photos and renders come back as images |
| `run` | Execute a script or inline Python in the sandbox and return output plus images |
| `log_print` | Record how a real print turned out, so later sessions and other projects learn from it |
| `publish` | Commit the current state and mark it finished in the web UI |

## Configuration

Everything is set in `.env`. `init.sh` creates it from `.env.example`.

| Variable | Default | Meaning |
|---|---|---|
| `MODELSHOP_TOKEN` | generated | The secret for agents, uploads and edits, and the sign-in for the web UI |
| `MODELSHOP_PUBLIC_READ` | `false` | `true` lets anyone who can reach the server browse and download without signing in |
| `MODELSHOP_BIND` | `127.0.0.1` | Address to listen on. `0.0.0.0` exposes it to your network |
| `MODELSHOP_PORT` | `8090` | Port for the web UI and the MCP endpoint |
| `MODELSHOP_DATA` | `./projects` | Where project folders are stored |
| `MODELSHOP_SLICER` | `bambu` | `bambu`, `orca` or `none`: which "Open in" button to show |
| `MODELSHOP_BED` | `256x256x256` | Your printer's build volume in mm, for the print check and the viewer grid |
| `MODELSHOP_RUNNER_CPUS`, `MODELSHOP_RUNNER_MEM` | `2`, `4g` | Limits for the sandbox |
| `MODELSHOP_VERSION` | `latest` | Image tag to run |
| `MODELSHOP_DOMAIN` | empty | Host name for the optional HTTPS setup |

Describe your printer and materials in `guides/printer.md`. Agents read that file before
they design anything.

## Deploying

On a home server, set `MODELSHOP_BIND=0.0.0.0` and open `http://<server>:8090` from your
devices. This is plain HTTP, so use it on a network you trust. If only your own devices can
reach the server, `MODELSHOP_PUBLIC_READ=true` saves you the sign-in.

Behind a VPN such as Tailscale or WireGuard, keep the default bind address and let the VPN
forward to port 8090, or bind to the VPN interface.

On a VPS with a public address, use HTTPS. The Caddy overlay gets a certificate from Let's
Encrypt:

```sh
# .env: MODELSHOP_DOMAIN=models.example.com, with DNS pointing at the server
docker compose -f compose.yaml -f compose.caddy.yaml up -d
```

Leave `MODELSHOP_PUBLIC_READ=false` there.

To push a checkout from your workstation to a server over SSH and build it there, run
`deploy/deploy.sh <ssh-host> [remote-dir]`.

## Security

- The token is the only credential. Anyone who has it can run Python in the sandbox and
  read or change every project. Use HTTPS or a VPN on any network that is not yours.
- The sandbox container has no internet or LAN access, no Linux capabilities, a read-only
  image, and limits on CPU, memory and processes. It can see all projects. It is a
  container and not a virtual machine, which is enough for your own agents and too little
  for strangers.
- By default nothing is readable without the token or a signed-in browser session. The
  slicer button uses a link that expires after 12 hours, because a slicer cannot sign in.
- Agents read whatever is in a project, including READMEs and photos. A project you import
  from someone else is untrusted input to your agent.

## Day to day

Reference photos go in through the References tab of a project, straight from a phone
camera if you like. The agent sees them with `read_file`.

To bring in models you already have, run this on the server:

```sh
deploy/import_project.sh <folder> <slug> "Title"
```

It copies the folder, measures the models under `out/` and renders a cover image.

Model scripts sometimes need a Python package the sandbox lacks. Add it to
`runner/pyproject.toml`, run `uv lock` in `runner/` and rebuild with
`docker compose up -d --build`.

The projects folder is all the state there is. Back it up by copying it. Update the
service with `git pull && docker compose pull && docker compose up -d`.

Images are published to `ghcr.io/ayastrebov/modelshop-app` and
`ghcr.io/ayastrebov/modelshop-runner` for x86-64 and arm64. `latest` follows the main
branch; set `MODELSHOP_VERSION` in `.env` to pin a release tag.

## How it works

```
agent ──MCP /mcp──▶ app (FastAPI) ──▶ runner (sandbox: build123d, trimesh, studio)
browser ──REST────▶ app (web UI)          │
                      └── projects folder ┘   plain files, one git repo per project
```

| Folder | Contents |
|---|---|
| `app/` | FastAPI: project store, REST API, MCP endpoint, static web UI |
| `runner/` | Sandbox image: job server and `studio`, the helper library scripts import |
| `web/` | Svelte 5 and three.js single-page UI |
| `guides/` | What the `guide` tool returns to agents |
| `samples/` | Projects installed on the first start |
| `deploy/` | Caddy config, SSH deploy script, import script |

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains the design decisions, the on-disk
layout and the REST API.

## Development

```sh
(cd runner && MODELSHOP_PROJECTS=/tmp/projects uv run uvicorn runner_server.app:app --port 8001)
(cd app && MODELSHOP_PROJECTS=/tmp/projects MODELSHOP_RUNNER_URL=http://127.0.0.1:8001 \
   MODELSHOP_TOKEN=dev uv run uvicorn modelshop.main:app --port 8090)
(cd web && npm install && npm run dev)      # UI on :5173, proxies /api to :8090
MODELSHOP_TOKEN=dev app/.venv/bin/python app/tests/e2e_mcp.py   # end to end through MCP
```

Run this way, the runner is an ordinary process with network access. The isolation comes
from `compose.yaml`.

## Status

This is a personal project, shared as it is. It runs on x86-64 Linux. Images are also
built for arm64, but nobody has run them yet. The Caddy overlay and the OrcaSlicer button
are untested against a real deployment as well, so expect to adjust them.

## License

[MIT](LICENSE)
