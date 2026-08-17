#!/usr/bin/env python3
"""One-shot A6 formal-path exact revalidation after the Class-11 repair."""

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
S3 = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_r6r2_s4_s6_class11_repair_v1"
INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
AUTH = OUT / "P1_R6R2_S4_S6_CLASS_11_REPAIR_AUTHORIZATION_LOCK.json"
ACCEPTANCE = OUT / "P1_R6R2_S4_S6_A5_ENGINEERING_ACCEPTANCE.json"
REPORT = OUT / "P1_R6R2_S4_S6_A6_P1S3P046_REVALIDATION.json"
FAILURE = OUT / "P1_R6R2_S4_S6_A6_P1S3P046_FAILURE_LOCK.json"
PARENT_ID = "P1S3P-046"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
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
    if REPORT.exists() or FAILURE.exists():
        raise SystemExit("P1_R6R2_A6_OUTPUT_NOT_FRESH")
    authorization = load(AUTH)
    acceptance = load(ACCEPTANCE)
    if not (
        authorization["status"]
        == "P1_R6R2_S4_S6_CLASS_11_REPAIR_AUTHORIZED_EXECUTION_LOCKED"
        and authorization["authorization"]["repair_quota"] == 1
        and acceptance["status"]
        == "P1_R6R2_S4_S6_A5_CLASS_11_ENGINEERING_ACCEPTANCE_PASS"
    ):
        raise SystemExit("P1_R6R2_A6_AUTHORITY_INVALID")
    item = next(row for row in rows(INVENTORY) if row["formal_parent_id"] == PARENT_ID)
    adapter = None
    try:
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
        observation = adapter.reset()
        restored = adapter.save_state()
        closure_sha = restored.closure.state_hash
        observation_sha = hashlib.sha256(
            stable_observation_bytes(observation)
        ).hexdigest()
        contacts = semantic_contacts(adapter)
        termination = adapter._runtime_termination_state()
        runtime = runtime_identity(import_modules=True)
        controller_fields = (
            "controller/0/ee_ori_mat",
            "controller/0/ee_pos",
            "controller/0/initial_joint",
        )
        controller_exact = {
            key: (
                restored.closure.payload[key].dtype
                == snapshot.closure.payload[key].dtype
                and restored.closure.payload[key].shape
                == snapshot.closure.payload[key].shape
                and restored.closure.payload[key].tobytes()
                == snapshot.closure.payload[key].tobytes()
            )
            for key in controller_fields
        }
        checks = {
            "closure_203_fields_exact": len(restored.closure.payload)
            == len(snapshot.closure.payload)
            == int(item["closure_field_count"])
            == 203
            and closure_sha == item["parent_state_closure_sha256"],
            "controller_target_bytes_exact": all(controller_exact.values()),
            "observation_exact": observation_sha
            == item["parent_observation_sha256"],
            "contacts_exact": contacts == item["baseline_contact_classes"],
            "non_terminal": not bool(termination["internal_done"])
            and not bool(adapter._episode_done),
            "environment_timestep_exact": int(termination["environment_step"])
            == int(item["parent_environment_timestep"]),
            "runtime_exact": runtime["python_executable"]
            == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
            and runtime["python_version"] == "3.10.19",
        }
        report = {
            "schema_version": "c3g_p1_r6r2_s4_s6_a6_revalidation_v1",
            "status": (
                "P1_R6R2_S4_S6_A6_P1S3P046_FORMAL_PATH_PASS"
                if all(checks.values())
                else "P1_R6R2_S4_S6_A6_P1S3P046_FORMAL_PATH_FAILED"
            ),
            "parent_id": PARENT_ID,
            "checks": checks,
            "controller_field_exact": controller_exact,
            "expected_closure_sha256": item["parent_state_closure_sha256"],
            "actual_closure_sha256": closure_sha,
            "expected_observation_sha256": item["parent_observation_sha256"],
            "actual_observation_sha256": observation_sha,
            "expected_contact_classes": item["baseline_contact_classes"],
            "actual_contact_classes": contacts,
            "closure_field_count": len(restored.closure.payload),
            "simulator_resets": 1,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "outcome_reads": 0,
            "automatic_retry": False,
            "source_sha256": {
                "authorization": sha256_file(AUTH),
                "engineering_acceptance": sha256_file(ACCEPTANCE),
                "inventory": sha256_file(INVENTORY),
                "parent_snapshot": sha256_file(ROOT / item["parent_closure_file"]),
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
    except Exception as exc:
        failure = {
            "schema_version": "c3g_p1_r6r2_s4_s6_a6_failure_v1",
            "status": "P1_R6R2_S4_S6_A6_P1S3P046_INFRASTRUCTURE_OR_IDENTITY_HARD_STOP",
            "parent_id": PARENT_ID,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "simulator_resets_maximum": 1,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "outcome_reads": 0,
            "automatic_retry": False
        }
        failure["failure_sha256"] = sha256_json(failure)
        atomic_json(FAILURE, failure)
        raise
    finally:
        if adapter is not None:
            adapter.close()


if __name__ == "__main__":
    raise SystemExit(main())
