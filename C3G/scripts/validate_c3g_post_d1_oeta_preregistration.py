#!/usr/bin/env python3
"""Independent OETA preregistration validator; imports no builder."""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
PROTOCOL = OUTPUT / "OETA_PREREGISTERED_PROTOCOL.json"
PAIRS = OUTPUT / "OETA_PLANNED_PAIR_INVENTORY.jsonl"
ORDER = OUTPUT / "OETA_EXECUTION_ORDER.jsonl"
STATUS = OUTPUT / "OETA_PREREGISTRATION_STATUS.json"
REPORT = OUTPUT / "OETA_PREREGISTRATION_INDEPENDENT_VALIDATION.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OETA_PREREGISTRATION_VALIDATION_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    pairs, order = rows(PAIRS), rows(ORDER)
    status = json.loads(STATUS.read_text())
    pair_ids = {row["pair_id"] for row in pairs}
    task_counts = Counter(row["task_id"] for row in pairs)
    kind_counts = Counter(row["pair_kind"] for row in pairs)
    coordinate_keys = {(row["pair_id"], row["side_id"], int(row["arm_id"]), int(row["repeat_id"])) for row in order}
    expected_coordinates = set()
    for pair in pairs:
        for side in (pair["side_a"], pair["side_b"]):
            for arm in range(8):
                for repeat in range(3):
                    expected_coordinates.add((pair["pair_id"], side["side_id"], arm, repeat))
    pair_hashes = all(row["pair_registration_sha256"] == sha256_json({key: value for key, value in row.items() if key != "pair_registration_sha256"}) for row in pairs)
    order_hashes = all(row["coordinate_sha256"] == sha256_json({key: value for key, value in row.items() if key != "coordinate_sha256"}) for row in order)
    controls = [row for row in pairs if row["pair_kind"] == "identical_physics_control"]
    experiments = [row for row in pairs if row["pair_kind"] == "hidden_friction_experimental"]
    checks = {
        "protocol_status_exact": protocol.get("status") == "OETA_PROTOCOL_FROZEN_PAIR_MATERIALIZATION_NOT_AUTHORIZED",
        "protocol_self_hash": protocol["protocol_sha256"] == sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "pairs_21_unique": len(pairs) == len(pair_ids) == 21,
        "three_tasks_seven_pairs_each": len(task_counts) == 3 and set(task_counts.values()) == {7},
        "kind_counts_exact": kind_counts == {"hidden_friction_experimental": 18, "identical_physics_control": 3},
        "episodes_fresh_disjoint": all(row["episode_index"] in range(19, 26) and row["b2_episode0_excluded"] and row["b3_episode_1_to_18_excluded"] for row in pairs),
        "experimental_multipliers_exact": all(row["side_a"]["sliding_friction_multiplier"] == 0.5 and row["side_b"]["sliding_friction_multiplier"] == 1.5 for row in experiments),
        "control_multipliers_exact": len(controls) == 3 and all(row["side_a"]["sliding_friction_multiplier"] == row["side_b"]["sliding_friction_multiplier"] == 1.0 for row in controls),
        "pair_hashes_exact": pair_hashes,
        "order_1008_index_exact": len(order) == 1008 and all(row["execution_index"] == index for index, row in enumerate(order)),
        "coordinates_exact_unique": len(coordinate_keys) == 1008 and coordinate_keys == expected_coordinates,
        "order_hashes_exact": order_hashes,
        "frozen_file_hashes_exact": protocol["source_sha256"]["pair_inventory"] == sha256_file(PAIRS) and protocol["source_sha256"]["execution_order"] == sha256_file(ORDER),
        "statistics_exact": protocol["statistics"]["bootstrap"]["resamples"] == 100000 and protocol["statistics"]["bootstrap"]["seed"] == 20260806 and protocol["statistics"]["gate"]["minimum_positive_gap_pairs"] == 4,
        "status_hashes_exact": status["protocol_sha256"] == sha256_file(PROTOCOL) and status["pair_inventory_sha256"] == sha256_file(PAIRS) and status["execution_order_sha256"] == sha256_file(ORDER),
        "zero_execution_not_authorized": all(status[key] == 0 for key in ("simulator_reset", "env_step", "provider_request", "candidate_execution", "outcome_read")) and status["formal_execution_started"] is False,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_oeta_preregistration_independent_validation_v1",
        "status": "OETA_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS_AWAITING_EXPLICIT_PAIR_MATERIALIZATION_AUTHORIZATION" if passed == len(checks) else "OETA_PREREGISTRATION_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_builder": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "formal_branch": 0,
    }
    atomic(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
