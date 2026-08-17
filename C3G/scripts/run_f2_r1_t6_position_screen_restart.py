#!/usr/bin/env python3
"""Run the fresh 72-episode F2-R1-T6 Position Base-only screen."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.position_base_screen import run_position_base_screen, validate_output
from c3g.experiments.t6_position_screen_restart import (
    BLOCKED,
    T6ScreenRestartError,
    validate_t6_preconditions,
    write_preflight_output,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/f2_r1_t6_position_base_screen_restart_v1.json"),
    )
    parser.add_argument(
        "--protocol", type=Path, default=Path("F2_R1_T6_POSITION_BASE_SCREEN_PROTOCOL.json")
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config_path = args.config if args.config.is_absolute() else root / args.config
    protocol_path = args.protocol if args.protocol.is_absolute() else root / args.protocol
    config = json.loads(config_path.read_text(encoding="utf-8"))
    renderer_mapping = {
        "mujoco_gl": "MUJOCO_GL",
        "pyopengl_platform": "PYOPENGL_PLATFORM",
        "libgl_always_software": "LIBGL_ALWAYS_SOFTWARE",
        "mesa_loader_driver_override": "MESA_LOADER_DRIVER_OVERRIDE",
    }
    observed = {
        key: os.environ.get(environment_name, "")
        for key, environment_name in renderer_mapping.items()
    }
    if observed != config["renderer_identity"]:
        raise RuntimeError("T6 renderer identity drift")
    if Path(sys.prefix).resolve() != Path(config["canonical_runtime_root"]).resolve():
        raise RuntimeError("T6 interpreter is not canonical")
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/position_base_screen.py",
            root / "c3g/experiments/t6_position_screen_restart.py",
            Path(__file__),
        ),
    )
    failure_path = root / config["failure_report"]
    if failure_path.exists():
        raise RuntimeError("T6 failure report already exists")
    try:
        preflight = validate_t6_preconditions(root, config)
        write_preflight_output(root / config["preflight_output_dir"], preflight)
        report = run_position_base_screen(
            config_path=config_path,
            protocol_path=protocol_path,
            repo_root=root,
        )
        report = validate_output(root / config["output_dir"])
    except Exception as exc:
        failure = {
            "schema_version": "c3g_f2_r1_t6_position_base_screen_failure_v1",
            "status": BLOCKED,
            "reason": f"{type(exc).__name__}: {exc}",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "config_sha256": sha256_file(config_path),
            "protocol_sha256": sha256_file(protocol_path),
            "candidate_generation_used": False,
            "opportunity_run": False,
            "selector_or_critic_trained": False,
            "service_started_or_restarted_by_collector": False,
            "automatic_retry": False,
        }
        _write_json(failure_path, failure)
        print(json.dumps(failure, sort_keys=True))
        return 3
    print(
        json.dumps(
            {
                "status": report["status"],
                "episodes": report["episode_count"],
                "provider_requests": report["provider_request_count"],
                "selected_primary_task": report["selected_primary_task"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
