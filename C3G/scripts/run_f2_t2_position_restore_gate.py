#!/usr/bin/env python3
"""Run the single formal F2-T2 canonical Position exact-restore gate."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from c3g.action.adapter import EEFDeltaAdapter
from c3g.experiments.position_restore_gate import (
    FAIL,
    PASS,
    array_identity_hash,
    build_frozen_actions,
    closure_mismatch_fields,
    compare_repeat_rows,
    executed_action_hash,
)
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
)
from c3g.sim.libero_state import (
    LIBERO_SNAPSHOT_SCHEMA,
    LiberoStateClosure,
    LiberoStateError,
    restore_libero_state,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


BLOCKED = "PIPELINE_BLOCKED"
ALLOWED = {PASS, FAIL, BLOCKED}


def _git_commit(root: Path) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()


def _version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "MISSING"


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _validate_protocol(root: Path, protocol: dict[str, Any], config_path: Path) -> None:
    if protocol.get("status") != "F2_T2_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise RuntimeError("F2-T2 protocol is not locked and unexecuted")
    if protocol.get("config_sha256") != sha256_file(config_path):
        raise RuntimeError("F2-T2 frozen config hash drift")
    for relative, expected in protocol.get("source_sha256", {}).items():
        if sha256_file(root / relative) != expected:
            raise RuntimeError(f"F2-T2 protocol source drift: {relative}")


def _validate_runtime(root: Path, config: dict[str, Any]) -> dict[str, Any]:
    expected_prefix = Path(config["canonical_runtime_root"]).resolve()
    if Path(sys.prefix).resolve() != expected_prefix:
        raise RuntimeError(f"formal interpreter is not canonical: {sys.prefix}")
    expected_versions = config["canonical_simulator_identity"]
    observed_versions = {
        "libero": _version("libero"),
        "robosuite": _version("robosuite"),
        "mujoco": _version("mujoco"),
        "torch": _version("torch"),
    }
    if observed_versions != expected_versions:
        raise RuntimeError(
            f"canonical simulator identity drift: {observed_versions} != {expected_versions}"
        )
    renderer_keys = {
        "mujoco_gl": "MUJOCO_GL",
        "pyopengl_platform": "PYOPENGL_PLATFORM",
        "libgl_always_software": "LIBGL_ALWAYS_SOFTWARE",
        "mesa_loader_driver_override": "MESA_LOADER_DRIVER_OVERRIDE",
    }
    renderer_observed = {
        name: os.environ.get(environment_name, "")
        for name, environment_name in renderer_keys.items()
    }
    if renderer_observed != config["renderer_identity"]:
        raise RuntimeError("frozen renderer identity drift")
    assert_cpu_only(
        config_device="cpu",
        source_paths=(root / "c3g", root / "scripts"),
    )
    return {
        "python": sys.executable,
        "prefix": sys.prefix,
        **observed_versions,
        "renderer": renderer_observed,
    }


def _write_outputs(
    *,
    output_dir: Path,
    root_report_json: Path,
    root_report_md: Path,
    report: dict[str, Any],
    rows: list[dict[str, Any]],
    mismatches: list[dict[str, Any]],
    events: list[dict[str, Any]],
    config: dict[str, Any],
    protocol: dict[str, Any],
) -> None:
    temporary = output_dir.parent / f".{output_dir.name}.tmp"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    _write_json(temporary / "F2_T2_RESTORE_REPORT.json", report)
    _write_json(temporary / "config.snapshot.json", config)
    _write_json(temporary / "protocol.snapshot.json", protocol)
    _write_json(temporary / "closure_mismatches.json", mismatches)
    with (temporary / "restore_repeat_rows.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    with (temporary / "execution_events.jsonl").open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
    root_report_json.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    root_report_md.write_text(
        "\n".join(
            [
                "# F2-T2 Canonical Position Exact Restore Gate",
                "",
                "## Material Passport",
                "",
                "- Origin Skill: experiment-agent",
                "- Origin Mode: run",
                f"- Origin Date: {report['created_at_utc']}",
                "- Verification Status: VERIFIED",
                "- Version Label: f2_t2_restore_result_v1",
                "",
                f"Status: `{report['status']}`",
                "",
                f"Reason: {report['reason']}",
                "",
                f"Comparisons: {report['comparison_count']}/4",
                f"Repeat rows: {report['repeat_row_count']}/12",
                f"All restore comparisons exact: `{report['all_comparisons_exact']}`",
                f"Mismatch fields: {len(report['mismatch_fields'])}",
                "",
                "No policy was called and no candidate, Selector, or Critic work was run.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    files = {
        path.name: sha256_file(path)
        for path in sorted(temporary.iterdir())
        if path.is_file()
    }
    files[root_report_json.name] = sha256_file(root_report_json)
    files[root_report_md.name] = sha256_file(root_report_md)
    manifest = {
        "schema_version": "c3g_f2_t2_position_restore_manifest_v1",
        "status": report["status"],
        "f2_t3_authorized": report["status"] == PASS,
        "files_sha256": files,
        "report_sha256": sha256_json(report),
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _write_json(temporary / "F2_T2_RESTORE_MANIFEST.json", manifest)
    temporary.replace(output_dir)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--report-json",
        type=Path,
        default=Path("POSITION_TASK_CANONICAL_RESTORE_REPORT.json"),
    )
    parser.add_argument(
        "--report-md",
        type=Path,
        default=Path("POSITION_TASK_CANONICAL_RESTORE_REPORT.md"),
    )
    parser.add_argument("--parents", type=int, required=True)
    parser.add_argument("--actions-per-parent", type=int, required=True)
    parser.add_argument("--repeats", type=int, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    for path in (args.output_dir, args.report_json, args.report_md):
        if path.exists():
            raise RuntimeError(f"formal F2-T2 output exists; refusing overwrite: {path}")

    config = json.loads(args.config.read_text(encoding="utf-8"))
    protocol = json.loads(args.protocol.read_text(encoding="utf-8"))
    _validate_protocol(root, protocol, args.config)
    registered = (
        int(config["parents"]),
        int(config["actions_per_parent"]),
        int(config["repeats"]),
    )
    if (args.parents, args.actions_per_parent, args.repeats) != registered:
        raise RuntimeError("F2-T2 bounds differ from frozen 2/2/3 protocol")
    if registered != (2, 2, 3) or int(config["execution_prefix"]) != 5:
        raise RuntimeError("F2-T2 frozen bounds must be parents=2/actions=2/repeats=3/prefix=5")

    rows: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    mismatch_fields: list[dict[str, Any]] = []
    inventories: list[dict[str, Any]] = []
    environment_identities: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = [
        {
            "event": "formal_gate_started",
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "collector_git_commit": _git_commit(root),
        }
    ]
    status = PASS
    reason = "all canonical Position restore and repeated outcome comparisons exact"
    runtime_identity: dict[str, Any] = {}
    formal_mismatch = False
    try:
        runtime_identity = _validate_runtime(root, config)
        if config["closure_schema"] != LIBERO_SNAPSHOT_SCHEMA:
            raise RuntimeError("closure schema drift")
        actions = build_frozen_actions(config)
        EEFDeltaAdapter(translation_scale_m=0.01, rotation_scale_rad=0.05).validate(
            actions[0]
        )
        for parent in config["parent_selection"]:
            parent_index = int(parent["parent_index"])
            adapter = PositionTaskTransplantAdapter(
                PositionTaskTransplantConfig(
                    suite=config["suite"],
                    task_id=int(config["task_id"]),
                    episode_index=int(parent["episode_index"]),
                    seed=int(parent["environment_seed"]),
                    code_root=Path(config["code_root"]),
                    data_root=Path(config["data_root"]),
                    identity_path=root / config["benchmark_identity_path"],
                    canonical_runtime_root=Path(config["canonical_runtime_root"]),
                    observation_size=int(config["observation_size"]),
                    settle_steps=int(config["settle_steps"]),
                    renderer_offsamples=int(config["renderer_offsamples"]),
                    control_mode=config["control_mode"],
                    max_episode_steps=int(config["max_episode_steps"]),
                )
            )
            try:
                adapter.reset()
                definition = adapter.task_definition
                if definition is None or definition.identity != config["task_definition_identity"]:
                    raise RuntimeError("task-definition identity drift")
                init_table = _load_init_states(definition.init_state_path)
                init_row_hash = array_identity_hash(
                    init_table[int(parent["episode_index"])]
                )
                if init_row_hash != parent["init_state_row_sha256"]:
                    raise RuntimeError("selected Position init-state row hash drift")
                environment_identities.append(adapter.environment_identity)
                snapshot = adapter.save_state()
                if snapshot.schema_version != config["closure_schema"]:
                    raise RuntimeError("captured closure schema drift")
                if len(snapshot.closure.payload) != int(config["expected_closure_field_count"]):
                    raise RuntimeError(
                        f"closure field count drift: {len(snapshot.closure.payload)}"
                    )
                inventories.append(
                    {
                        "parent_index": parent_index,
                        "episode_index": int(parent["episode_index"]),
                        "environment_seed": int(parent["environment_seed"]),
                        "position_init_state_identity_sha256": init_row_hash,
                        "snapshot_closure_hash": snapshot.state_hash,
                        "snapshot_observation_hash": snapshot.observation_hash,
                        "closure_field_count": len(snapshot.closure.payload),
                        "closure_section_counts": dict(snapshot.closure.section_counts),
                        "task_definition_identity_sha256": definition.identity[
                            "identity_sha256"
                        ],
                    }
                )
                for action_index, action in enumerate(actions):
                    action_rows: list[dict[str, Any]] = []
                    expected_action_hash = config["deterministic_safe_actions"][
                        action_index
                    ]["executed_prefix_sha256"]
                    for repeat_index in range(args.repeats):
                        restore_libero_state(
                            adapter.env,
                            snapshot.closure.payload,
                            expected_environment_seed=int(parent["environment_seed"]),
                        )
                        restored = LiberoStateClosure.capture(
                            adapter.env,
                            environment_seed=int(parent["environment_seed"]),
                        )
                        post_observation_hash = adapter.observation_hash()
                        field_rows = closure_mismatch_fields(
                            snapshot.closure.payload, restored.payload
                        )
                        row: dict[str, Any] = {
                            "parent_index": parent_index,
                            "episode_index": int(parent["episode_index"]),
                            "environment_seed": int(parent["environment_seed"]),
                            "action_index": action_index,
                            "action_name": config["deterministic_safe_actions"][
                                action_index
                            ]["name"],
                            "repeat_index": repeat_index,
                            "initial_closure_hash": snapshot.state_hash,
                            "initial_observation_hash": snapshot.observation_hash,
                            "snapshot_closure_hash": snapshot.state_hash,
                            "post_restore_closure_hash": restored.state_hash,
                            "post_restore_observation_hash": post_observation_hash,
                            "executed_action_hash": executed_action_hash(
                                action, int(config["execution_prefix"])
                            ),
                            "task_definition_identity_sha256": definition.identity[
                                "identity_sha256"
                            ],
                            "position_init_state_identity_sha256": init_row_hash,
                            "closure_mismatch_count": len(field_rows),
                        }
                        rows.append(row)
                        if field_rows or restored.state_hash != snapshot.state_hash or (
                            post_observation_hash != snapshot.observation_hash
                        ):
                            for mismatch in field_rows:
                                mismatch_fields.append(
                                    {
                                        "parent_index": parent_index,
                                        "action_index": action_index,
                                        "repeat_index": repeat_index,
                                        **mismatch,
                                    }
                                )
                            if post_observation_hash != snapshot.observation_hash:
                                mismatch_fields.append(
                                    {
                                        "parent_index": parent_index,
                                        "action_index": action_index,
                                        "repeat_index": repeat_index,
                                        "field": "observation/tree_hash",
                                        "kind": "value_mismatch",
                                        "expected_sha256": snapshot.observation_hash,
                                        "actual_sha256": post_observation_hash,
                                    }
                                )
                            formal_mismatch = True
                            status = FAIL
                            reason = "canonical Position post-restore exact equality mismatch"
                            events.append(
                                {
                                    "event": "formal_exact_mismatch",
                                    "parent_index": parent_index,
                                    "action_index": action_index,
                                    "repeat_index": repeat_index,
                                    "mismatch_count": len(mismatch_fields),
                                }
                            )
                            break
                        result = adapter.step_action_chunk(
                            action, execution_prefix=int(config["execution_prefix"])
                        )
                        row.update(
                            {
                                "final_closure_hash": result.final_state_hash,
                                "final_observation_hash": adapter.observation_hash(),
                                "progress": result.progress,
                                "terminal_success": result.terminal_success,
                                "failure_signals": dict(result.failure_signals),
                                "steps_executed": result.steps_executed,
                            }
                        )
                        action_rows.append(row)
                    if formal_mismatch:
                        break
                    comparisons.append(
                        {
                            "parent_index": parent_index,
                            "action_index": action_index,
                            **compare_repeat_rows(
                                action_rows,
                                snapshot_closure_hash=snapshot.state_hash,
                                snapshot_observation_hash=snapshot.observation_hash,
                                expected_action_hash=expected_action_hash,
                                expected_task_definition_sha256=definition.identity[
                                    "identity_sha256"
                                ],
                                expected_init_state_sha256=init_row_hash,
                                execution_prefix=int(config["execution_prefix"]),
                            ),
                        }
                    )
                if formal_mismatch:
                    break
            finally:
                adapter.close()
            if formal_mismatch:
                break
        if not formal_mismatch and (
            len(comparisons) != 4
            or len(rows) != 12
            or not all(comparison["all_exact"] for comparison in comparisons)
        ):
            status = FAIL
            reason = "registered repeat comparison count or exactness mismatch"
    except LiberoStateError as exc:
        status = FAIL
        reason = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        status = BLOCKED
        reason = f"{type(exc).__name__}: {exc}"

    events.append(
        {
            "event": "formal_gate_finished",
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "comparison_count": len(comparisons),
            "repeat_row_count": len(rows),
        }
    )
    report = {
        "schema_version": "c3g_f2_t2_position_restore_report_v1",
        "status": status,
        "reason": reason,
        "created_at_utc": events[-1]["at_utc"],
        "f2_t3_authorized": status == PASS,
        "registered_bounds": {
            "suite": config["suite"],
            "task_id": int(config["task_id"]),
            "parents": 2,
            "actions_per_parent": 2,
            "repeats": 3,
            "execution_prefix": 5,
        },
        "comparison_count": len(comparisons),
        "repeat_row_count": len(rows),
        "all_post_restore_closure_hashes_exact": status == PASS
        and all(comparison["post_restore_closure_exact"] for comparison in comparisons),
        "all_post_restore_observation_hashes_exact": status == PASS
        and all(comparison["post_restore_observation_exact"] for comparison in comparisons),
        "all_repeated_final_action_outcome_exact": status == PASS
        and all(comparison["all_exact"] for comparison in comparisons),
        "all_comparisons_exact": status == PASS
        and len(comparisons) == 4
        and all(comparison["all_exact"] for comparison in comparisons),
        "comparisons": comparisons,
        "repeat_rows": rows,
        "mismatch_fields": mismatch_fields,
        "snapshot_inventories": inventories,
        "environment_identities": environment_identities,
        "runtime_identity": runtime_identity,
        "task_definition_identity": config["task_definition_identity"],
        "parent_selection": config["parent_selection"],
        "deterministic_safe_actions": config["deterministic_safe_actions"],
        "closure_schema": config["closure_schema"],
        "expected_closure_field_count": config["expected_closure_field_count"],
        "config_sha256": sha256_file(args.config),
        "protocol_sha256": sha256_file(args.protocol),
        "collector_git_commit": _git_commit(root),
        "policy_called": False,
        "local_policy_loaded": False,
        "candidate_generated": False,
        "selector_or_critic_trained": False,
        "native_isolated_worker_used": False,
        "closure_modified_or_relaxed": False,
    }
    _write_outputs(
        output_dir=args.output_dir,
        root_report_json=args.report_json,
        root_report_md=args.report_md,
        report=report,
        rows=rows,
        mismatches=mismatch_fields,
        events=events,
        config=config,
        protocol=protocol,
    )
    print(json.dumps({"status": status, "reason": reason, "comparisons": len(comparisons), "repeat_rows": len(rows), "mismatch_fields": len(mismatch_fields)}))
    return 0 if status == PASS else (2 if status == FAIL else 3)


if __name__ == "__main__":
    raise SystemExit(main())
