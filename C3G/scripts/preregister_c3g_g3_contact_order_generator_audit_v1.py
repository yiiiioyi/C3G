#!/usr/bin/env python3
"""Freeze the outcome-blind G3-C Generator compiler audit."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPLIT = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1.json"
SPLIT_VALIDATION = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1_INDEPENDENT_VALIDATION.json"
RECON = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1.json"
RECON_VALIDATION = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1_INDEPENDENT_VALIDATION.json"
COMPILER = ROOT / "c3g/candidates/eqcrg_v2.py"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"
RUNNER = ROOT / "scripts/run_c3g_g3_contact_order_generator_audit_v1.py"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("G3C_PROTOCOL_OUTPUT_NOT_FRESH")
    split = json.loads(SPLIT.read_text())
    split_validation = json.loads(SPLIT_VALIDATION.read_text())
    recon = json.loads(RECON.read_text())
    recon_validation = json.loads(RECON_VALIDATION.read_text())
    source_keys = [row["task_key"] for row in recon["source_tasks"]]
    target_keys = [row["task_key"] for row in split["heldout_target_tasks"]]
    # These are semantic declarations.  Several intentionally map to the same
    # executable EQCRG operator; G3-C measures that duplicate quotient instead
    # of silently counting nominal declarations as distinct behavior.
    declarations = [
        {"declaration_id": "SOURCE_TEMPLATE_TASK4", "role": "source_template", "semantic_token": "contact_then_close:task4", "value_producer": "source_library.task4:registered_base_graph", "execution_operator_id": "EQ_NOMINAL", "source_task": "libero_spatial_swap/task4"},
        {"declaration_id": "SOURCE_TEMPLATE_TASK5", "role": "source_template", "semantic_token": "contact_then_close:task5", "value_producer": "source_library.task5:registered_success_graph", "execution_operator_id": "EQ_NOMINAL", "source_task": "libero_spatial_swap/task5"},
        {"declaration_id": "GEOMETRY_NOMINAL", "role": "geometry_only", "semantic_token": "geometry:nominal", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_NOMINAL"},
        {"declaration_id": "GEOMETRY_DEPTH_NEG", "role": "geometry_only", "semantic_token": "geometry:depth:-0.005m", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_DEPTH_NEG"},
        {"declaration_id": "GEOMETRY_DEPTH_POS", "role": "geometry_only", "semantic_token": "geometry:depth:+0.005m", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_DEPTH_POS"},
        {"declaration_id": "GEOMETRY_YAW_NEG", "role": "geometry_only", "semantic_token": "geometry:yaw:-5deg", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_YAW_NEG"},
        {"declaration_id": "GEOMETRY_YAW_POS", "role": "geometry_only", "semantic_token": "geometry:yaw:+5deg", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_YAW_POS"},
        {"declaration_id": "GEOMETRY_LATERAL_NEG", "role": "geometry_only", "semantic_token": "geometry:lateral:-0.01m", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_LATERAL_NEG"},
        {"declaration_id": "GEOMETRY_LATERAL_POS", "role": "geometry_only", "semantic_token": "geometry:lateral:+0.01m", "value_producer": "c3g.candidates.eqcrg_v2:FROZEN_OPERATORS", "execution_operator_id": "EQ_LATERAL_POS"},
    ]
    task_order = [
        {"task_key": "libero_spatial_swap/task4", "suite": "libero_spatial_swap", "suite_task_index": 4, "role": "source", "parent": {"episode_index": 29, "environment_seed": 20261429}},
        {"task_key": "libero_spatial_swap/task5", "suite": "libero_spatial_swap", "suite_task_index": 5, "role": "source", "parent": {"episode_index": 0, "environment_seed": 20265050}},
        {"task_key": "libero_spatial_swap/task6", "suite": "libero_spatial_swap", "suite_task_index": 6, "role": "heldout_target", "parent": {"episode_index": 0, "environment_seed": 20266060}},
        {"task_key": "libero_spatial_swap/task7", "suite": "libero_spatial_swap", "suite_task_index": 7, "role": "heldout_target", "parent": {"episode_index": 0, "environment_seed": 20267070}},
    ]
    checks = {
        "split_status_pass": split.get("status") == "G3_CONTACT_ORDER_SPLIT_PREFLIGHT_PASS_G3C_READY_NOT_EXECUTED",
        "split_independent_pass": split_validation.get("status") == "PASS",
        "reconciliation_status_pass": recon.get("status") == "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_PASS_TWO_SOURCE_TASKS",
        "reconciliation_independent_pass": recon_validation.get("status") == "PASS",
        "source_order_exact": source_keys == ["libero_spatial_swap/task4", "libero_spatial_swap/task5"],
        "target_order_exact": target_keys == ["libero_spatial_swap/task6", "libero_spatial_swap/task7"],
        "source_target_disjoint": not (set(source_keys) & set(target_keys)),
        "declaration_order_exact": [row["declaration_id"] for row in declarations] == [
            "SOURCE_TEMPLATE_TASK4", "SOURCE_TEMPLATE_TASK5", "GEOMETRY_NOMINAL", "GEOMETRY_DEPTH_NEG",
            "GEOMETRY_DEPTH_POS", "GEOMETRY_YAW_NEG", "GEOMETRY_YAW_POS", "GEOMETRY_LATERAL_NEG", "GEOMETRY_LATERAL_POS"
        ],
        "declared_k_nine": len(declarations) == 9,
        "target_outcome_closed": split["execution_boundary"]["target_outcome_fields_read"] == 0,
        "candidate_closed": split["execution_boundary"]["candidate_executions"] == 0,
        "runtime_witness_is_bounded": True,
        "no_retry": True,
    }
    result = {
        "schema_version": "c3g_g3_contact_order_generator_audit_protocol_v1",
        "status": "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_PROTOCOL_READY" if all(checks.values()) else "G3C_PROTOCOL_FAIL_CLOSED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "class_id": "CONTACT_ORDER",
        "task_order": task_order,
        "declarations": declarations,
        "declared_k": len(declarations),
        "runtime_witness": {
            "phases": ["pregrasp", "contact", "handoff"],
            "controller_consumer": "c3g.experiments.f4_task5_generator:_controller_action",
            "state_witness": "pre-step simulator state only",
            "contact_witness": "pre-step MuJoCo contact pairs only",
            "candidate_env_steps": 0,
            "provider_requests": 0,
            "target_outcome_fields_read": 0,
        },
        "frozen_operator_ids": ["EQ_NOMINAL", "EQ_DEPTH_NEG", "EQ_DEPTH_POS", "EQ_YAW_NEG", "EQ_YAW_POS", "EQ_LATERAL_NEG", "EQ_LATERAL_POS"],
        "quotient_definition": "exact tuple (target_sha256, action_prefix_sha256, state_sha256, contact_event_sha256); duplicate declarations remain recorded and are not expanded",
        "inputs": {"split": str(SPLIT.relative_to(ROOT)), "split_sha256": sha256_file(SPLIT), "reconciliation": str(RECON.relative_to(ROOT)), "reconciliation_sha256": sha256_file(RECON), "compiler": str(COMPILER.relative_to(ROOT)), "compiler_sha256": sha256_file(COMPILER), "controller": str(CONTROLLER.relative_to(ROOT)), "controller_sha256": sha256_file(CONTROLLER)},
        "runner": str(RUNNER.relative_to(ROOT)),
        "checks": checks,
        "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False},
    }
    result["protocol_sha256"] = sha256_json(result)
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
