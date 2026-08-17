#!/usr/bin/env python3
"""Audit official LIBERO-PRO Position tasks on the canonical CPU runtime."""

from __future__ import annotations

import argparse
import importlib.metadata
import inspect
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from c3g.benchmarks.libero_pro_installation import OFFICIAL_CODE_COMMIT, REQUIRED_SUITES
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    CANONICAL_RUNTIME_ROOT,
    DEFAULT_CODE_ROOT,
    DEFAULT_DATA_ROOT,
    DEFAULT_IDENTITY_PATH,
    DEFAULT_MAX_EPISODE_STEPS,
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
    build_libero_policy_state,
    load_official_position_task_map,
)
from c3g.utils.hashing import sha256_file, sha256_json


PASS = "POSITION_TASK_TRANSPLANT_COMPATIBLE"
FAIL = "TASK_TRANSPLANT_INCOMPATIBLE"


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *args], text=True, stderr=subprocess.STDOUT
    ).strip()


def _version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "MISSING"


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _normalize_base_domain_source(value: str) -> str:
    """Remove only the installed-runtime asset-root resolution patch."""

    value = value.replace("from libero.libero import get_assets_path\n", "")
    value = value.replace(
        "        # Load assets from HuggingFace Hub or local installation\n", ""
    )
    value = value.replace(
        '        self.custom_asset_dir = os.path.abspath(os.path.join(DIR_PATH, "../assets"))',
        "        self.custom_asset_dir = <ASSET_ROOT>",
    )
    return value.replace(
        "        self.custom_asset_dir = get_assets_path()",
        "        self.custom_asset_dir = <ASSET_ROOT>",
    )


def _source_hashes(code_root: Path) -> dict[str, Any]:
    import libero.libero.envs.bddl_base_domain as canonical_base
    import libero.libero.envs.problems.libero_tabletop_manipulation as canonical_problem

    official_envs = code_root / "libero/libero/envs"
    rows = {}
    for name, canonical_module, relative in (
        ("problem", canonical_problem, "problems/libero_tabletop_manipulation.py"),
        ("base_domain", canonical_base, "bddl_base_domain.py"),
    ):
        official = official_envs / relative
        canonical = Path(inspect.getfile(canonical_module)).resolve()
        rows[name] = {
            "official_path": str(official.resolve()),
            "official_sha256": sha256_file(official),
            "canonical_path": str(canonical),
            "canonical_sha256": sha256_file(canonical),
            "byte_exact": sha256_file(official) == sha256_file(canonical),
        }
    # The tabletop problem owns Position success evaluation and must be exact.
    rows["success_predicate_exact"] = rows["problem"]["byte_exact"]
    # The known base-domain divergence is restricted to canonical asset-root lookup.
    official_text = Path(rows["base_domain"]["official_path"]).read_text(encoding="utf-8")
    canonical_text = Path(rows["base_domain"]["canonical_path"]).read_text(encoding="utf-8")
    rows["base_domain_asset_resolution_only"] = (
        _normalize_base_domain_source(official_text)
        == _normalize_base_domain_source(canonical_text)
    )
    return rows


def _goal_names(goals: list[list[str]]) -> set[str]:
    return {name for goal in goals for name in goal[1:]}


