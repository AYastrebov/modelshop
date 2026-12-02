# Packages in the sandbox

Scripts run with the Python environment of the runner container. It has no network access,
so `pip install` and inline script dependencies (`# /// script`) do not work there.

If a model needs a library that is missing, tell the user: the owner of the server adds it
to `runner/pyproject.toml`, runs `uv lock` in `runner/` and rebuilds
(`docker compose up -d --build`). Until then, work with what is installed.
