#!/usr/bin/env python3
"""One-shot exact-identity confirmation for the authorized S4 cache repair."""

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
REPORT = OUT / "P1_S4_RUNTIME_CACHE_REPAIR_P1S3P046_CONFIRMATION.json"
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
        list(value)
        for value in sorted(
            {
                tuple(sorted((str(pair["object_a"]), str(pair["object_b"]))))
                for pair in contact_pairs(adapter)
            }
        )
    ]


def main() -> int:
    if REPORT.exists():
        raise SystemExit("P1_S4_RUNTIME_CACHE_CONFIRMATION_NOT_FRESH")
    authorization = load(AUTH)
    if (
        authorization["status"]
        != "P1_S4_EXACT_CLOSURE_RUNTIME_CACHE_REPAIR_EXPLICITLY_AUTHORIZED"
        or authorization["authorized_single_parent_confirmation"] != 1
        or authorization["confirmation_parent_id"] != PARENT_ID
    ):
        raise SystemExit("P1_S4_RUNTIME_CACHE_REPAIR_AUTHORITY_INVALID")
    inventory = {row["formal_parent_id"]: row for row in jsonl(INVENTORY)}
    item = inventory[PARENT_ID]
    snapshot = load_snapshot(
        ROOT / item["parent_closure_file"], item["parent_state_closure_sha256"]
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
        runtime = adapter._runtime_termination_state()
        checks = {
            "closure_exact": closure_sha == item["parent_state_closure_sha256"],
            "observation_exact": observation_sha
            == item["parent_observation_sha256"],
            "contacts_exact": contacts == item["baseline_contact_classes"],
            "environment_timestep_exact": int(runtime["environment_step"])
            == int(item["parent_environment_timestep"]),
            "not_terminal": not bool(runtime["internal_done"])
            and not bool(adapter._episode_done),
        }
        report = {
            "schema_version": "c3g_p1_s4_runtime_cache_repair_confirmation_v1",
            "status": (
                "P1_S4_RUNTIME_CACHE_REPAIR_P1S3P046_PASS"
                if all(checks.values())
                else "P1_S4_RUNTIME_CACHE_REPAIR_P1S3P046_HARD_STOP"
            ),
            "parent_id": PARENT_ID,
            "checks": checks,
            "expected_closure_sha256": item["parent_state_closure_sha256"],
            "actual_closure_sha256": closure_sha,
            "expected_observation_sha256": item["parent_observation_sha256"],
            "actual_observation_sha256": observation_sha,
            "expected_contact_classes": item["baseline_contact_classes"],
            "actual_contact_classes": contacts,
            "simulator_resets": 1,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "automatic_retry": False,
            "automatic_s4_launch": False,
            "source_sha256": {
                "authorization": sha256_file(AUTH),
                "inventory": sha256_file(INVENTORY),
                "libero_state": sha256_file(ROOT / "c3g/sim/libero_state.py"),
                "parent_adapter": sha256_file(
                    ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
                ),
                "runner": sha256_file(Path(__file__)),
            },
        }
        report["report_sha256"] = sha256_json(report)
        atomic_json(REPORT, report)
        print(report["status"])
        if not all(checks.values()):
            raise SystemExit(2)
    finally:
        adapter.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