def _audit_task(args: argparse.Namespace, suite: str, task_id: int) -> dict[str, Any]:
    config = PositionTaskTransplantConfig(
        suite=suite,
        task_id=task_id,
        episode_index=0,
        seed=args.seed,
        code_root=args.code_root,
        data_root=args.data_root,
        identity_path=args.identity,
        canonical_runtime_root=args.canonical_runtime,
        observation_size=args.observation_size,
        settle_steps=args.settle_steps,
        max_episode_steps=args.max_episode_steps,
    )
    adapter = PositionTaskTransplantAdapter(config)
    try:
        observation = adapter.reset()
        definition = adapter.task_definition
        assert definition is not None
        table = np.asarray(_load_init_states(definition.init_state_path))
        selected = np.asarray(table[0])
        sim_state = np.asarray(adapter.env.get_sim_state())
        raw_env = adapter.env.env
        parsed = raw_env.parsed_problem
        parsed_objects = sorted(name for names in parsed["objects"].values() for name in names)
        parsed_fixtures = sorted(name for names in parsed["fixtures"].values() for name in names)
        runtime_fixture_names = sorted(
            name
            for category, names in parsed["fixtures"].items()
            if category != "table"
            for name in names
        )
        camera_keys = {"agentview_image", "robot0_eye_in_hand_image"}
        policy_state = build_libero_policy_state(observation)
        action_low, action_high = raw_env.action_spec
        goal_names = _goal_names([list(goal) for goal in definition.goal_state])
        object_state_names = set(raw_env.object_states_dict)
        robot = adapter.env.robots[0]
        robot_class = robot.robot_model.__class__.__name__
        controller_type = robot.controller.__class__.__name__
        checks = {
            "bddl_parses": parsed["problem_name"] == definition.problem_name,
            "asset_references_resolve": bool(raw_env.sim is not None),
            "object_names_exact": sorted(raw_env.objects_dict) == parsed_objects
            == list(definition.object_names),
            "fixture_names_exact": parsed_fixtures == list(definition.fixture_names)
            and sorted(raw_env.fixtures_dict) == runtime_fixture_names,
            "goal_object_names_resolve": goal_names <= object_state_names,
            "task_language_exact": adapter.task_instruction == definition.task_language,
            "bddl_language_exact": definition.bddl_language
            == str(adapter.env.language_instruction).strip(),
            "initial_state_dimensionality_exact": selected.shape == sim_state.shape
            and table.ndim == 2
            and table.shape[0] >= 6
            and bool(np.isfinite(table).all()),
            "success_predicate_bound_to_exact_goal": tuple(
                tuple(str(value) for value in goal) for goal in parsed["goal_state"]
            )
            == definition.goal_state,
            "robot_embodiment_exact": len(adapter.env.robots) == 1
            and robot_class == "MountedPanda",
            "camera_keys_compatible": camera_keys <= set(observation)
            and all(np.asarray(observation[key]).shape == (64, 64, 3) for key in camera_keys),
            "state_dimension_8": policy_state.shape == (8,)
            and bool(np.isfinite(policy_state).all()),
            "action_space_eef_delta_7d": raw_env.action_dim == 7
            and np.asarray(action_low).shape == (7,)
            and np.asarray(action_high).shape == (7,)
            and bool(robot.controller.use_delta),
            "max_episode_steps_registered": raw_env.horizon == args.max_episode_steps,
        }
        return {
            "suite": suite,
            "task_id": task_id,
            "task_name": definition.task_name,
            "task_definition_identity": definition.identity,
            "checks": checks,
            "all_checks_pass": all(checks.values()),
            "problem_name": definition.problem_name,
            "task_language": definition.task_language,
            "bddl_language": definition.bddl_language,
            "object_names": parsed_objects,
            "fixture_names": parsed_fixtures,
            "goal_state": [list(goal) for goal in definition.goal_state],
            "init_state_table_shape": list(table.shape),
            "selected_init_state_shape": list(selected.shape),
            "sim_state_shape": list(sim_state.shape),
            "robot_model_class": robot_class,
            "controller_class": controller_type,
            "camera_shapes": {key: list(np.asarray(observation[key]).shape) for key in sorted(camera_keys)},
            "policy_state_shape": list(policy_state.shape),
            "action_dim": raw_env.action_dim,
            "max_episode_steps": raw_env.horizon,
            "environment_identity": adapter.environment_identity,
        }
    finally:
        adapter.close()


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# F2-T1 Official Position Task Transplant Audit",
        "",
        f"Status: `{report['status']}`",
        "",
        f"Audited tasks: {report['audited_task_count']}/20",
        f"Failure reason: {report.get('failure_reason') or 'none'}",
        "",
        "The audit binds official LIBERO-PRO Position BDDL, init states, task map, language, and goals to the canonical installed LIBERO simulator. It does not use the isolated worker, a local policy, candidates, Selector, or Critic.",
        "",
        "## Required semantic checks",
        "",
    ]
    for name, value in report["required_checks"].items():
        lines.append(f"- `{name}`: `{value}`")
    lines.extend(
        [
            "",
            "Reset alone is not treated as equivalence: success-predicate source identity, exact parsed goals, object/fixture names, embodiment, policy state, action contract, and horizon are independently checked.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--code-root", type=Path, default=DEFAULT_CODE_ROOT)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--identity", type=Path, default=DEFAULT_IDENTITY_PATH)
    parser.add_argument("--canonical-runtime", type=Path, default=CANONICAL_RUNTIME_ROOT)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/f2_t1_position_task_transplant"))
    parser.add_argument("--report-json", type=Path, default=Path("POSITION_TASK_TRANSPLANT_AUDIT.json"))
    parser.add_argument("--report-md", type=Path, default=Path("POSITION_TASK_TRANSPLANT_AUDIT.md"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--observation-size", type=int, default=64)
    parser.add_argument("--settle-steps", type=int, default=10)
    parser.add_argument("--max-episode-steps", type=int, default=DEFAULT_MAX_EPISODE_STEPS)
    args = parser.parse_args()

    config_snapshot = {
        "schema_version": "c3g_f2_t1_position_task_transplant_audit_v1",
        "code_root": str(args.code_root.resolve()),
        "data_root": str(args.data_root.resolve()),
        "identity_path": str(args.identity.resolve()),
        "canonical_runtime_root": str(args.canonical_runtime.resolve()),
        "suites": list(REQUIRED_SUITES),
        "task_ids": list(range(10)),
        "episode_index": 0,
        "seed": args.seed,
        "observation_size": args.observation_size,
        "settle_steps": args.settle_steps,
        "max_episode_steps": args.max_episode_steps,
        "cpu_only": True,
        "policy_called": False,
        "candidate_generated": False,
        "selector_or_critic_trained": False,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(args.output_dir / "config.snapshot.json", config_snapshot)
    rows: list[dict[str, Any]] = []
    failure_reason = ""
    source_evidence: dict[str, Any] = {}
    try:
        import torch

        if torch.cuda.is_available() or os.environ.get("CUDA_VISIBLE_DEVICES", "") not in ("", "-1"):
            raise RuntimeError("CPU-only guard failed")
        if Path(sys.prefix).resolve() != args.canonical_runtime.resolve():
            raise RuntimeError(f"audit interpreter is not canonical runtime: {sys.prefix}")
        if _git(args.code_root, "rev-parse", "HEAD") != OFFICIAL_CODE_COMMIT:
            raise RuntimeError("official LIBERO-PRO checkout commit drift")
        load_official_position_task_map(args.code_root)
        source_evidence = _source_hashes(args.code_root)
        if not source_evidence["success_predicate_exact"]:
            raise RuntimeError("canonical success predicate source differs from official")
        for suite in REQUIRED_SUITES:
            for task_id in range(10):
                row = _audit_task(args, suite, task_id)
                rows.append(row)
                if not row["all_checks_pass"]:
                    failed = [name for name, passed in row["checks"].items() if not passed]
                    raise RuntimeError(f"semantic mismatch {suite}/{task_id}: {failed}")
    except Exception as exc:
        failure_reason = f"{type(exc).__name__}: {exc}"

    required_names = (
        "bddl_parses",
        "asset_references_resolve",
        "object_names_exact",
        "fixture_names_exact",
        "goal_object_names_resolve",
        "task_language_exact",
        "bddl_language_exact",
        "initial_state_dimensionality_exact",
        "success_predicate_bound_to_exact_goal",
        "robot_embodiment_exact",
        "camera_keys_compatible",
        "state_dimension_8",
        "action_space_eef_delta_7d",
        "max_episode_steps_registered",
    )
    required_checks = {
        name: len(rows) == 20 and all(row["checks"].get(name, False) for row in rows)
        for name in required_names
    }
    required_checks["success_predicate_source_exact"] = bool(
        source_evidence.get("success_predicate_exact", False)
    )
    status = PASS if not failure_reason and all(required_checks.values()) else FAIL
    report = {
        "schema_version": "c3g_f2_t1_position_task_transplant_report_v1",
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "collector_git_commit": _git(Path.cwd(), "rev-parse", "HEAD"),
        "official_code_commit": OFFICIAL_CODE_COMMIT,
        "canonical_runtime": {
            "python": sys.executable,
            "prefix": sys.prefix,
            "libero": _version("libero"),
            "robosuite": _version("robosuite"),
            "mujoco": _version("mujoco"),
            "torch": _version("torch"),
        },
        "config": config_snapshot,
        "config_sha256": sha256_json(config_snapshot),
        "source_evidence": source_evidence,
        "required_checks": required_checks,
        "audited_task_count": len(rows),
        "task_rows": rows,
        "failure_reason": failure_reason or None,
        "policy_called": False,
        "local_policy_loaded": False,
        "candidate_generated": False,
        "selector_or_critic_trained": False,
        "isolated_worker_used": False,
        "canonical_runtime_used": True,
        "next_gate_authorized": status == PASS,
    }
    _write_json(args.output_dir / "task_audit_rows.json", rows)
    _write_json(args.output_dir / "F2_T1_REPORT.json", report)
    args.report_json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.report_md.write_text(_markdown(report), encoding="utf-8")
    manifest = {
        "schema_version": "c3g_f2_t1_position_task_transplant_manifest_v1",
        "status": status,
        "files": {
            str(path): sha256_file(path)
            for path in (
                args.output_dir / "config.snapshot.json",
                args.output_dir / "task_audit_rows.json",
                args.output_dir / "F2_T1_REPORT.json",
                args.report_json,
                args.report_md,
            )
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _write_json(args.output_dir / "F2_T1_MANIFEST.json", manifest)
    print(json.dumps({"status": status, "audited_task_count": len(rows), "failure_reason": failure_reason or None}))
    return 0 if status == PASS else 2


if __name__ == "__main__":
    raise SystemExit(main())
