"""Create a traceable, CPU-only experiment directory."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from c3g.config import RuntimeConfig, load_runtime_config
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json
from c3g.utils.logging import atomic_write_json
from c3g.utils.seed import seed_everything


@dataclass(frozen=True)
class PreparedRun:
    experiment_id: str
    output_dir: Path
    manifest_path: Path
    config_snapshot_path: Path
    git_commit: str


def git_commit_or_unavailable(project_root: Path | str) -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(project_root),
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, OSError):
        return "unavailable"
    commit = result.stdout.strip()
    return commit if commit else "unavailable"


def _write_or_verify_json(path: Path, payload: Any) -> None:
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing != payload:
            raise RuntimeError(f"refusing to overwrite mismatched artifact: {path}")
        return
    atomic_write_json(path, payload)


def prepare_run(
    config_path: Path | str,
    *,
    output_dir: Optional[Path | str] = None,
    project_root: Optional[Path | str] = None,
) -> PreparedRun:
    config_path = Path(config_path).resolve()
    config: RuntimeConfig = load_runtime_config(config_path)
    assert_cpu_only(config_device=config.device)
    seed_report = seed_everything(config.seed, threads=config.threads)

    root = (
        Path(project_root).resolve()
        if project_root is not None
        else config_path.parent.parent.resolve()
    )
    experiment_id = config.resolved_experiment_id()
    if output_dir is None:
        output_root = config.output_root
        if not output_root.is_absolute():
            output_root = root / output_root
        run_dir = output_root / experiment_id
    else:
        run_dir = Path(output_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)

    config_payload = config.to_dict()
    config_snapshot_path = run_dir / "config.snapshot.json"
    _write_or_verify_json(config_snapshot_path, config_payload)
    git_commit = git_commit_or_unavailable(root)
    manifest = {
        "schema_version": "c3g_run_manifest_v1",
        "experiment_id": experiment_id,
        "config_sha256": sha256_json(config_payload),
        "config_snapshot_sha256": sha256_file(config_snapshot_path),
        "git_commit": git_commit,
        "seed_report": seed_report.to_dict(),
        "cpu_only": True,
    }
    manifest_path = run_dir / "run_manifest.json"
    _write_or_verify_json(manifest_path, manifest)
    return PreparedRun(
        experiment_id=experiment_id,
        output_dir=run_dir,
        manifest_path=manifest_path,
        config_snapshot_path=config_snapshot_path,
        git_commit=git_commit,
    )
