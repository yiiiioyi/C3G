#!/usr/bin/env python3
"""Run the path-corrected R1-T5 recovery without touching the failed archive."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.r5_locked_input_recovery import (
    R5LockedInputError,
    validate_recovery_preconditions,
    write_authority_report,
)
from c3g.experiments.termination_revalidation import run_revalidation, validate_output
from c3g.utils.cpu_guard import assert_cpu_only


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="configs/f2_r1_t5_deterministic_revalidation_recovery_v1.json",
        type=Path,
    )
    parser.add_argument(
        "--protocol", default="F2_R1_R5_RECOVERY_PROTOCOL.json", type=Path
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/r5_locked_input_recovery.py",
            root / "c3g/experiments/termination_revalidation.py",
            root / "c3g/experiments/position_base_screen.py",
            root / "c3g/sim/libero.py",
            Path(__file__),
        ),
    )
    config = json.loads(args.config.read_text(encoding="utf-8"))
    try:
        authority = validate_recovery_preconditions(root, config)
        authority_path = root / config["authority_report"]
        write_authority_report(authority_path, authority)
        report = run_revalidation(
            repo_root=root, config_path=args.config, protocol_path=args.protocol
        )
        report = validate_output(root / config["output_dir"])
        _write_json(root / config["root_authority_report"], authority)
        print(json.dumps({"authority": authority, "revalidation": report}, sort_keys=True))
        return 0 if report["status"].endswith("PASS") else 2
    except R5LockedInputError as exc:
        failure = {
            "schema_version": "c3g_f2_r1_r5_recovery_failure_v1",
            "status": "PIPELINE_BLOCKED_LOCKED_INPUT_DRIFT",
            "reason": f"{type(exc).__name__}: {exc}",
            "candidate_generation_used": False,
            "selector_or_critic_trained": False,
            "service_started_or_restarted_by_collector": False,
        }
        _write_json(root / "F2_R1_R5_RECOVERY_FAILURE.json", failure)
        print(json.dumps(failure, sort_keys=True))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
