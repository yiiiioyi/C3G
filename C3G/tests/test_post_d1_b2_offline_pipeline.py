from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def run(script: str, run_root: Path) -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    subprocess.run(
        [os.sys.executable, str(ROOT / "scripts" / script), "--run-root", str(run_root)],
        cwd=ROOT,
        env=env,
        check=True,
    )


def test_synthetic_144_completion_quotient_metrics_and_route(tmp_path: Path):
    run_root = tmp_path / "synthetic_b2"
    order = [json.loads(line) for line in (CONTROL / "B2_EXECUTION_ORDER.jsonl").read_text().splitlines() if line]
    parents = {row["parent_id"]: row for row in (json.loads(line) for line in (CONTROL / "B2_FROZEN_PARENT_INVENTORY.jsonl").read_text().splitlines() if line)}
    tasks = sorted({row["task_id"] for row in parents.values()})
    task_winner = {task: index + 1 for index, task in enumerate(tasks)}
    for coordinate in order:
        parent = parents[coordinate["parent_id"]]
        arm = int(coordinate["arm_id"])
        repeat = int(coordinate["repeat_id"])
        branch_id = f"{parent['parent_id']}-arm-{arm}-repeat-{repeat}"
        directory = run_root / "formal_144" / "branches" / parent["parent_id"] / f"arm-{arm}" / f"repeat-{repeat}"
        directory.mkdir(parents=True)
        prefix = 0 if arm == 0 else 24
        steps = 1 if arm == 0 else 25
        actions = np.full((steps, 7), arm + 0.01 * tasks.index(parent["task_id"]), dtype=np.float64)
        states = np.full((steps, 12), 10 * arm + tasks.index(parent["task_id"]), dtype=np.float64)
        contacts = np.full((steps,), arm % 2 == 0, dtype=np.bool_)
        np.savez_compressed(directory / "trajectory.npz", actions=actions, states=states, target_contacts=contacts)
        dump(directory / "provider_rows.json", [])
        success = arm == task_winner[parent["task_id"]]
        summary = {
            "schema_version": "c3g_post_d1_b2_branch_v1",
            "status": "COMPLETE",
            "branch_id": branch_id,
            "execution_index": coordinate["execution_index"],
            "parent_id": parent["parent_id"],
            "task_id": parent["task_id"],
            "arm_id": arm,
            "repeat_id": repeat,
            "formal_fraction": 0.5,
            "candidate_prefix_steps": prefix,
            "environment_steps": steps,
            "provider_requests": 0,
            "terminal_success": success,
            "terminal_reason": "SUCCESS" if success else "TIME_LIMIT",
            "action_sequence_sha256": ahash(actions),
            "state_trajectory_sha256": ahash(states),
            "contact_event_sha256": hashlib.sha256(json.dumps(contacts.tolist(), separators=(",", ":")).encode()).hexdigest(),
            "phase_sequence_sha256": "0" * 64,
            "parent_closure_sha256": parent["closure_sha256"],
            "infrastructure_failure": False,
            "post_terminal_env_step": 0,
            "post_terminal_provider_request": 0,
            "automatic_retry": False,
        }
        dump(directory / "branch_summary.json", summary)
        files = {path.name: file_hash(path) for path in sorted(directory.iterdir()) if path.is_file()}
        dump(directory / "branch_manifest.json", {"status": "COMPLETE", "branch_id": branch_id, "files_sha256": files})
    dump(run_root / "B2_FORMAL_PREFLIGHT.json", {"status": "B2_FORMAL_144_EXECUTION_READY"})
    dump(
        run_root / "B2_FORMAL_COMPLETION.json",
        {
            "schema_version": "c3g_post_d1_b2_formal_completion_v1",
            "status": "B2_FORMAL_144_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
            "completed": 144,
            "total": 144,
            "reuse": 0,
            "automatic_retry": False,
            "terminal_outcome_aggregation_run": False,
        },
    )

    run("validate_c3g_post_d1_b2_formal_completion.py", run_root)
    completion = json.loads((run_root / "B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json").read_text())
    assert completion["status"] == "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_PASS"
    assert completion["passed"] == completion["total"] == 12

    run("aggregate_c3g_post_d1_b2_metrics.py", run_root)
    metrics = json.loads((run_root / "B2_FROZEN_METRICS.json").read_text())
    route = json.loads((run_root / "B2_SCIENTIFIC_ROUTE.json").read_text())
    assert metrics["realized_k_eff_min"] == metrics["realized_k_eff_max"] == 8
    assert metrics["mismatch_tasks"] == []
    assert metrics["pairwise_task_ranking_inversions"]
    assert route["status"] == "B2_CROSS_TASK_AUDIT_SIGNAL_PRESENT_B3_PROTOCOL_AUTHORIZED_NOT_RUN"

    run("validate_c3g_post_d1_b2_metrics.py", run_root)
    validation = json.loads((run_root / "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json").read_text())
    assert validation["status"] == "B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION_PASS"
    assert validation["passed"] == validation["total"] == 13
