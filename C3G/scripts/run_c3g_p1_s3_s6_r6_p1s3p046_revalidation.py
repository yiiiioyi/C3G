#!/usr/bin/env python3
"""Single formal-path revalidation of P1S3P-046 after the Class-C repair."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import contact_pairs
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_s3_s6_r6_minimal_repair_v1"
INVENTORY = S / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
SCOPE = OUT / "P1_S3_S6_R6_REPAIR_SCOPE_FREEZE.json"
REPORT = OUT / "P1_S3_S6_R6_P1S3P046_REVALIDATION.json"
PARENT_ID = "P1S3P-046"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def semantic_contacts(adapter) -> list[list[str]]:
    return [
        list(pair)
        for pair in sorted(
            {
                tuple(sorted((str(row["object_a"]), str(row["object_b"]))))
                for row in contact_pairs(adapter)
            }
        )
    ]


def main() -> int:
    if REPORT.exists():
        raise SystemExit("P1_S3_S6_R6_P1S3P046_REVALIDATION_NOT_FRESH")
    if load(SCOPE)["status"] != "P1_S3_S6_R6_CLASS_C_REPAIR_SCOPE_FROZEN":
        raise SystemExit("P1_S3_S6_R6_REPAIR_SCOPE_INVALID")
    item = next(
        row for row in jsonl(INVENTORY) if row["formal_parent_id"] == PARENT_ID
    )
    snapshot = load_snapshot(
        ROOT / item["parent_closure_file"],
        item["parent_state_closure_sha256"],
    )
    adapter = build_s3_adapter(
        root=ROOT,
        base_protocol=load(BASE_PROTOCOL),
        synthetic_row=int(item["synthetic_row"]),
        reset_seed=int(item["reset_seed"]),
        snapshot=snapshot,
    )
    try:
        observation = adapter.reset()
        closure_sha = adapter.state_closure_hash()
        observation_sha = hashlib.sha256(
            stable_observation_bytes(observation)
        ).hexdigest()
        contacts = semantic_contacts(adapter)
        termination = adapter._runtime_termination_state()
        runtime = runtime_identity(import_modules=True)
        checks = {
            "closure_exact": closure_sha
            == item["parent_state_closure_sha256"],
            "observation_exact": observation_sha
            == item["parent_observation_sha256"],
            "contacts_exact": contacts == item["baseline_contact_classes"],
            "non_terminal": not bool(termination["internal_done"])
            and not bool(adapter._episode_done),
            "environment_timestep_exact": int(termination["environment_step"])
            == int(item["parent_environment_timestep"]),
            "runtime_exact": runtime["python_executable"]
            == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
            and runtime["python_version"] == "3.10.19"
            and runtime["conda_prefix"]
            == "/home/yixiuhong/.conda/envs/pi0lerobot",
        }
        report = {
            "schema_version": "c3g_p1_s3_s6_r6_p1s3p046_revalidation_v1",
            "status": (
                "P1_S3_S6_R6_P1S3P046_FORMAL_PATH_PASS"
                if all(checks.values())
                else "P1_S3_S6_R6_P1S3P046_FORMAL_PATH_FAILED"
            ),
            "parent_id": PARENT_ID,
            "checks": checks,
            "expected_closure_sha256": item["parent_state_closure_sha256"],
            "actual_closure_sha256": closure_sha,
            "expected_observation_sha256": item["parent_observation_sha256"],
            "actual_observation_sha256": observation_sha,
            "expected_contact_classes": item["baseline_contact_classes"],
            "actual_contact_classes": contacts,
            "formal_child_python": runtime["python_executable"],
            "formal_working_directory": str(ROOT),
            "formal_environment": runtime["cpu_glx_environment"],
            "simulator_resets": 1,
            "formal_rollout_env_steps": 0,
            "provider_inferences": 0,
            "candidate_executions": 0,
            "outcome_reads": 0,
            "automatic_retry": False,
            "source_sha256": {
                "scope": sha256_file(SCOPE),
                "inventory": sha256_file(INVENTORY),
                "parent_snapshot": sha256_file(
                    ROOT / item["parent_closure_file"]
                ),
                "perturbation_vector": sha256_file(
                    ROOT / item["perturbation_vector_file"]
                ),
                "libero_state_repaired": sha256_file(
                    ROOT / "c3g/sim/libero_state.py"
                ),
                "parent_adapter": sha256_file(
                    ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
                ),
                "runner": sha256_file(Path(__file__)),
            },
        }
        report["report_sha256"] = sha256_json(report)
        atomic_json(REPORT, report)
        print(report["status"])
        return 0 if all(checks.values()) else 2
    finally:
        adapter.close()


if __name__ == "__main__":
    raise SystemExit(main())
