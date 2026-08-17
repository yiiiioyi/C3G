#!/usr/bin/env python3
"""Run and report the 72-episode F2-T4 Base-only Position screen."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from c3g.experiments.position_base_screen import (
    NOT_RESCUABLE,
    SELECTED,
    TOO_EASY,
    run_position_base_screen,
    validate_output,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file


BLOCKED = "PIPELINE_BLOCKED"


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--report-json", type=Path, default=Path("POSITION_BASE_DIFFICULTY_SCREEN_REPORT.json")
    )
    parser.add_argument(
        "--report-md", type=Path, default=Path("POSITION_BASE_DIFFICULTY_SCREEN_REPORT.md")
    )
    parser.add_argument(
        "--failure-json", type=Path, default=Path("POSITION_BASE_DIFFICULTY_SCREEN_FAILURE.json")
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.output_dir.resolve() != root / "outputs/f2_t4_position_base_screen":
        raise RuntimeError("F2-T4 output path differs from frozen path")
    for path in (args.report_json, args.report_md, args.failure_json):
        if path.exists():
            raise RuntimeError(f"F2-T4 root output exists: {path}")
    config = json.loads(args.config.read_text(encoding="utf-8"))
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
        raise RuntimeError("F2-T4 renderer identity drift")
    if Path(sys.prefix).resolve() != Path(config["canonical_runtime_root"]).resolve():
        raise RuntimeError("F2-T4 interpreter is not canonical")
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    try:
        report = run_position_base_screen(
            config_path=args.config,
            protocol_path=args.protocol,
            repo_root=root,
        )
        report = validate_output(args.output_dir)
    except Exception as exc:
        failure = {
            "schema_version": "c3g_f2_t4_position_base_screen_failure_v1",
            "status": BLOCKED,
            "reason": f"{type(exc).__name__}: {exc}",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "config_sha256": sha256_file(args.config),
            "protocol_sha256": sha256_file(args.protocol),
            "candidate_generation_used": False,
            "selector_or_critic_trained": False,
            "local_policy_loaded": False,
            "service_started_or_restarted_by_collector": False,
        }
        _write_json(args.failure_json, failure)
        print(json.dumps(failure))
        return 3
    args.report_json.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    selected = report.get("selected_primary_task")
    args.report_md.write_text(
        "\n".join(
            [
                "# F2-T4 Position Base-only Difficulty Screen",
                "",
                "## Material Passport",
                "",
                "- Origin Skill: experiment-agent",
                "- Origin Mode: run",
                f"- Origin Date: {datetime.now(timezone.utc).isoformat()}",
                "- Verification Status: VERIFIED",
                "- Version Label: f2_t4_base_screen_v1",
                "",
                f"Status: `{report['status']}`",
                "",
                f"Episodes: {report['episode_count']}/72",
                f"Provider requests: {report['provider_request_count']}",
                f"Infrastructure failures: {report['infrastructure_failure_count']}",
                f"Policy action rejections: {report['policy_action_rejection_count']}",
                f"Selected primary task: `{selected}`",
                "",
                "Task selection used Base-policy outcomes only. No candidate, Selector, Critic, legacy cache, or local policy was used.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "episodes": report["episode_count"],
                "provider_requests": report["provider_request_count"],
                "selected_primary_task": selected,
            }
        )
    )
    return 0 if report["status"] in {SELECTED, TOO_EASY, NOT_RESCUABLE} else 2


if __name__ == "__main__":
    raise SystemExit(main())
