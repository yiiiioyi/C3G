#!/usr/bin/env python3
"""B0/B1 static task-identity and executable-contract audit (no runtime imports)."""

from __future__ import annotations

import ast
import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_b1_static_identity_v1"
DATA = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA")
CODE = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO")
Y5 = ROOT / "outputs/c3g_q2_offline_y1_y8_v1/Y5_THREE_TASK_STATIC_SELECTION.json"
Z6 = ROOT / "outputs/c3g_q2_offline_z1_z10_v1/Z6_QCRC_V2_EXECUTABLE_CONTRACT_SCHEMA.json"
Z8 = ROOT / "outputs/c3g_q2_offline_z1_z10_v1/Z8_THREE_TASK_ADAPTER_REGISTRY.json"
AUTH = ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json"
PROTOCOL = ROOT / "outputs/c3g_post_d1_staged_research_v1/a0_evidence_protocol_lock/POST_D1_STAGED_PROTOCOL.json"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def load_task_map() -> dict[str, list[str]]:
    path = CODE / "libero/libero/benchmark/libero_suite_task_map.py"
    tree = ast.parse(path.read_text(), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "libero_task_map" for target in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("task map not found")


def main() -> int:
    if OUT.exists():
        raise SystemExit("B0_B1_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    if "B0_B1_RUNTIME_CONTRACT_AUDIT" not in protocol.get("next_authorized_stages", []):
        raise SystemExit("B0_B1_NOT_AUTHORIZED")
    y5, z6, z8, authority = (json.loads(path.read_text()) for path in (Y5, Z6, Z8, AUTH))
    authorized_suites = set(authority["authorized_primary_suites"])

    original_rows = []
    registry = {row["task_id"]: row for row in z8["tasks"]}
    for task in y5["primary_tasks"]:
        suite = task["suite"]
        bddl = DATA / "bddl_files" / task["bddl_relative_path"]
        init = DATA / "init_files" / suite / (Path(task["bddl_relative_path"]).stem + ".pruned_init")
        row = {
            "task_id": task["task_id"],
            "declared_suite": suite,
            "suite_authorized_by_frozen_benchmark": suite in authorized_suites,
            "bddl_path": str(bddl),
            "bddl_exists": bddl.is_file(),
            "bddl_hash_exact": bddl.is_file() and file_hash(bddl) == task["bddl_sha256"],
            "init_path": str(init),
            "init_exists": init.is_file(),
            "registry_exact": registry.get(task["task_id"], {}).get("bddl_sha256") == task["bddl_sha256"],
        }
        row["identity_gate_pass"] = all((row["suite_authorized_by_frozen_benchmark"], row["bddl_exists"], row["bddl_hash_exact"], row["init_exists"], row["registry_exact"]))
        original_rows.append(row)

    task_map = load_task_map()
    choices = (
        ("P2T0_SPATIAL_BOWL_TO_PLATE", "libero_spatial_swap", 0, "akita_black_bowl_1", "plate_1", "On"),
        ("P2T1_GOAL_BOWL_TO_STOVE", "libero_goal_swap", 1, "akita_black_bowl_1", "flat_stove_1_cook_region", "On"),
        ("P2T2_GOAL_BOTTLE_TO_RACK", "libero_goal_swap", 9, "wine_bottle_1", "wine_rack_1_top_region", "On"),
    )
    replacements = []
    for task_id, suite, index, target, goal, predicate in choices:
        name = task_map[suite][index]
        bddl = DATA / "bddl_files" / suite / f"{name}.bddl"
        init = DATA / "init_files" / suite / f"{name}.pruned_init"
        text = bddl.read_text()
        replacements.append({
            "task_id": task_id,
            "suite": suite,
            "suite_task_index": index,
            "task_name": name,
            "bddl_path": str(bddl),
            "bddl_sha256": file_hash(bddl),
            "init_path": str(init),
            "init_sha256": file_hash(init),
            "target_object": target,
            "goal_receptacle_or_region": goal,
            "success_predicate": predicate,
            "static_goal_witness": f"({predicate} {target} {goal})" in text,
            "static_only": True,
            "runtime_validated": False,
            "selection_uses_candidate_outcome": False,
        })

    contract = {
        "schema_version": "c3g_post_d1_b1_static_contract_audit_v1",
        "status": "B1_SCHEMA_VALID_STATIC_RUNTIME_WITNESSES_NOT_YET_AVAILABLE",
        "z6_status_exact": z6.get("status") == "Z6_SCHEMA_FROZEN_DESIGN_ONLY",
        "required_runtime_chain": "semantic token -> producer -> controller consumer -> runtime witness",
        "runtime_witnesses_observed": 0,
        "candidate_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
    }
    contract["audit_sha256"] = json_hash(contract)
    result = {
        "schema_version": "c3g_post_d1_b0_static_identity_audit_v1",
        "status": "B0_ORIGINAL_THREE_TASK_IDENTITY_REJECTED_POSITION_V2_RESELECTION_PREPARED_NOT_RUN",
        "original_primary_tasks": original_rows,
        "original_identity_pass_count": sum(row["identity_gate_pass"] for row in original_rows),
        "original_identity_total": len(original_rows),
        "failure_class": "BENCHMARK_NAMESPACE_AND_ASSET_IDENTITY_MISMATCH",
        "frozen_authorized_suites": sorted(authorized_suites),
        "outcome_blind_position_v2_reselection": replacements,
        "reselection_static_pass": all(row["static_goal_witness"] for row in replacements),
        "runtime_preflight_authorized_not_run": True,
        "b2_authorized_to_start": False,
        "candidate_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
        "sources": {path.name: file_hash(path) for path in (Y5, Z6, Z8, AUTH, PROTOCOL)},
    }
    result["report_sha256"] = json_hash(result)
    OUT.mkdir(parents=True)
    atomic_json(OUT / "B0_STATIC_TASK_IDENTITY_AUDIT.json", result)
    atomic_json(OUT / "B1_STATIC_EXECUTABLE_CONTRACT_AUDIT.json", contract)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
