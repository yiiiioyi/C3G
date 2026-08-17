#!/usr/bin/env python3
"""Execute the fresh 18-parent, formal K8, three-repeat P1 engineering pilot."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_perturbation import PerturbationSpec, build_perturbed_adapter
from c3g.experiments.f6_r2_execution import (
    FAMILIES,
    _append_log,
    _atomic_json,
    _atomic_jsonl,
    _run_branch,
)
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
EXEC = OUT / "p1_t4_execution"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
FAMILY = FAMILIES[0]


def load(path: Path):
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    t0 = load(OUT / "P1_T4_FORMAL_EXECUTION_T0.json")
    validation = load(OUT / "P1_T4_FORMAL_EXECUTION_T0_INDEPENDENT_VALIDATION.json")
    if t0["status"] != "P1_T4_FORMAL_EXECUTION_T0_PASS_NOT_RUN" or validation["status"] != "PASS":
        raise SystemExit("P1_T4_FORMAL_AUTHORITY_INVALID")
    if EXEC.exists():
        raise SystemExit("P1_T4_FORMAL_OUTPUT_NOT_FRESH")
    source_paths = {
        "protocol": OUT / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json",
        "candidate_freeze": OUT / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json",
        "range_repair_v2": OUT / "P1_T4_PHYSICAL_RANGE_REPAIR_PROTOCOL_V2.json",
        "parent_inventory_v2": OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl",
        "physics_report": OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_REPORT.json",
        "physics_rows": OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl",
        "physics_validation": OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_INDEPENDENT_VALIDATION.json",
        "m4_mapping": ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl",
        "perturbation_implementation": ROOT / "c3g/experiments/c3g_p1_perturbation.py",
        "shared_branch_runner": ROOT / "c3g/experiments/f6_r2_execution.py",
        "formal_runner": Path(__file__),
    }
    if any(sha256_file(path) != t0["source_sha256"][name] for name, path in source_paths.items()):
        raise SystemExit("P1_T4_FORMAL_SOURCE_DRIFT")

    base_protocol = load(ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    schema = load(ROOT / "F2_R2_OBSERVABILITY_SCHEMA.json")
    config = load(ROOT / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    if health.get("status") != "healthy" or identity_sha != EXPECTED_SERVICE:
        raise SystemExit("P1_T4_FORMAL_SERVICE_BLOCKED")

    inventory = rows(OUT / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl")
    physics = {
        row["pilot_parent_id"]: row
        for row in rows(OUT / "p1_t4_physics_preflight_repair_v2/P1_T4_PHYSICS_PREFLIGHT_ROWS.jsonl")
    }
    mapping_source = rows(ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl")
    mapping = {(r["canonical_row"], r["candidate_index"]): r for r in mapping_source}
    graphs = {
        "source_template_row0": load(ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": load(ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    controller = load(ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    started = datetime.now(timezone.utc).isoformat()
    EXEC.mkdir(parents=True)
    log = EXEC / "P1_T4_EXECUTION.log"
    summaries = []
    try:
        for parent_index, item in enumerate(inventory):
            proof = physics[item["pilot_parent_id"]]
            parent = {
                "canonical_row": item["canonical_row"],
                "split": "p1_perturbation_pilot",
                "geometry_bin": item["geometry_bin"],
                "geometry_fingerprint": item["geometry_fingerprint"],
                "parent_state_closure_sha256": proof["parent_state_closure_sha256"],
                "parent_observation_sha256": proof["parent_observation_sha256"],
                "parent_environment_timestep": proof["parent_environment_timestep"],
            }
            spec = PerturbationSpec.from_mapping(item)

            def factory(root, protocol, row, frozen_spec=spec):
                return build_perturbed_adapter(root=root, base_protocol=protocol, init_row=row, spec=frozen_spec)

            for candidate in range(8):
                source = mapping[(item["canonical_row"], candidate)]
                coordinate = {
                    **source,
                    "coordinate_sha256": sha256_json({
                        "pilot_parent_id": item["pilot_parent_id"],
                        "source_m4_coordinate_sha256": source["m4_coordinate_sha256"],
                        "perturbation": {
                            "type": item["perturbation_type"],
                            "magnitude_m": item["magnitude_m"],
                            "translation_xyz_m": item["translation_xyz_m"],
                        },
                    }),
                }
                for repeat in range(3):
                    summary = _run_branch(
                        root=ROOT,
                        output=EXEC,
                        family=FAMILY,
                        parent=parent,
                        coordinate=coordinate,
                        repeat=repeat,
                        base_protocol=base_protocol,
                        schema=schema,
                        client=client,
                        identity=identity,
                        identity_sha=identity_sha,
                        graphs=graphs,
                        controller=controller,
                        collector_commit=commit,
                        temporary_namespace="c3g-p1-t4",
                        summary_extras={
                            "schema_version": "c3g_p1_t4_formal_branch_v1",
                            "pilot_parent_id": item["pilot_parent_id"],
                            "perturbation_type": item["perturbation_type"],
                            "severity": item["severity"],
                            "magnitude_m": item["magnitude_m"],
                            "direction_sign": item["direction_sign"],
                            "formal_fraction": 0.5,
                            "engineering_pilot_only": True,
                            "candidate_reselection_authorized": False,
                        },
                        write_branch_launcher_artifacts=True,
                        request_namespace=f"p1-t4-{item['pilot_parent_id']}-candidate-{candidate:02d}",
                        force_execute_base=True,
                        adapter_factory=factory,
                    )
                    summaries.append(summary)
                    _append_log(
                        log,
                        f"branch_complete={len(summaries)}/432 parent={item['pilot_parent_id']} "
                        f"candidate={candidate} repeat={repeat} success={str(summary['terminal_success']).lower()} "
                        f"steps={summary['simulator_step_count']} provider={summary['provider_request_count']}",
                    )
            _append_log(log, f"parent_complete={parent_index + 1}/18 id={item['pilot_parent_id']}")
    except Exception as exc:
        failure = {
            "schema_version": "c3g_p1_t4_formal_failure_v1",
            "status": "P1_T4_FORMAL_INFRASTRUCTURE_BLOCKED",
            "completed_prefix_branches": len(summaries),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "completed_prefix_preserved": True,
            "automatic_retry": False,
            "candidate_outcome_inspection_for_recovery": False,
        }
        failure["failure_sha256"] = sha256_json(failure)
        _atomic_json(EXEC / "P1_T4_FAILURE_LOCK.json", failure)
        raise
    formal_path = EXEC / "P1_T4_FORMAL_BRANCH_ROWS.jsonl"
    _atomic_jsonl(formal_path, summaries)
    completion = {
        "schema_version": "c3g_p1_t4_formal_completion_v1",
        "status": "P1_T4_FORMAL_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "branches": len(summaries),
        "parents": 18,
        "K": 8,
        "repeats": 3,
        "terminal_success_branches": sum(r["terminal_success"] for r in summaries),
        "simulator_resets": sum(r["simulator_reset_count"] for r in summaries),
        "simulator_steps": sum(r["simulator_step_count"] for r in summaries),
        "provider_requests": sum(r["provider_request_count"] for r in summaries),
        "infrastructure_failures": sum(r.get("infrastructure_failure", False) for r in summaries),
        "action_rejections": sum(r.get("action_rejection", False) for r in summaries),
        "post_terminal_env_steps": sum(r["post_terminal_env_step_count"] for r in summaries),
        "service_identity_sha256": identity_sha,
        "automatic_retry": False,
        "engineering_pilot_only": True,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_rows_sha256": sha256_file(formal_path),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(EXEC / "P1_T4_COMPLETION.json", completion)
    print(json.dumps({"status": completion["status"], "branches": len(summaries)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
