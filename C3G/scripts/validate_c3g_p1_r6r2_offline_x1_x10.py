#!/usr/bin/env python3
"""Independent validation of X1-X10; does not import the execution script."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_r6r2_s4_s6_offline_x1_x10_v1"
PROTOCOL = OUT / "P1_R6R2_OFFLINE_X1_X10_PROTOCOL.json"
STATUS = OUT / "P1_R6R2_OFFLINE_X1_X10_STATUS.json"
RUNNER = ROOT / "scripts/run_c3g_p1_r6r2_offline_x1_x10.py"
OUTPUT = OUT / "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def exact(value: dict, field: str) -> bool:
    return value[field] == sha256_json(
        {key: item for key, item in value.items() if key != field}
    )


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_R6R2_X1_X10_VALIDATION_NOT_FRESH")
    protocol = load(PROTOCOL)
    status = load(STATUS)
    artifacts = {
        index: load(next(OUT.glob(f"P1_R6R2_X{index}_*.json")))
        for index in range(1, 11)
    }
    runner_source = RUNNER.read_text()
    boundaries = [
        artifact["execution_boundary"] for artifact in artifacts.values()
    ]
    checks = {
        "protocol_self_hash_and_order_exact": exact(protocol, "protocol_sha256")
        and protocol["execution_order"] == [f"X{index}" for index in range(1, 11)],
        "status_self_hash_and_complete": exact(status, "status_sha256")
        and status["status"]
        == "P1_R6R2_OFFLINE_X1_X10_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "ten_artifacts_present_and_self_exact": len(artifacts) == 10
        and all(exact(value, "artifact_sha256") for value in artifacts.values()),
        "artifact_hash_inventory_exact": all(
            status["artifacts"].get(
                next(OUT.glob(f"P1_R6R2_X{index}_*.json")).name
            )
            == sha256_file(next(OUT.glob(f"P1_R6R2_X{index}_*.json")))
            for index in range(1, 11)
        ),
        "zero_execution_and_outcome_boundary": all(
            boundary["simulator_reset"] == 0
            and boundary["env_step"] == 0
            and boundary["provider_action_request"] == 0
            and boundary["candidate_execution"] == 0
            and boundary["s4_scientific_outcome_read"] == 0
            and boundary["selector_refit_or_mutation"] == 0
            for boundary in boundaries
        ),
        "x1_coverage_exact": artifacts[1]["parents"] == 54
        and artifacts[1]["cells"] == 18
        and artifacts[1]["all_18_cells_have_3_parents"] is True
        and artifacts[1]["unique_geometry_fingerprints"] == 54,
        "x2_prediction_coverage_exact": artifacts[2]["prediction_rows"] == 270
        and set(artifacts[2]["selectors"])
        == {
            "Structured_V1",
            "Residual",
            "Base_relative_Listwise",
            "Hierarchical",
            "Observable_only",
        }
        and all(value["rows"] == 54 for value in artifacts[2]["selectors"].values()),
        "x3_reproduction_and_leakage_checks": all(
            value == 54
            for value in artifacts[3]["frozen_prediction_reproduction"].values()
        )
        and artifacts[3]["structured_sign_invariance"] is True
        and artifacts[3]["parent_id_feature_absent"] is True
        and artifacts[3]["candidate_id_feature_absent"] is True
        and artifacts[3]["listwise_permutation_invariance"] is True,
        "x4_support_accounting_exact": all(
            value["support_pass"] + value["support_fail"] == 54
            for value in artifacts[4]["selectors"].values()
        )
        and artifacts[4]["all_unsupported_cases_fail_closed"] is True,
        "x5_synthetic_routes_6_of_6": artifacts[5]["passed"]
        == artifacts[5]["total"]
        == 6,
        "x6_exact_mde_recomputed": artifacts[6][
            "minimum_zero_harm_rescues_for_p_lt_0_05"
        ]
        == 6
        and artifacts[6]["minimum_zero_harm_effect_rate"] == 6 / 54,
        "x7_seed_and_scenarios_exact": artifacts[7]["seed"] == 20260731
        and artifacts[7]["bootstrap_replicates"] == 5000
        and len(artifacts[7]["scenarios"]) == 5,
        "x8_regression_6_of_6": artifacts[8]["passed"]
        == artifacts[8]["total"]
        == 6
        and all(artifacts[8]["tests"].values()),
        "x9_contract_6_of_6": artifacts[9]["passed"]
        == artifacts[9]["total"]
        == 6
        and all(artifacts[9]["checks"].values())
        and artifacts[9]["formal_k"] == 8
        and artifacts[9]["training_k_eff"] == 7,
        "x10_infrastructure_8_of_8": artifacts[10]["passed"]
        == artifacts[10]["total"]
        == 8
        and all(artifacts[10]["checks"].values())
        and artifacts[10]["branch_artifact_files_opened"] == 0
        and artifacts[10]["branch_manifest_contents_read"] == 0,
        "runner_has_no_terminal_success_access": "terminal_success" not in runner_source
        and "P1_S4_FORMAL_BRANCH_ROWS" not in runner_source,
    }
    value = {
        "schema_version": "c3g_p1_r6r2_offline_x1_x10_independent_validation_v1",
        "status": (
            "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_PASS"
            if all(checks.values())
            else "P1_R6R2_OFFLINE_X1_X10_INDEPENDENT_VALIDATION_FAIL"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "source_sha256": {
            "protocol": sha256_file(PROTOCOL),
            "status": sha256_file(STATUS),
            "runner": sha256_file(RUNNER),
            "validator": sha256_file(Path(__file__)),
        },
        "simulator_reset": 0,
        "env_step": 0,
        "provider_action_request": 0,
        "candidate_execution": 0,
        "s4_scientific_outcome_read": 0,
    }
    value["validation_sha256"] = sha256_json(value)
    with tempfile.NamedTemporaryFile("w", dir=OUT, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(OUTPUT)
    print(value["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
