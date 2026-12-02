# Sandbox that executes modelling scripts. It gets no network (see compose.yaml).
FROM python:3.12-slim-bookworm

# Mesa's software OpenGL for off-screen renders (VTK), fonts for matplotlib.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglx-mesa0 libegl1 libosmesa6 libxrender1 libxext6 libx11-6 \
        libgomp1 fontconfig fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /usr/local/bin/uv

WORKDIR /opt/runner
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --compile-bytecode

COPY studio ./studio
COPY runner_server ./runner_server

ENV PATH=/opt/runner/.venv/bin:$PATH \
    PYTHONPATH=/opt/runner \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp/home \
    MPLCONFIGDIR=/tmp/home/.matplotlib \
    XDG_CACHE_HOME=/tmp/home/.cache \
    PYVISTA_OFF_SCREEN=true \
    VTK_DEFAULT_OPENGL_WINDOW=vtkOSOpenGLRenderWindow \
    MODELSHOP_PROJECTS=/projects

EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8001/health', timeout=3)"
CMD ["uvicorn", "runner_server.app:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
