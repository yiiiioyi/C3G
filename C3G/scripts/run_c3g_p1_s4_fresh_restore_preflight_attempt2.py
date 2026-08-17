#!/usr/bin/env python3
"""Fresh-output 54-parent exact reconstruction after the runtime-cache repair."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import contact_pairs
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
INVENTORY = OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
AUTH = OUT / "P1_S4_EXACT_CLOSURE_RUNTIME_CACHE_REPAIR_AUTHORIZATION.json"
CONFIRMATION = OUT / "P1_S4_RUNTIME_CACHE_REPAIR_P1S3P046_CONFIRMATION.json"
ROWS = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT_ATTEMPT2_ROWS.jsonl"
REPORT = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT_ATTEMPT2.json"
FAILURE = OUT / "P1_S4_FRESH_RESTORE_PREFLIGHT_ATTEMPT2_FAILURE_LOCK.json"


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


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def semantic_contacts(adapter) -> list[list[str]]:
    return [
        list(value)
        for value in sorted(
            {
                tuple(sorted((str(pair["object_a"]), str(pair["object_b"]))))
                for pair in contact_pairs(adapter)
            }
        )
    ]


def main() -> int:
    if any(path.exists() for path in (ROWS, REPORT, FAILURE)):
        raise SystemExit("P1_S4_FRESH_RESTORE_ATTEMPT2_NOT_FRESH")
    authorization = load(AUTH)
    confirmation = load(CONFIRMATION)
    if (
        authorization["status"]
        != "P1_S4_EXACT_CLOSURE_RUNTIME_CACHE_REPAIR_EXPLICITLY_AUTHORIZED"
        or authorization["authorized_full_parent_preflight_executions"] != 1
        or confirmation["status"]
        != "P1_S4_RUNTIME_CACHE_REPAIR_P1S3P046_PASS"
    ):
        raise SystemExit("P1_S4_FRESH_RESTORE_ATTEMPT2_AUTHORITY_INVALID")
    inventory = jsonl(INVENTORY)
    if len(inventory) != 54:
        raise SystemExit("P1_S4_FRESH_RESTORE_ATTEMPT2_INVENTORY_INVALID")
    protocol = load(BASE_PROTOCOL)
    rows: list[dict] = []
    try:
        for item in inventory:
            snapshot = load_snapshot(
                ROOT / item["parent_closure_file"],
                item["parent_state_closure_sha256"],
            )
            adapter = build_s3_adapter(
                root=ROOT,
                base_protocol=protocol,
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
                runtime = adapter._runtime_termination_state()
                checks = {
                    "closure_exact": closure_sha
                    == item["parent_state_closure_sha256"],
                    "observation_exact": observation_sha
                    == item["parent_observation_sha256"],
                    "contacts_exact": contacts
                    == item["baseline_contact_classes"],
                    "environment_timestep_exact": int(runtime["environment_step"])
                    == int(item["parent_environment_timestep"]),
                    "not_terminal": not bool(runtime["internal_done"])
                    and not bool(adapter._episode_done),
                }
                row = {
                    "schema_version": "c3g_p1_s4_fresh_restore_preflight_row_v2",
                    "formal_parent_id": item["formal_parent_id"],
                    "checks": checks,
                    "pass": all(checks.values()),
                    "restored_closure_sha256": closure_sha,
                    "restored_observation_sha256": observation_sha,
                    "restored_contact_classes": contacts,
                    "simulator_reset": 1,
                    "env_step": 0,
                    "provider_request": 0,
                    "candidate_execution": 0,
                    "candidate_outcome_read": 0,
                }
                row["row_sha256"] = sha256_json(row)
                rows.append(row)
                print(
                    json.dumps(
                        {
                            "formal_parent_id": item["formal_parent_id"],
                            "status": "PASS" if row["pass"] else "FAIL",
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
                if not row["pass"]:
                    raise RuntimeError(
                        f"P1_S4_FRESH_RESTORE_ATTEMPT2_IDENTITY_FAIL:"
                        f"{item['formal_parent_id']}"
                    )
            finally:
                adapter.close()
    except Exception as exc:
        atomic_jsonl(ROWS, rows)
        failure = {
            "schema_version": "c3g_p1_s4_fresh_restore_failure_v2",
            "status": "P1_S4_FRESH_RESTORE_ATTEMPT2_HARD_STOP",
            "completed_parent_prefix": len(rows),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "automatic_retry": False,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
        }
        failure["failure_sha256"] = sha256_json(failure)
        atomic_json(FAILURE, failure)
        raise
    atomic_jsonl(ROWS, rows)
    report = {
        "schema_version": "c3g_p1_s4_fresh_restore_preflight_v2",
        "status": "P1_S4_FRESH_RESTORE_ATTEMPT2_54_OF_54_PASS",
        "parents": 54,
        "closure_exact": sum(row["checks"]["closure_exact"] for row in rows),
        "observation_exact": sum(row["checks"]["observation_exact"] for row in rows),
        "contacts_exact": sum(row["checks"]["contacts_exact"] for row in rows),
        "timestep_exact": sum(
            row["checks"]["environment_timestep_exact"] for row in rows
        ),
        "simulator_resets": 54,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "automatic_retry": False,
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "confirmation": sha256_file(CONFIRMATION),
            "inventory": sha256_file(INVENTORY),
            "libero_state": sha256_file(ROOT / "c3g/sim/libero_state.py"),
            "parent_adapter": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
            ),
            "rows": sha256_file(ROWS),
            "runner": sha256_file(Path(__file__)),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(report["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
