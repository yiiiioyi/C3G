#!/usr/bin/env python3
"""Run the frozen OFG-R1 Base-only eligibility screen once."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OUT = Path(os.environ.get("C3G_OFG_BASE_SCREEN_ROOT", str(ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_not_authorized"))).resolve()
REGISTRY = CONTROL / "OFG_TASK_REGISTRY.json"
PROTOCOL = CONTROL / "OFG_BASE_SCREEN_PROTOCOL.json"
ORDER = CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"
VALIDATION = CONTROL / "OFG_TASK_PREREGISTRATION_INDEPENDENT_VALIDATION.json"
AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_EXECUTION_AUTHORIZATION.json"
CONFIG = ROOT / "configs/external_policy_identity.json"
FIXED_AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
T0 = OUT / "OFG_BASE_SCREEN_T0.json"
FAILURE = OUT / "OFG_BASE_SCREEN_INFRASTRUCTURE_FAILURE.json"
COMPLETION = OUT / "OFG_BASE_SCREEN_COMPLETION.json"
SELECTION = OUT / "OFG_TASK_SELECTION_REPORT.json"
PARENTS = OUT / "screened_parents"


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_npz(path: Path, values: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        np.savez_compressed(handle, **values)
        handle.flush()
        temporary = Path(handle.name)
    temporary.replace(path)


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode())
    digest.update(array.dtype.str.encode())
    digest.update(array.tobytes())
    return digest.hexdigest()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def adapter_for(task: dict, coordinate: dict) -> PositionTaskTransplantAdapter:
    return PositionTaskTransplantAdapter(
        PositionTaskTransplantConfig(
            suite=task["suite"],
            task_id=int(task["suite_task_index"]),
            episode_index=int(coordinate["episode_index"]),
            seed=int(coordinate["environment_seed"]),
            identity_path=ROOT / "LIBERO_PRO_BENCHMARK_IDENTITY.json",
            settle_steps=10,
            max_episode_steps=400,
        )
    )


def preflight() -> tuple[ExternalPolicyServiceClient, dict, dict[str, dict], dict[str, list[dict]], dict]:
    if os.environ.get("C3G_OFG_BASE_SCREEN_ROOT") is None:
        raise SystemExit("OFG_BASE_SCREEN_EXPLICIT_VERSIONED_ROOT_REQUIRED")
    if OUT.exists():
        raise SystemExit("OFG_BASE_SCREEN_OUTPUT_NOT_FRESH")
    authorization = json.loads(AUTHORIZATION.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    registry = json.loads(REGISTRY.read_text())
    validation = json.loads(VALIDATION.read_text())
    expected_root = str(OUT.relative_to(ROOT))
    checks = {
        "authorization_exact": authorization.get("status") == "OFG_BASE_SCREEN_EXPLICITLY_AUTHORIZED_ONCE",
        "runner_hash_exact": authorization.get("runner_sha256") == sha256_file(Path(__file__)),
        "protocol_hash_exact": authorization.get("protocol_sha256") == sha256_file(PROTOCOL),
        "registry_hash_exact": authorization.get("task_registry_sha256") == sha256_file(REGISTRY),
        "order_hash_exact": authorization.get("execution_order_sha256") == sha256_file(ORDER),
        "output_root_exact": authorization.get("output_root") == expected_root,
        "preregistration_pass": validation.get("status") == "OFG_TASK_PREREGISTRATION_INDEPENDENT_VALIDATION_PASS_BASE_SCREEN_READY",
        "protocol_frozen": protocol.get("status") == "OFG_BASE_SCREEN_PROTOCOL_FROZEN_EXECUTION_AUTHORIZED_ONCE",
        "cpu_guard": os.environ.get("C3G_DEVICE") == "cpu" and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "fresh": not OUT.exists(),
        "candidate_forbidden": authorization.get("candidate_execution_authorized") is False and authorization.get("candidate_outcome_read_authorized") is False,
        "formal_forbidden": authorization.get("b3_formal_authorized") is False and authorization.get("oeta_formal_authorized") is False,
        "automatic_retry_false": authorization.get("automatic_retry") is False,
    }
    OUT.mkdir(parents=True)
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(json.loads(CONFIG.read_text())))
    health, identities, probes = [], [], []
    if all(checks.values()):
        authority = json.loads(FIXED_AUTHORITY.read_text())
        observation = (ROOT / authority["observation_file"]).read_bytes()
        for index in range(3):
            health.append(dict(client.health()))
            identities.append(client.identity().to_dict())
            _, _, _, metadata = client.infer(
                observation_bytes=observation,
                instruction=authority["instruction"],
                deterministic_seed=0,
                request_id=f"ofg-base-screen-preflight-{index}",
            )
            probes.append(metadata)
        checks.update(
            {
                "health_three": all(row.get("status") in {"ok", "healthy"} for row in health),
                "identity_three_exact": len({json.dumps(row, sort_keys=True) for row in identities}) == 1,
                "fixed_probe_three_exact": all(
                    row["raw_action_hash"] == authority["raw_action_hash"]
                    and row["postprocessed_action_hash"] == authority["postprocessed_action_hash"]
                    and row["environment_action_hash"] == authority["environment_action_hash"]
                    for row in probes
                ),
            }
        )
    atomic_json(
        T0,
        {
            "schema_version": "c3g_ofg_r1_base_screen_t0_v1",
            "status": "OFG_BASE_SCREEN_EXECUTION_READY" if all(checks.values()) else "OFG_BASE_SCREEN_PREFLIGHT_BLOCKED",
            "checks": checks,
            "service_health": health,
            "service_identity": identities[0] if identities else None,
            "fixed_probe": probes,
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": len(probes),
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "automatic_retry": False,
        },
    )
    if not all(checks.values()):
        raise SystemExit(f"OFG_BASE_SCREEN_PREFLIGHT_BLOCKED:{checks}")
    task_by_id = {row["registry_id"]: row for row in registry["tasks"]}
    order_by_id = {key: [] for key in task_by_id}
    for row in rows(ORDER):
        order_by_id[row["registry_id"]].append(row)
    return client, protocol, task_by_id, order_by_id, identities[0]


def execute_base_repeat(
    *, client: ExternalPolicyServiceClient, adapter: PositionTaskTransplantAdapter, task: dict,
    coordinate: dict, repeat: int, directory: Path,
) -> dict:
    actions, states, providers = [], [], []
    success = bool(adapter.env.check_success())
    terminal_reason = "SUCCESS_AT_PARENT" if success else None
    decision = 0
    while terminal_reason is None and int(adapter.env.env.timestep) < int(adapter.env.env.horizon):
        observation = stable_observation_bytes(adapter.current_observation())
        _, _, environment, metadata = client.infer(
            observation_bytes=observation,
            instruction=adapter.task_instruction,
            deterministic_seed=0,
            request_id=f"ofg:{task['registry_id']}:episode-{coordinate['episode_index']}:repeat-{repeat}:decision-{decision}",
        )
        providers.append(metadata)
        for action in environment[:10]:
            action = np.asarray(action, dtype=np.float64)
            _, _, done, info = adapter.env.step(action.astype(np.float32))
            actions.append(action.copy())
            states.append(np.asarray(adapter.env.get_sim_state(), dtype=np.float64).copy())
            success = bool(adapter.env.check_success() or info.get("is_success", False))
            if success or done or int(adapter.env.env.timestep) >= int(adapter.env.env.horizon):
                terminal_reason = "SUCCESS" if success else "TIME_LIMIT_OR_ENV_DONE"
                break
        decision += 1
    if terminal_reason is None:
        terminal_reason = "TIME_LIMIT"
    action_array = np.stack(actions) if actions else np.empty((0, 7), dtype=np.float64)
    state_array = np.stack(states) if states else np.empty((0, 0), dtype=np.float64)
    atomic_npz(directory / f"base_repeat_{repeat}_trajectory.npz", {"actions": action_array, "states": state_array})
    atomic_json(directory / f"base_repeat_{repeat}_provider_rows.json", providers)
    summary = {
        "repeat_id": repeat,
        "terminal_success": success,
        "terminal_reason": terminal_reason,
        "environment_steps": len(actions),
        "provider_requests": len(providers),
        "action_sequence_sha256": ahash(action_array),
        "state_trajectory_sha256": ahash(state_array),
        "trajectory_file_sha256": sha256_file(directory / f"base_repeat_{repeat}_trajectory.npz"),
        "provider_rows_file_sha256": sha256_file(directory / f"base_repeat_{repeat}_provider_rows.json"),
        "action_rejection": False,
        "infrastructure_failure": False,
        "post_terminal_env_step": 0,
        "post_terminal_provider_request": 0,
    }
    atomic_json(directory / f"base_repeat_{repeat}_summary.json", summary)
    return summary


def screen_coordinate(client: ExternalPolicyServiceClient, task: dict, coordinate: dict, service_identity: dict) -> dict:
    parent_id = f"{task['registry_id']}-E{int(coordinate['episode_index']):02d}"
    final = PARENTS / parent_id
    temporary = final.with_name(final.name + ".tmp")
    if final.exists() or temporary.exists():
        raise RuntimeError(f"screen parent path not fresh: {parent_id}")
    temporary.mkdir(parents=True)
    adapter = adapter_for(task, coordinate)
    try:
        adapter.reset()
        snapshot = adapter.save_state()
        parent_observation = stable_observation_bytes(adapter.current_observation())
        closure_path = temporary / "parent_closure.npz"
        atomic_npz(closure_path, {key: np.asarray(value) for key, value in snapshot.closure.payload.items()})
        (temporary / "parent_observation.bin").write_bytes(parent_observation)
        initial_terminal = bool(adapter.env.check_success())
        repeats = []
        for repeat in range(2):
            adapter.restore_state(snapshot)
            repeats.append(
                execute_base_repeat(
                    client=client,
                    adapter=adapter,
                    task=task,
                    coordinate=coordinate,
                    repeat=repeat,
                    directory=temporary,
                )
            )
        successes = sum(row["terminal_success"] for row in repeats)
        classification = "STABLE_SUCCESS" if successes == 2 else "STABLE_FAILURE" if successes == 0 else "UNSTABLE"
        item = {
            "schema_version": "c3g_ofg_r1_base_screen_parent_v1",
            "status": "COMPLETE",
            "parent_id": parent_id,
            "registry_id": task["registry_id"],
            "suite": task["suite"],
            "suite_task_index": task["suite_task_index"],
            "task_name": task["task_name"],
            "target_object": task["target_object"],
            "episode_index": coordinate["episode_index"],
            "environment_seed": coordinate["environment_seed"],
            "screen_order_index": coordinate["screen_order_index"],
            "order_sha256": coordinate["order_sha256"],
            "task_instruction": adapter.task_instruction,
            "task_environment_identity": adapter.environment_identity,
            "service_identity": service_identity,
            "parent_closure_sha256": snapshot.state_hash,
            "parent_closure_file": str((final / "parent_closure.npz").relative_to(ROOT)),
            "parent_closure_file_sha256": sha256_file(closure_path),
            "parent_observation_sha256": hashlib.sha256(parent_observation).hexdigest(),
            "parent_observation_file": str((final / "parent_observation.bin").relative_to(ROOT)),
            "initial_terminal": initial_terminal,
            "remaining_horizon": int(adapter.env.env.horizon) - int(snapshot.timestep),
            "base_repeats": repeats,
            "base_success_count": successes,
            "base_classification": classification,
            "base_outcome_stable": classification != "UNSTABLE",
            "base_action_stable": repeats[0]["action_sequence_sha256"] == repeats[1]["action_sequence_sha256"],
            "action_rejection": any(row["action_rejection"] for row in repeats),
            "candidate_execution": 0,
            "candidate_outcome_read": 0,
            "automatic_retry": False,
        }
        item["record_sha256"] = sha256_json(item)
        atomic_json(temporary / "parent_screen_record.json", item)
        atomic_json(
            temporary / "manifest.json",
            {"status": "COMPLETE", "parent_id": parent_id, "files_sha256": {p.name: sha256_file(p) for p in sorted(temporary.iterdir()) if p.is_file()}},
        )
        final.parent.mkdir(parents=True, exist_ok=True)
        temporary.replace(final)
        return item
    finally:
        adapter.close()


def main() -> int:
    client, protocol, tasks, order_by_id, service_identity = preflight()
    PARENTS.mkdir()
    completed: list[dict] = []
    task_results: dict[str, dict] = {}
    selected_ids: list[str] = []
    failed_primary_slots: list[str] = []
    reserve_index = 0

    def screen_task(registry_id: str) -> dict:
        task = tasks[registry_id]
        selected_failures, selected_successes, unstable = [], [], []
        for coordinate in order_by_id[registry_id]:
            item = screen_coordinate(client, task, coordinate, service_identity)
            completed.append(item)
            if item["base_classification"] == "STABLE_FAILURE" and len(selected_failures) < 6:
                selected_failures.append(item["parent_id"])
            elif item["base_classification"] == "STABLE_SUCCESS" and len(selected_successes) < 2:
                selected_successes.append(item["parent_id"])
            elif item["base_classification"] == "UNSTABLE":
                unstable.append(item["parent_id"])
            atomic_json(
                OUT / "progress.json",
                {
                    "completed_base_parents": len(completed),
                    "completed_base_branches": 2 * len(completed),
                    "active_task": registry_id,
                    "stable_failures": len(selected_failures),
                    "stable_successes": len(selected_successes),
                    "unstable": len(unstable),
                    "candidate_execution": 0,
                    "candidate_outcome_read": 0,
                    "automatic_retry": False,
                },
            )
            if len(selected_failures) == 6 and len(selected_successes) == 2:
                break
        result = {
            "registry_id": registry_id,
            "eligible": len(selected_failures) == 6 and len(selected_successes) == 2,
            "screened_parent_count": sum(row["registry_id"] == registry_id for row in completed),
            "base_branch_count": 2 * sum(row["registry_id"] == registry_id for row in completed),
            "selected_stable_failure_parents": selected_failures,
            "selected_stable_success_parents": selected_successes,
            "unstable_parents": unstable,
            "action_rejections": sum(row["action_rejection"] for row in completed if row["registry_id"] == registry_id),
        }
        task_results[registry_id] = result
        return result

    active_registry_id = None
    try:
        for primary in sorted((row for row in tasks.values() if row["role"] == "primary"), key=lambda row: row["rank"]):
            active_registry_id = primary["registry_id"]
            result = screen_task(active_registry_id)
            if result["eligible"]:
                selected_ids.append(active_registry_id)
            else:
                failed_primary_slots.append(active_registry_id)
        for failed in failed_primary_slots:
            replacement = None
            while reserve_index < 2 and replacement is None:
                active_registry_id = f"OFG-RESERVE-{reserve_index}"
                reserve_index += 1
                result = screen_task(active_registry_id)
                if result["eligible"]:
                    replacement = active_registry_id
            if replacement is None:
                break
            selected_ids.append(replacement)
    except Exception as exc:
        atomic_json(
            FAILURE,
            {
                "schema_version": "c3g_ofg_r1_base_screen_failure_v1",
                "status": "OFG_BASE_SCREEN_INFRASTRUCTURE_HARD_STOP",
                "active_task": active_registry_id,
                "completed_base_parents": len(completed),
                "completed_base_branches": 2 * len(completed),
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "incomplete_coordinate_excluded": True,
                "candidate_execution": 0,
                "candidate_outcome_read": 0,
                "automatic_retry": False,
            },
        )
        raise

    selected_tasks = [tasks[key] for key in selected_ids]
    coverage = {
        "task_count": len(selected_tasks),
        "suites": sorted({row["suite"] for row in selected_tasks}),
        "target_object_types": sorted({row["target_object_type"] for row in selected_tasks}),
        "target_relations": sorted({row["target_relation"] for row in selected_tasks}),
    }
    support_pass = (
        len(selected_tasks) == 4
        and len(coverage["suites"]) >= 2
        and len(coverage["target_object_types"]) >= 3
        and len(coverage["target_relations"]) >= 2
        and all(task_results[key]["action_rejections"] == 0 for key in selected_ids)
    )
    selection = {
        "schema_version": "c3g_ofg_r1_task_selection_report_v1",
        "status": "OFG_BASE_SCREEN_PASS_FOUR_TASKS_T2_AUTHORIZED" if support_pass else "OFG_TASK_SUPPORT_BLOCKER_T2_NOT_AUTHORIZED",
        "selected_task_ids": selected_ids,
        "failed_primary_task_ids": failed_primary_slots,
        "task_results": task_results,
        "selected_coverage": coverage,
        "selection_uses_candidate_outcome": False,
        "candidate_execution": 0,
        "candidate_outcome_read": 0,
        "automatic_retry": False,
    }
    selection["report_sha256"] = sha256_json(selection)
    atomic_json(SELECTION, selection)
    completion = {
        "schema_version": "c3g_ofg_r1_base_screen_completion_v1",
        "status": "OFG_BASE_SCREEN_COMPLETE_PENDING_INDEPENDENT_VALIDATION",
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "screened_parent_count": len(completed),
        "base_branch_count": 2 * len(completed),
        "selected_task_count": len(selected_ids),
        "selected_parent_count": sum(
            len(task_results[key]["selected_stable_failure_parents"]) + len(task_results[key]["selected_stable_success_parents"])
            for key in selected_ids
        ),
        "unstable_parent_count": sum(len(row["unstable_parents"]) for row in task_results.values()),
        "action_rejections": sum(row["action_rejections"] for row in task_results.values()),
        "simulator_resets": len(completed),
        "env_steps": sum(repeat["environment_steps"] for row in completed for repeat in row["base_repeats"]),
        "provider_requests": 3 + sum(repeat["provider_requests"] for row in completed for repeat in row["base_repeats"]),
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "formal_branches": 0,
        "automatic_retry": False,
        "task_selection_report_sha256": sha256_file(SELECTION),
    }
    completion["completion_sha256"] = sha256_json(completion)
    atomic_json(COMPLETION, completion)
    print(json.dumps({"selection_status": selection["status"], "completion": completion}, sort_keys=True))
    return 0 if support_pass else 2


if __name__ == "__main__":
    raise SystemExit(main())
