#!/usr/bin/env python3
"""Single B0 runtime preflight for the outcome-blind Position-V2 reselection."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_b1_static_identity_v1/B0_STATIC_TASK_IDENTITY_AUDIT.json"
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_position_runtime_preflight_v1"


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def contact_hash(adapter: PositionTaskTransplantAdapter) -> str:
    sim = adapter.env.env.sim
    rows = []
    for index in range(int(sim.data.ncon)):
        contact = sim.data.contact[index]
        rows.append(sorted((sim.model.geom_id2name(int(contact.geom1)) or "", sim.model.geom_id2name(int(contact.geom2)) or "")))
    return hashlib.sha256(json.dumps(sorted(rows), separators=(",", ":")).encode()).hexdigest()


def main() -> int:
    if OUT.exists():
        raise SystemExit("B0_RUNTIME_OUTPUT_NOT_FRESH")
    static = json.loads(STATIC.read_text())
    if static.get("status") != "B0_ORIGINAL_THREE_TASK_IDENTITY_REJECTED_POSITION_V2_RESELECTION_PREPARED_NOT_RUN":
        raise SystemExit("B0_STATIC_AUTHORITY_MISMATCH")
    OUT.mkdir(parents=True)
    t0 = {
        "schema_version": "c3g_post_d1_b0_runtime_t0_v1",
        "status": "B0_POSITION_V2_RUNTIME_PREFLIGHT_FROZEN",
        "static_authority_sha256": sha256_file(STATIC),
        "task_count": 3,
        "episode_index": 0,
        "seed": 20260715,
        "settle_passive_steps_per_task": 10,
        "acceptance_passive_steps_per_task": 1,
        "passive_action": [0, 0, 0, 0, 0, 0, -1],
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "runtime_environment": {key: os.environ.get(key, "") for key in ("MUJOCO_GL", "PYOPENGL_PLATFORM", "LIBGL_ALWAYS_SOFTWARE", "CONDA_PREFIX")},
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(OUT / "B0_RUNTIME_T0.json", t0)

    rows = []
    for task in static["outcome_blind_position_v2_reselection"]:
        adapter = None
        row = {"task_id": task["task_id"], "suite": task["suite"], "suite_task_index": task["suite_task_index"], "automatic_retry": False}
        try:
            adapter = PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
                suite=task["suite"], task_id=task["suite_task_index"], episode_index=0, seed=20260715,
                identity_path=ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json", settle_steps=10,
            ))
            observation = adapter.reset()
            closure_before = adapter.state_closure_hash()
            observation_before = adapter.observation_hash()
            contact_before = contact_hash(adapter)
            snapshot = adapter.save_state()
            adapter.env.step(np.asarray([0, 0, 0, 0, 0, 0, -1], dtype=np.float32))
            adapter.restore_state(snapshot)
            closure_after = adapter.state_closure_hash()
            observation_after = adapter.observation_hash()
            contact_after = contact_hash(adapter)
            required = {"robot0_eef_pos", "robot0_eef_quat", "robot0_gripper_qpos", "agentview_image", "robot0_eye_in_hand_image"}
            row.update({
                "status": "PASS",
                "instruction": adapter.task_instruction,
                "observation_required_keys_pass": required.issubset(observation),
                "observation_all_finite": all(np.isfinite(np.asarray(value)).all() for value in observation.values()),
                "closure_before": closure_before,
                "closure_after": closure_after,
                "closure_exact": closure_before == closure_after,
                "observation_before": observation_before,
                "observation_after": observation_after,
                "observation_exact": observation_before == observation_after,
                "contact_before": contact_before,
                "contact_after": contact_after,
                "contact_exact": contact_before == contact_after,
                "controller_passive_action_accepted": True,
                "simulator_reset": 1,
                "env_step": 11,
                "provider_request": 0,
                "candidate_execution": 0,
                "outcome_read": 0,
            })
            row["runtime_gate_pass"] = all((row["observation_required_keys_pass"], row["observation_all_finite"], row["closure_exact"], row["observation_exact"], row["contact_exact"]))
        except Exception as exc:
            row.update({
                "status": "FAIL",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "runtime_gate_pass": False,
                "provider_request": 0,
                "candidate_execution": 0,
                "outcome_read": 0,
            })
        finally:
            if adapter is not None:
                adapter.close()
        rows.append(row)
        atomic_json(OUT / f"{task['task_id']}.json", row)

    passed = sum(row["runtime_gate_pass"] for row in rows)
    report = {
        "schema_version": "c3g_post_d1_b0_position_runtime_preflight_v1",
        "status": "B0_POSITION_V2_RUNTIME_PREFLIGHT_PASS_3_OF_3" if passed == 3 else "B0_POSITION_V2_RUNTIME_PREFLIGHT_FAIL",
        "passed_tasks": passed,
        "total_tasks": 3,
        "rows": rows,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "b2_authorized_to_start": False,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(OUT / "B0_RUNTIME_PREFLIGHT_REPORT.json", report)
    return 0 if passed == 3 else 1


if __name__ == "__main__":
    raise SystemExit(main())
