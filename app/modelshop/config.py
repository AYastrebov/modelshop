"""Settings, all from the environment."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

VERSION = "0.1.0"


@dataclass(frozen=True)
class Settings:
    projects: Path
    guides: Path
    web: Path
    runner_url: str
    token: str
    public_url: str
    public_read: bool
    slicer: str
    bed: tuple[float, float, float]
    samples: Path
    seed_samples: bool

    @property
    def auth_required(self) -> bool:
        return bool(self.token)


def _flag(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return default if not value else value in {"1", "true", "yes", "on"}


def _bed() -> tuple[float, float, float]:
    try:
        x, y, z = (float(v) for v in re.split(r"[x, ]+", os.environ.get("MODELSHOP_BED", "256x256x256").strip()))
        return (x, y, z)
    except ValueError:
        return (256.0, 256.0, 256.0)


def load() -> Settings:
    here = Path(__file__).resolve().parent.parent.parent
    return Settings(
        projects=Path(os.environ.get("MODELSHOP_PROJECTS", "/projects")).resolve(),
        guides=Path(os.environ.get("MODELSHOP_GUIDES", here / "guides")).resolve(),
        web=Path(os.environ.get("MODELSHOP_WEB", here / "web" / "dist")).resolve(),
        runner_url=os.environ.get("MODELSHOP_RUNNER_URL", "http://runner:8001").rstrip("/"),
        token=os.environ.get("MODELSHOP_TOKEN", "").strip(),
        public_url=os.environ.get("MODELSHOP_PUBLIC_URL", "").strip().rstrip("/"),
        public_read=_flag("MODELSHOP_PUBLIC_READ", False),
        slicer=slicer if (slicer := os.environ.get("MODELSHOP_SLICER", "bambu").strip().lower()) in {"bambu", "orca", "none"} else "bambu",
        bed=_bed(),
        samples=Path(os.environ.get("MODELSHOP_SAMPLES", here / "samples")).resolve(),
        seed_samples=_flag("MODELSHOP_SEED_SAMPLES", True),
    )


settings = load()
