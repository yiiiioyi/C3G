#!/usr/bin/env python3
"""Execute the frozen S4 54x8x3 formal cohort without automatic retry."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
ROOT_OUT = P1 / "p1_s3_s6_execution_v1"
CONTROL_OUT = Path(
    os.environ.get("C3G_P1_S4_CONTROL_OUT", str(ROOT_OUT))
).resolve()
AUTH = CONTROL_OUT / "P1_S4_FORMAL_EXECUTION_AUTHORIZATION.json"
T0 = CONTROL_OUT / "P1_S4_FORMAL_EXECUTION_T0.json"
ORDER = ROOT_OUT / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
INVENTORY = ROOT_OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
CANDIDATES = ROOT_OUT / "P1_S4_CANDIDATE_CONTRACT.jsonl"
OUTPUT = CONTROL_OUT / "s4_formal_execution"
PREFLIGHT = CONTROL_OUT / "P1_S4_FORMAL_PREFLIGHT.json"
FAILURE = CONTROL_OUT / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json"
CHECKPOINTS = CONTROL_OUT / "P1_S4_ENGINEERING_CHECKPOINTS.jsonl"
TRACK_A_STATUS = (
    P1
    / "p1_r6r2_s4_s6_class11_repair_v1"
    / "P1_R6R2_S4_S6_TRACK_A_COMPLETION_STATUS.json"
)
SELECTOR_FREEZE = (
    P1
    / "p1_r6r2_s4_s6_selector_portfolio_v1"
    / "P1_R6R2_SELECTOR_FREEZE_MANIFEST.json"
)
SELECTOR_VALIDATION = (
    P1
    / "p1_r6r2_s4_s6_selector_portfolio_v1"
    / "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION.json"
)
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def append_jsonl(path: Path, value: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True) + "\n")


def preflight() -> tuple[dict, dict, object, str]:
    identity_runtime = runtime_identity(import_modules=True)
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise SystemExit("P1_S4_CPU_GUARD_FAIL")
    if OUTPUT.exists() or PREFLIGHT.exists() or FAILURE.exists() or CHECKPOINTS.exists():
        raise SystemExit("P1_S4_FORMAL_PATH_NOT_FRESH")
    auth = load(AUTH)
    t0 = load(T0)
    order = rows(ORDER)
    inventory = rows(INVENTORY)
    candidates = rows(CANDIDATES)
    config_raw = load(ROOT / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(config_raw)
    )
    health = dict(client.health())
    service_identity = client.identity()
    identity_sha = sha256_json(service_identity.to_dict())
    expected_coordinates = {
        (f"P1S3P-{parent:03d}", candidate, repeat)
        for parent in range(54)
        for candidate in range(8)
        for repeat in range(3)
    }
    observed_coordinates = {
        (row["parent_id"], int(row["candidate_id"]), int(row["repeat_id"]))
        for row in order
    }
    checks = {
        "authorization_exact": auth["status"]
        == "P1_S4_FORMAL_1296_EXPLICITLY_AUTHORIZED"
        and auth["authorization_sha256"]
        == sha256_json(
            {
                key: value
                for key, value in auth.items()
                if key != "authorization_sha256"
            }
        ),
        "t0_exact": t0["status"] == "P1_S4_FORMAL_1296_READY",
        "s3_validation_pass": load(
            ROOT_OUT / "P1_S3_PARENT_INDEPENDENT_VALIDATION.json"
        )["status"]
        == "P1_S3_54_OF_54_PARENT_VALIDATION_PASS",
        "track_a_54_parent_exact_restore_pass": load(TRACK_A_STATUS)["status"]
        == "P1_R6R2_S4_S6_TRACK_A_EXACT_RESTORE_RECOVERY_COMPLETE"
        and auth["source_sha256"]["track_a_status"]
        == sha256_file(TRACK_A_STATUS),
        "selector_portfolio_frozen_and_validated": load(SELECTOR_FREEZE)["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_FROZEN_BEFORE_S4"
        and load(SELECTOR_VALIDATION)["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION_PASS"
        and auth["source_sha256"]["selector_freeze"]
        == sha256_file(SELECTOR_FREEZE)
        and auth["source_sha256"]["selector_validation"]
        == sha256_file(SELECTOR_VALIDATION),
        "runtime_exact": identity_runtime["python_executable"]
        == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
        and identity_runtime["python_version"] == "3.10.19",
        "service_health_identity_exact": health.get("status") == "healthy"
        and health.get("policy_loaded") is True
        and identity_sha == EXPECTED_SERVICE,
        "order_1296_coordinates_exact": len(order) == 1296
        and observed_coordinates == expected_coordinates
        and all(row["execution_index"] == index for index, row in enumerate(order)),
        "order_hash_exact": auth["source_sha256"]["execution_order"]
        == sha256_file(ORDER),
        "inventory_54_exact": len(inventory) == 54
        and auth["source_sha256"]["parent_inventory"] == sha256_file(INVENTORY),
        "candidate_contract_432_exact": len(candidates) == 432
        and auth["source_sha256"]["candidate_contract"] == sha256_file(CANDIDATES),
        "formal_k_fraction_repeats_exact": t0["formal_k"] == 8
        and t0["fraction"] == 0.5
        and t0["repeats"] == 3,
        "shards_9_x_144": t0["engineering_shards"] == 9
        and t0["branches_per_shard"] == 144,
        "runner_supervisor_hashes_exact": auth["source_sha256"]["formal_runner"]
        == sha256_file(Path(__file__))
        and auth["source_sha256"]["formal_supervisor"]
        == sha256_file(ROOT / "scripts/supervise_c3g_p1_s4_formal_1296.py"),
        "parent_sidecars_exact": all(
            (ROOT / row["parent_closure_file"]).is_file()
            and sha256_file(ROOT / row["parent_closure_file"])
            == row["parent_closure_file_sha256"]
            for row in inventory
        ),
        "paths_fresh_disk_sufficient": not OUTPUT.exists()
        and not CHECKPOINTS.exists()
        and __import__("shutil").disk_usage(ROOT).free > 20 * 1024**3,
        "no_training_mutation_calibration_locked": all(
            value == 0 for value in t0["forbidden_counters"].values()
        ),
        "automatic_retry_false": t0["automatic_retry"] is False,
    }
    value = {
        "schema_version": "c3g_p1_s4_formal_preflight_v1",
        "status": "P1_S4_FORMAL_1296_EXECUTION_READY"
        if all(checks.values())
        else "P1_S4_FORMAL_PREFLIGHT_BLOCKED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "service_identity_sha256": identity_sha,
        "service_health": health,
        "runtime_identity": identity_runtime,
        "formal_outcome_fields_read": 0,
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "t0": sha256_file(T0),
            "order": sha256_file(ORDER),
            "inventory": sha256_file(INVENTORY),
            "candidate_contract": sha256_file(CANDIDATES),
        },
    }
    value["preflight_sha256"] = sha256_json(value)
    atomic_json(PREFLIGHT, value)
    if not all(checks.values()):
        raise SystemExit("P1_S4_FORMAL_PREFLIGHT_BLOCKED")
    return t0, health, service_identity, identity_sha


def main() -> int:
    t0, _, identity, identity_sha = preflight()
    from c3g.experiments.f6_r2_execution import (
        FAMILIES,
        _append_log,
        _atomic_json,
        _atomic_jsonl,
        _run_branch,
    )

    inventory = {row["formal_parent_id"]: row for row in rows(INVENTORY)}
    candidates = {
        (row["parent_id"], int(row["candidate_id"])): row
        for row in rows(CANDIDATES)
    }
    order = rows(ORDER)
    base_protocol = load(ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    schema = load(ROOT / "F2_R2_OBSERVABILITY_SCHEMA.json")
    config = load(ROOT / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(config)
    )
    graphs = {
        "source_template_row0": load(
            ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"
        ),
        "source_template_row4": load(
            ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"
        ),
    }
    controller = load(ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")[
        "closed_loop_controller"
    ]
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    started = datetime.now(timezone.utc).isoformat()
    OUTPUT.mkdir()
    log = OUTPUT / "P1_S4_FORMAL_EXECUTION.log"
    summaries = []
    family = FAMILIES[0]
    try:
        for coordinate in order:
            parent_id = coordinate["parent_id"]
            candidate_id = int(coordinate["candidate_id"])
            repeat_id = int(coordinate["repeat_id"])
            parent_item = inventory[parent_id]
            contract = candidates[(parent_id, candidate_id)]
            snapshot = load_snapshot(
                ROOT / parent_item["parent_closure_file"],
                parent_item["parent_state_closure_sha256"],
            )

            def factory(
                root: Path,
                protocol_data: dict,
                row: int,
                frozen_snapshot=snapshot,
                item=parent_item,
            ):
                return build_s3_adapter(
                    root=root,
                    base_protocol=protocol_data,
                    synthetic_row=row,
                    reset_seed=int(item["reset_seed"]),
                    snapshot=frozen_snapshot,
                )

            parent = {
                "canonical_row": int(parent_item["synthetic_row"]),
                "split": "p1_s3_independent_structured_selector_cohort",
                "geometry_bin": "S3_NEW_GEOMETRY",
                "geometry_fingerprint": parent_item["geometry_fingerprint"],
                "parent_state_closure_sha256": parent_item[
                    "parent_state_closure_sha256"
                ],
                "parent_observation_sha256": parent_item[
                    "parent_observation_sha256"
                ],
                "parent_environment_timestep": int(
                    parent_item["parent_environment_timestep"]
                ),
            }
            formal_coordinate = {
                **contract["frozen_coordinate"],
                "candidate_index": candidate_id,
                "coordinate_sha256": contract["coordinate_sha256"],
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
                temporary_namespace="p1-s4",
                summary_extras={
                    "schema_version": "c3g_p1_s4_formal_branch_v1",
                    "s3_parent_id": parent_id,
                    "source_registered_parent_id": parent_item[
                        "source_registered_parent_id"
                    ],
                    "parent_spec_sha256": parent_item["parent_spec_sha256"],
                    "parent_closure_file_sha256": parent_item[
                        "parent_closure_file_sha256"
                    ],
                    "perturbation_vector_sha256": parent_item[
                        "perturbation_vector_sha256"
                    ],
                    "perturbation_type": parent_item["perturbation_type"],
                    "severity": parent_item["severity"],
                    "direction_sign": parent_item["direction_sign"],
                    "magnitude_m": parent_item["magnitude_m"],
                    "formal_fraction": 0.5,
                    "formal_k": 8,
                    "candidate_semantic_id": contract["candidate_semantic_id"],
                    "candidate_static_contract_sha256": contract[
                        "candidate_static_contract_sha256"
                    ],
                    "selector_v1_candidate": contract["selector_v1_candidate"],
                    "candidate_reselection_authorized": False,
                    "automatic_retry": False,
                    "historical_outcome_reads": 0,
                },
                write_branch_launcher_artifacts=True,
                request_namespace=f"p1-s4-{parent_id}-candidate-{candidate_id:02d}",
                force_execute_base=True,
                adapter_factory=factory,
            )
            summaries.append(summary)
            _append_log(
                log,
                f"branch_complete={len(summaries)}/1296 branch={coordinate['branch_id']}",
            )
            if len(summaries) % 144 == 0:
                checkpoint = {
                    "schema_version": "c3g_p1_s4_engineering_checkpoint_v1",
                    "shard": len(summaries) // 144,
                    "complete_prefix_branches": len(summaries),
                    "last_execution_index": int(coordinate["execution_index"]),
                    "last_branch_id": coordinate["branch_id"],
                    "complete_manifest_count": len(summaries),
                    "scientific_outcome_fields_read": 0,
                    "automatic_retry": False,
                }
                checkpoint["checkpoint_sha256"] = sha256_json(checkpoint)
                append_jsonl(CHECKPOINTS, checkpoint)
    except Exception as exc:
        failure = {
            "schema_version": "c3g_p1_s4_infrastructure_failure_v1",
            "status": "P1_S4_INFRASTRUCTURE_HARD_STOP",
            "completed_prefix_branches": len(summaries),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "completed_prefix_preserved": True,
            "incomplete_branch_excluded": True,
            "automatic_retry": False,
            "scientific_outcome_inspection": 0,
        }
        failure["failure_sha256"] = sha256_json(failure)
        _atomic_json(FAILURE, failure)
        raise
    rows_path = OUTPUT / "P1_S4_FORMAL_BRANCH_ROWS.jsonl"
    _atomic_jsonl(rows_path, summaries)
    completion = {
        "schema_version": "c3g_p1_s4_formal_completion_v1",
        "status": "P1_S4_FORMAL_1296_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "branches": len(summaries),
        "parents": 54,
        "formal_k": 8,
        "repeats": 3,
        "engineering_shards": 9,
        "service_identity_sha256": identity_sha,
        "automatic_retry": False,
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "formal_rows_sha256": sha256_file(rows_path),
        "checkpoint_rows_sha256": sha256_file(CHECKPOINTS),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(OUTPUT / "P1_S4_FORMAL_COMPLETION.json", completion)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
