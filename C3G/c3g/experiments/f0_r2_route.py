"""Frozen F0-R2 route disposition after the v3 base-only screen."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f0_r2_route_decision_v1"
ROUTE_LOW_DENOMINATOR = "INCONCLUSIVE_LOW_DENOMINATOR"
ROUTE_PIPELINE_BLOCKED = "PIPELINE_BLOCKED"
CONTINUE_F0_T5 = "CONTINUE_F0_T5"


class F0R2RouteError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise F0R2RouteError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise F0R2RouteError(f"JSON object required: {path}")
    return value


def decide_route(report: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    if report.get("policy_protocol_version") != "c3g_frozen_policy_v3":
        raise F0R2RouteError("route input is not frozen policy v3")
    if report.get("parent_count") != 48 or report.get("task_count") != 6:
        raise F0R2RouteError("route input is not the complete frozen F0-T4 screen")
    infrastructure = int(report.get("infrastructure_failure_count", -1))
    rejections = int(report.get("policy_action_rejection_count", -1))
    if infrastructure or rejections:
        return {
            "route_decision": ROUTE_PIPELINE_BLOCKED,
            "reason": "F0-T4 contains infrastructure or policy-action failures",
            "maximum_base_failure_count": None,
            "minimum_required_base_failures": int(config["minimum_base_failures"]),
        }
    selected = report.get("selected_primary_gate_task")
    if selected is not None:
        return {
            "route_decision": CONTINUE_F0_T5,
            "reason": "a preregistered primary gate task is available",
            "maximum_base_failure_count": max(
                int(row["failure_count"]) for row in report["task_summaries"]
            ),
            "minimum_required_base_failures": int(config["minimum_base_failures"]),
        }
    task_summaries = report.get("task_summaries")
    if not isinstance(task_summaries, list) or len(task_summaries) != 6:
        raise F0R2RouteError("route input task summaries are incomplete")
    maximum_failures = max(int(row["failure_count"]) for row in task_summaries)
    minimum = int(config["minimum_base_failures"])
    if maximum_failures < minimum:
        return {
            "route_decision": ROUTE_LOW_DENOMINATOR,
            "reason": "no task reaches the preregistered base-failure denominator",
            "maximum_base_failure_count": maximum_failures,
            "minimum_required_base_failures": minimum,
        }
    return {
        "route_decision": ROUTE_PIPELINE_BLOCKED,
        "reason": "no primary task despite sufficient failures; eligibility contract unresolved",
        "maximum_base_failure_count": maximum_failures,
        "minimum_required_base_failures": minimum,
    }


def finalize_route(
    *, screen_dir: Path | str, config_path: Path | str, output_dir: Path | str, repo_root: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    screen = Path(screen_dir).resolve()
    config_path = Path(config_path).resolve()
    output = Path(output_dir).resolve()
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()
    porcelain = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    if porcelain:
        raise F0R2RouteError(f"route decision requires a clean commit: {porcelain}")
    if output.exists():
        raise F0R2RouteError("route output already exists")
    report_path = screen / "F0_T4_REPORT.json"
    manifest_path = screen / "F0_T4_MANIFEST.json"
    report = _load_json(report_path)
    manifest = _load_json(manifest_path)
    config = _load_json(config_path)
    disposition = decide_route(report, config)
    if disposition["route_decision"] != ROUTE_LOW_DENOMINATOR:
        raise F0R2RouteError(
            f"current route audit expected low denominator, got {disposition['route_decision']}"
        )
    result = {
        "schema_version": SCHEMA,
        "status": disposition["route_decision"],
        **disposition,
        "collector_git_commit": commit,
        "f0_t4_report_sha256": sha256_file(report_path),
        "f0_t4_manifest_file_sha256": sha256_file(manifest_path),
        "f0_t4_manifest_recorded_sha256": manifest["manifest_sha256"],
        "f0_t5_execution_prefix_calibration": "NOT_RUN_NO_PRIMARY_GATE_TASK",
        "f0_t6_candidate_truth_audit": "NOT_RUN_NO_PRIMARY_GATE_TASK",
        "f0_t7_opportunity_protocol_freeze": "NOT_RUN_NO_PRIMARY_GATE_TASK",
        "f0_t8_opportunity_pilot": "NOT_RUN_NO_PRIMARY_GATE_TASK",
        "g1_evaluable": False,
        "g2_pre_evaluable": False,
        "critic_training_authorized": False,
        "opportunity_experiment_executed": False,
        "local_policy_loaded": False,
        "service_started_by_client": False,
        "formal_held_out_executed": False,
    }
    output.mkdir(parents=True)
    result_path = output / "F0_R2_ROUTE_DECISION.json"
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    route_manifest = {
        "schema_version": SCHEMA,
        "status": result["status"],
        "files_sha256": {"F0_R2_ROUTE_DECISION.json": sha256_file(result_path)},
    }
    route_manifest["manifest_sha256"] = sha256_json(route_manifest)
    (output / "F0_R2_ROUTE_MANIFEST.json").write_text(
        json.dumps(route_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return result


def validate_output(output_dir: Path | str) -> dict[str, Any]:
    root = Path(output_dir)
    result = _load_json(root / "F0_R2_ROUTE_DECISION.json")
    manifest = _load_json(root / "F0_R2_ROUTE_MANIFEST.json")
    if result.get("status") != ROUTE_LOW_DENOMINATOR:
        raise F0R2RouteError("route output is not low-denominator disposition")
    if result.get("critic_training_authorized") is not False:
        raise F0R2RouteError("route output incorrectly authorizes Critic training")
    if result.get("opportunity_experiment_executed") is not False:
        raise F0R2RouteError("route output incorrectly claims Opportunity execution")
    for relative, expected in manifest.get("files_sha256", {}).items():
        item = root / relative
        if not item.is_file() or sha256_file(item) != expected:
            raise F0R2RouteError(f"route artifact hash mismatch: {relative}")
    canonical = {
        "schema_version": manifest["schema_version"],
        "status": manifest["status"],
        "files_sha256": manifest["files_sha256"],
    }
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise F0R2RouteError("route manifest SHA256 mismatch")
    return result
