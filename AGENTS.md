# modelshop

Self-hosted service for designing 3D-printable parts with AI agents: MCP endpoint, web UI
and a CAD sandbox.

- `README.md`: what it is, how to run and deploy it, development commands.
- `docs/ARCHITECTURE.md`: components, decisions and their reasons, on-disk layout, API.
  Read it before changing behaviour.
- `guides/`: the instructions the service gives to modelling agents. Changing how agents
  should work means editing these; they are mounted, so no rebuild is needed.

After a change, run `app/tests/e2e_mcp.py` against a running stack. It creates the project
`e2e-test-box`; delete that folder from the projects directory afterwards.

The repository is public: keep host names, tokens, addresses and personal models out of it.
Deployment-specific settings belong in `.env` on the server, which is git-ignored.
