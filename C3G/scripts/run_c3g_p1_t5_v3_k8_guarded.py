#!/usr/bin/env python3
"""Guarded formal V3 K8 runner. It cannot run without future explicit authorization."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PROTOCOL = P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json"
STATUS = P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json"
VALIDATION = P1 / "P1_T5_R0_FINAL_INDEPENDENT_VALIDATION.json"
EXECUTION_T0 = P1 / "P1_T5_R0_RECOVERY_EXECUTION_T0.json"
EXECUTION_T0_VALIDATION = (
    P1 / "P1_T5_R0_RECOVERY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
)
AUTHORIZATION = P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
ORDER = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
OUTPUT = P1 / "p1_t5_v3_k8_recovery_execution"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def authorization_guard() -> tuple[dict[str, Any], dict[str, Any]]:
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get(
        "CUDA_VISIBLE_DEVICES"
    ) != "":
        raise SystemExit("P1_T5_V3_CPU_GUARD_FAIL")
    if not AUTHORIZATION.is_file():
        raise SystemExit("P1_T5_V3_FORMAL_EXECUTION_NOT_AUTHORIZED")
    protocol = load(PROTOCOL)
    status = load(STATUS)
    validation = load(VALIDATION)
    execution_t0 = load(EXECUTION_T0)
    execution_t0_validation = load(EXECUTION_T0_VALIDATION)
    authorization = load(AUTHORIZATION)
    if (
        protocol["status"]
        != "P1_T5_V3_K8_RECOVERY_PROTOCOL_FROZEN_NOT_AUTHORIZED"
        or status["status"]
        != "P1_T5_V3_K8_RECOVERY_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
        or validation["status"] != "PASS"
        or execution_t0["status"]
        != "P1_T5_V3_K8_RECOVERY_T0_READY_NOT_AUTHORIZED"
        or execution_t0_validation["status"] != "PASS"
    ):
        raise SystemExit("P1_T5_V3_PROTOCOL_AUTHORITY_INVALID")
    if (
        authorization.get("status")
        != "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZED_ONCE"
        or authorization.get("protocol_sha256") != sha256_file(PROTOCOL)
        or authorization.get("inventory_sha256") != sha256_file(INVENTORY)
        or authorization.get("execution_order_sha256") != sha256_file(ORDER)
        or authorization.get("guarded_runner_sha256") != sha256_file(Path(__file__))
        or authorization.get("automatic_retry") is not False
    ):
        raise SystemExit("P1_T5_V3_EXPLICIT_AUTHORIZATION_INVALID")
    expected_auth_hash = sha256_json(
        {
            key: value
            for key, value in authorization.items()
            if key != "authorization_sha256"
        }
    )
    if authorization.get("authorization_sha256") != expected_auth_hash:
        raise SystemExit("P1_T5_V3_EXPLICIT_AUTHORIZATION_HASH_INVALID")
    if OUTPUT.exists():
        raise SystemExit("P1_T5_V3_FORMAL_OUTPUT_NOT_FRESH")
    return protocol, authorization


def execute_authorized(protocol: dict[str, Any]) -> int:
    # Heavy simulator and provider imports are intentionally below the authorization gate.
    import subprocess
    from datetime import datetime, timezone

    from c3g.experiments.c3g_p1_perturbation import (
        PerturbationSpec,
        build_perturbed_adapter,
    )
    from c3g.experiments.c3g_p1_t5_exact_vector import (
        load_frozen_exact_perturbation_vector,
        validate_runtime_vector,
    )
    from c3g.experiments.f6_r2_execution import (
        FAMILIES,
        _append_log,
        _atomic_json,
        _atomic_jsonl,
        _run_branch,
    )
    from c3g.policy.service_preflight import (
        ExternalPolicyServiceClient,
        ExternalPolicyServiceConfig,
    )

    inventory = rows(INVENTORY)
    inventory_by = {row["pilot_parent_id"]: row for row in inventory}
    order = rows(ORDER)
    if len(order) != 432 or protocol["formal_workload"]["new_simulator_branches"] != 432:
        raise SystemExit("P1_T5_V3_WORKLOAD_DRIFT")
    mapping_rows = rows(
        ROOT
        / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
        / "C3G_Q2_R1_M4_MAPPING.jsonl"
    )
    mapping = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row
        for row in mapping_rows
    }
    action_rows = rows(P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl")
    action_contract = {
        (row["parent_id"], int(row["candidate_id"])): row for row in action_rows
    }
    base_protocol = load(ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    schema = load(ROOT / "F2_R2_OBSERVABILITY_SCHEMA.json")
    config = load(ROOT / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity = client.identity()
    identity_sha = sha256_json(identity.to_dict())
    if health.get("status") != "healthy" or identity_sha != EXPECTED_SERVICE:
        raise SystemExit("P1_T5_V3_PROVIDER_IDENTITY_BLOCKED")
    graphs = {
        "source_template_row0": load(
            ROOT
            / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"
        ),
        "source_template_row4": load(
            ROOT
            / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"
        ),
    }
    controller = load(ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")[
        "closed_loop_controller"
    ]
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    started = datetime.now(timezone.utc).isoformat()
    OUTPUT.mkdir(parents=True)
    log = OUTPUT / "P1_T5_V3_K8_EXECUTION.log"
    summaries = []
    family = FAMILIES[0]
    try:
        for coordinate in order:
            parent_id = coordinate["parent_id"]
            candidate_id = int(coordinate["candidate_id"])
            repeat_id = int(coordinate["repeat_id"])
            item = inventory_by[parent_id]
            frozen_perturbation = load_frozen_exact_perturbation_vector(
                parent_id,
                expected_magnitude_m=float(item["magnitude_m"]),
            )
            validate_runtime_vector(parent_id, frozen_perturbation.vector)
            source = mapping[(int(item["canonical_row"]), candidate_id)]
            contract = action_contract[(parent_id, candidate_id)]
            if (
                source["m4_coordinate_sha256"] != contract["source_mapping_sha256"]
                or float(contract["formal_fraction"]) != 0.5
            ):
                raise RuntimeError("P1_T5_V3_ACTION_CONTRACT_DRIFT")
            parent = {
                "canonical_row": item["canonical_row"],
                "split": "p1_v3_perturbation_formal",
                "geometry_bin": item["geometry_bin"],
                "geometry_fingerprint": item["geometry_fingerprint"],
                "parent_state_closure_sha256": frozen_perturbation.expected_parent_closure_sha256,
                "parent_observation_sha256": frozen_perturbation.expected_parent_observation_sha256,
                "parent_environment_timestep": 20,
            }
            spec = PerturbationSpec(
                perturbation_type=str(item["perturbation_type"]),
                translation_xyz_m=tuple(
                    float(value) for value in frozen_perturbation.vector
                ),
            )

            def factory(root, protocol_data, row, frozen_spec=spec):
                return build_perturbed_adapter(
                    root=root,
                    base_protocol=protocol_data,
                    init_row=row,
                    spec=frozen_spec,
                )

            formal_coordinate = {
                **source,
                "coordinate_sha256": sha256_json(
                    {
                        "pilot_parent_id": parent_id,
                        "source_m4_coordinate_sha256": source[
                            "m4_coordinate_sha256"
                        ],
                        "perturbation": {
                            "type": item["perturbation_type"],
                            "magnitude_m": item["magnitude_m"],
                            "exact_vector_sha256": frozen_perturbation.vector_sha256,
                            "exact_vector_uint64_bit_patterns": list(
                                frozen_perturbation.uint64_bit_patterns
                            ),
                        },
                    }
                ),
            }
            summary = _run_branch(
                root=ROOT,
                output=OUTPUT,
                family=family,
                parent=parent,
                coordinate=formal_coordinate,
                repeat=repeat_id,
                base_protocol=base_protocol,
                schema=schema,
                client=client,
                identity=identity,
                identity_sha=identity_sha,
                graphs=graphs,
                controller=controller,
                collector_commit=commit,
                temporary_namespace="c3g-p1-t5-v3",
                summary_extras={
                    "schema_version": "c3g_p1_t5_v3_formal_branch_v1",
                    "v3_parent_id": parent_id,
                    "source_parent_id": item["source_parent_id"],
                    "parent_spec_sha256": item["parent_spec_sha256"],
                    "exact_perturbation_contract_sha256": frozen_perturbation.contract_sha256,
                    "exact_perturbation_vector_sha256": frozen_perturbation.vector_sha256,
                    "exact_perturbation_vector_file_sha256": frozen_perturbation.vector_file_sha256,
                    "perturbation_type": item["perturbation_type"],
                    "severity": item["severity"],
                    "magnitude_m": item["magnitude_m"],
                    "direction_sign": item["direction_sign"],
                    "formal_fraction": 0.5,
                    "formal_k": 8,
                    "parent_k_eff": 7,
                    "candidate_semantic_id": contract["candidate_semantic_id"],
                    "full_action_contract_sha256": contract[
                        "full_action_contract_sha256"
                    ],
                    "executed_prefix_contract_sha256": contract[
                        "executed_prefix_contract_sha256"
                    ],
                    "candidate_reselection_authorized": False,
                    "automatic_retry": False,
                },
                write_branch_launcher_artifacts=True,
                request_namespace=f"p1-t5-v3-{parent_id}-candidate-{candidate_id:02d}",
                force_execute_base=True,
                adapter_factory=factory,
            )
            summaries.append(summary)
            _append_log(
                log,
                f"branch_complete={len(summaries)}/432 branch={coordinate['branch_id']}",
            )
    except Exception as exc:
        failure = {
            "schema_version": "c3g_p1_t5_v3_formal_failure_v1",
            "status": "P1_T5_V3_FORMAL_INFRASTRUCTURE_BLOCKED",
            "completed_prefix_branches": len(summaries),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "completed_prefix_preserved": True,
            "automatic_retry": False,
            "outcome_inspection_for_recovery": False,
        }
        failure["failure_sha256"] = sha256_json(failure)
        _atomic_json(OUTPUT / "P1_T5_V3_FAILURE_LOCK.json", failure)
        raise
    rows_path = OUTPUT / "P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl"
    _atomic_jsonl(rows_path, summaries)
    completion = {
        "schema_version": "c3g_p1_t5_v3_formal_completion_v1",
        "status": "P1_T5_V3_FORMAL_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "branches": len(summaries),
        "parents": 18,
        "formal_k": 8,
        "parent_k_eff": 7,
        "repeats": 3,
        "service_identity_sha256": identity_sha,
        "automatic_retry": False,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_rows_sha256": sha256_file(rows_path),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(OUTPUT / "P1_T5_V3_COMPLETION.json", completion)
    return 0


def main() -> int:
    protocol, _ = authorization_guard()
    return execute_authorized(protocol)


if __name__ == "__main__":
    raise SystemExit(main())
