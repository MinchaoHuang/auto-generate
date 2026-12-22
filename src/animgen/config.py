"""读取 TOML 配置（只有工具配置，没有模型配置）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config" / "animgen.toml"


@dataclass
class Config:
    path: Path
    generators: dict[str, Any]
    studio: dict[str, Any]
    pipeline: dict[str, Any]
    hard_check: dict[str, Any]
    publish: dict[str, Any] = field(default_factory=dict)

    def resolve(self, key: str) -> Path:
        """把 pipeline 里的相对目录解析到 repo 根目录下。"""
        p = Path(self.pipeline[key])
        return p if p.is_absolute() else REPO_ROOT / p


def load_config(path: str | os.PathLike | None = None) -> Config:
    path = Path(path) if path else DEFAULT_CONFIG
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    return Config(
        path=path,
        generators=raw.get("generators", {"enabled": []}),
        studio=raw.get("studio", {"client": "fake"}),
        pipeline=raw.get("pipeline", {"library_dir": "library", "out_dir": "out"}),
        hard_check=raw.get("hard_check", {}),
        publish=raw.get("publish", {}),
    )
