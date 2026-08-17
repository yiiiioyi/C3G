"""Reproducible runtime configuration for CPU-only C3G runs."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

from c3g.utils.hashing import sha256_json


_EXPERIMENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


@dataclass(frozen=True)
class RuntimeConfig:
    experiment_name: str
    seed: int
    device: str
    threads: int
    output_root: Path
    experiment_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.experiment_name.strip():
            raise ValueError("experiment_name must not be empty")
        if self.seed < 0:
            raise ValueError("seed must be non-negative")
        if self.device.strip().lower() != "cpu":
            raise ValueError("C3G runtime config only supports device='cpu'")
        if not 1 <= self.threads <= 4:
            raise ValueError("threads must be between 1 and 4 for C3G CPU runs")
        if self.experiment_id is not None and not _EXPERIMENT_ID_RE.fullmatch(
            self.experiment_id
        ):
            raise ValueError("experiment_id contains unsupported characters")

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "RuntimeConfig":
        allowed = {
            "experiment_name",
            "seed",
            "device",
            "threads",
            "output_root",
            "experiment_id",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(f"unknown runtime config keys: {unknown}")
        missing = sorted(
            {"experiment_name", "seed", "device", "threads", "output_root"} - set(raw)
        )
        if missing:
            raise ValueError(f"missing runtime config keys: {missing}")
        return cls(
            experiment_name=str(raw["experiment_name"]),
            seed=int(raw["seed"]),
            device=str(raw["device"]),
            threads=int(raw["threads"]),
            output_root=Path(str(raw["output_root"])),
            experiment_id=(
                None if raw.get("experiment_id") is None else str(raw["experiment_id"])
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["output_root"] = str(self.output_root)
        return result

    def resolved_experiment_id(self) -> str:
        if self.experiment_id is not None:
            return self.experiment_id
        digest = sha256_json(self.to_dict())[:10]
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", self.experiment_name).strip("-")
        return f"{safe_name}-s{self.seed}-{digest}"


def load_runtime_config(path: Path | str) -> RuntimeConfig:
    """Load a dependency-free JSON runtime configuration."""

    config_path = Path(path)
    if config_path.suffix.lower() != ".json":
        raise ValueError("P0-T3 runtime configs must use dependency-free .json files")
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("runtime config root must be an object")
    return RuntimeConfig.from_mapping(raw)
