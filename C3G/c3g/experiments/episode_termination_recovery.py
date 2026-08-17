"""Evidence lock and diagnostic helpers for F2-R1 termination recovery."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.position_policy_contract import validate_policy_response
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
)
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f2_r1_termination_recovery_v1"
ARCHIVE_LABELS = (
    "FAILED_RUN_ARCHIVE",
    "SCREEN_INCOMPLETE",
    "NOT_FOR_TASK_SELECTION",
    "NOT_FOR_PAPER_RESULT",
)
DIAGNOSTIC_LABELS = (
    "DIAGNOSTIC_ONLY",
    "NOT_FOR_TASK_SELECTION",
    "NOT_FOR_PAPER",
)
ROOT_CAUSE_CLASSES = (
    "TIME_LIMIT_TERMINATION_NOT_HANDLED",
    "ENV_TERMINATED_FAILURE_NOT_HANDLED",
    "TRUNCATION_NOT_HANDLED",
    "SUCCESS_AND_TERMINATION_ORDERING_BUG",
    "ENV_WRAPPER_TERMINATION_STATE_BUG",
    "RUNNER_STEP_ACCOUNTING_BUG",
    "UNRESOLVED",
)


class TerminationRecoveryError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise TerminationRecoveryError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TerminationRecoveryError(f"JSON object required: {path}")
    return value


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(
        path,
        (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


def validate_recovery_config(config: Mapping[str, Any]) -> None:
    expected = {
        "schema_version": SCHEMA,
        "device": "cpu",
        "collector_git_commit": "62988fd9d3307d5b6f848f281dc9d3517829bb7b",
        "expected_completed_episode_bundles": 6,
        "expected_completed_suite": "libero_spatial_swap",
        "expected_completed_task_id": 0,
        "required_service_pid": 656874,
        "archive_labels": list(ARCHIVE_LABELS),
        "diagnostic_episode": {
            "suite": "libero_spatial_swap",
            "suite_index": 0,
            "task_id": 1,
            "episode_index": 0,
            "environment_seed": 20260815,
            "execution_prefix": 10,
            "max_steps": 400,
            "policy_seed": 0,
            "candidate": False,
            "critic": False,
        },
    }
    mismatches = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise TerminationRecoveryError(f"F2-R1 frozen config mismatch: {mismatches}")


def verify_episode_bundle(path: Path) -> dict[str, Any]:
    manifest_path = path / "EPISODE_MANIFEST.json"
    manifest = _json(manifest_path)
    if manifest.get("bundle_complete") is not True:
        raise TerminationRecoveryError(f"incomplete episode bundle: {path.name}")
    file_rows = []
    for relative, expected in sorted(manifest.get("files_sha256", {}).items()):
        item = path / relative
        actual = sha256_file(item)
        if actual != expected:
            raise TerminationRecoveryError(f"episode file hash drift: {item}")
        file_rows.append(
            {"relative_path": relative, "sha256": actual, "size_bytes": item.stat().st_size}
        )
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise TerminationRecoveryError(f"episode manifest hash drift: {path.name}")
    summary = _json(path / "episode_summary.json")
    return {
        "directory": path.name,
        "suite": manifest.get("suite"),
        "task_id": manifest.get("task_id"),
        "episode_index": manifest.get("episode_index"),
        "terminal_success": summary.get("terminal_success"),
        "step_count": summary.get("step_count"),
        "provider_request_count": summary.get("provider_request_count"),
        "manifest_sha256": manifest.get("manifest_sha256"),
        "manifest_file_sha256": sha256_file(manifest_path),
        "files": file_rows,
    }


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5.0) as response:
        if response.status != 200:
            raise TerminationRecoveryError(f"service returned HTTP {response.status}: {url}")
        return response.read()


def lock_failure_evidence(
    *, repo_root: Path | str, config_path: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    config_path = Path(config_path).resolve()
    config = _json(config_path)
    validate_recovery_config(config)

    output = root / config["evidence_output_dir"]
    work = output.with_name(f".{output.name}.work")
    failed_work = root / config["failed_work_dir"]
    marker = failed_work / config["archive_marker_name"]
    root_report = root / config["root_report"]
    if output.exists() or work.exists() or marker.exists() or root_report.exists():
        raise TerminationRecoveryError("F2-R1 evidence output already exists")

    checked_files = {}
    for path_key, hash_key in (
        ("failure_report", "failure_report_sha256"),
        ("execution_log", "execution_log_sha256"),
        ("f2_t4_config", "f2_t4_config_sha256"),
        ("f2_t4_protocol", "f2_t4_protocol_sha256"),
    ):
        path = root / config[path_key]
        actual = sha256_file(path)
        if actual != config[hash_key]:
            raise TerminationRecoveryError(f"locked evidence drift: {path_key}")
        checked_files[path_key] = {
            "path": str(path.relative_to(root)),
            "sha256": actual,
            "size_bytes": path.stat().st_size,
        }

    for snapshot_name, source_key in (
        ("config.snapshot.json", "f2_t4_config"),
        ("protocol.snapshot.json", "f2_t4_protocol"),
    ):
        if _json(failed_work / snapshot_name) != _json(root / config[source_key]):
            raise TerminationRecoveryError(f"failed-run snapshot drift: {snapshot_name}")

    episode_root = failed_work / "episodes"
    episode_dirs = sorted(path for path in episode_root.iterdir() if path.is_dir())
    if any(path.name.startswith(".") for path in episode_dirs):
        raise TerminationRecoveryError("temporary episode directory found in failed archive")
    if len(episode_dirs) != int(config["expected_completed_episode_bundles"]):
        raise TerminationRecoveryError("failed archive episode count drift")
    episodes = [verify_episode_bundle(path) for path in episode_dirs]
    if any(
        row["suite"] != config["expected_completed_suite"]
        or int(row["task_id"]) != int(config["expected_completed_task_id"])
        for row in episodes
    ):
        raise TerminationRecoveryError("failed archive contains unexpected task data")

    commit = config["collector_git_commit"]
    subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=root,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    service = _json(root / config["service_config"])
    health_raw = _http_bytes(service["base_url"].rstrip("/") + service["health_path"])
    identity_raw = _http_bytes(service["base_url"].rstrip("/") + service["identity_path"])
    health = json.loads(health_raw)
    identity = json.loads(identity_raw)
    if int(health.get("pid", -1)) != int(config["required_service_pid"]):
        raise TerminationRecoveryError("live service PID drift")
    if health.get("status") != "healthy" or health.get("policy_loaded") is not True:
        raise TerminationRecoveryError("live service is not healthy")
    identity_sha256 = hashlib.sha256(identity_raw).hexdigest()
    if identity_sha256 != config["required_service_identity_sha256"]:
        raise TerminationRecoveryError("live service identity drift")

    created = datetime.now(timezone.utc).isoformat()
    work.mkdir(parents=True)
    _atomic_bytes(work / "service_health.raw.json", health_raw)
    _atomic_bytes(work / "service_identity.raw.json", identity_raw)
    _atomic_json(work / "episode_inventory.json", episodes)
    report = {
        "schema_version": SCHEMA,
        "status": "F2_R1_FAILURE_EVIDENCE_LOCK_PASS",
        "created_at_utc": created,
        "labels": list(ARCHIVE_LABELS),
        "failed_run_dir": config["failed_work_dir"],
        "collector_git_commit": commit,
        "checked_files": checked_files,
        "completed_episode_bundle_count": len(episodes),
        "completed_episode_manifests_exact": len(episodes),
        "completed_steps": sum(int(row["step_count"]) for row in episodes),
        "completed_provider_requests": sum(
            int(row["provider_request_count"]) for row in episodes
        ),
        "completed_successes": sum(bool(row["terminal_success"]) for row in episodes),
        "episode_inventory_sha256": sha256_json(episodes),
        "service_health": health,
        "service_health_raw_sha256": hashlib.sha256(health_raw).hexdigest(),
        "service_identity": identity,
        "service_identity_raw_sha256": identity_sha256,
        "termination_root_cause": "PENDING",
        "formal_screen_restart": "NOT_RUN",
        "task_selection_authorized": False,
        "paper_result_authorized": False,
        "candidate_generation_used": False,
        "selector_or_critic_trained": False,
        "service_started_or_restarted_by_collector": False,
    }
    _atomic_json(work / "F2_R1_T0_EVIDENCE_LOCK.json", report)
    files = {
        str(path.relative_to(work)): sha256_file(path)
        for path in sorted(work.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": SCHEMA,
        "status": report["status"],
        "labels": list(ARCHIVE_LABELS),
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(work / "F2_R1_T0_MANIFEST.json", manifest)
    work.replace(output)
    _atomic_json(root_report, report)
    _atomic_json(
        marker,
        {
            "schema_version": SCHEMA,
            "status": "FAILED_RUN_ARCHIVE",
            "labels": list(ARCHIVE_LABELS),
            "evidence_lock": str(output.relative_to(root)),
            "evidence_lock_manifest_sha256": manifest["manifest_sha256"],
            "original_episode_contents_modified": False,
            "task_selection_authorized": False,
            "paper_result_authorized": False,
        },
    )
    return report


def parse_environment_step_result(result: Sequence[Any]) -> dict[str, Any]:
    """Parse the real legacy 4-tuple or a Gymnasium 5-tuple without conflation."""

    if len(result) == 4:
        observation, reward, returned_done, info = result
        if not isinstance(info, Mapping):
            raise TerminationRecoveryError("4-tuple env.step info must be a mapping")
        explicit_truncated = bool(
            info.get("TimeLimit.truncated", False)
            or info.get("truncated", False)
            or info.get("time_limit_reached", False)
        )
        return {
            "api_arity": 4,
            "observation": observation,
            "reward": float(reward),
            "returned_done": bool(returned_done),
            "returned_terminated": bool(returned_done) and not explicit_truncated,
            "returned_truncated": explicit_truncated,
            "info": dict(info),
        }
    if len(result) == 5:
        observation, reward, terminated, truncated, info = result
        if not isinstance(info, Mapping):
            raise TerminationRecoveryError("5-tuple env.step info must be a mapping")
        return {
            "api_arity": 5,
            "observation": observation,
            "reward": float(reward),
            "returned_done": bool(terminated or truncated),
            "returned_terminated": bool(terminated),
            "returned_truncated": bool(truncated),
            "info": dict(info),
        }
    raise TerminationRecoveryError(f"unsupported env.step return arity: {len(result)}")


def _runtime_episode_state(adapter: PositionTaskTransplantAdapter) -> dict[str, Any]:
    wrapper = adapter.env
    inner = wrapper.env
    return {
        "environment_step": int(inner.timestep),
        "environment_horizon": int(inner.horizon),
        "internal_done": bool(inner.done),
    }


def _compact_step(row: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    keys = (
        "decision_index",
        "prefix_action_index",
        "action_hash",
        "environment_step_before",
        "environment_step_after",
        "wrapper_elapsed_steps_before",
        "wrapper_elapsed_steps_after",
        "returned_done",
        "returned_terminated",
        "returned_truncated",
        "task_success_after",
        "internal_done_before",
        "internal_done_after",
        "environment_horizon",
        "observation_hash_before",
        "observation_hash_after",
        "state_closure_hash_before",
        "state_closure_hash_after",
        "exception_type",
        "exception_message",
    )
    return {key: row.get(key) for key in keys if key in row}


def run_exact_termination_replay(
    *,
    repo_root: Path | str,
    config_path: Path | str,
    protocol_path: Path | str,
) -> dict[str, Any]:
    """Replay only Position task1/episode0 and journal the first illegal step."""

    root = Path(repo_root).resolve()
    config_path = Path(config_path).resolve()
    protocol_path = Path(protocol_path).resolve()
    config = _json(config_path)
    protocol = _json(protocol_path)
    validate_recovery_config(config)
    if protocol.get("status") != "F2_R1_T1_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise TerminationRecoveryError("R1-T1 protocol is not locked")
    if protocol.get("config_sha256") != sha256_file(config_path):
        raise TerminationRecoveryError("R1-T1 config hash drift")
    for relative, expected in protocol.get("source_sha256", {}).items():
        if sha256_file(root / relative) != expected:
            raise TerminationRecoveryError(f"R1-T1 source drift: {relative}")
    if subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=root, text=True
    ).strip():
        raise TerminationRecoveryError("R1-T1 requires a clean committed protocol")

    evidence_lock = _json(root / config["root_report"])
    if evidence_lock.get("status") != "F2_R1_FAILURE_EVIDENCE_LOCK_PASS":
        raise TerminationRecoveryError("R1-T0 evidence lock is not PASS")
    marker = _json(
        root / config["failed_work_dir"] / config["archive_marker_name"]
    )
    if marker.get("task_selection_authorized") is not False:
        raise TerminationRecoveryError("failed archive selection guard drift")

    diagnostic = config["diagnostic_episode"]
    output = root / "outputs/f2_r1_episode_termination/exact_replay"
    work = output.with_name(f".{output.name}.work")
    root_report = root / "F2_R1_EXACT_TERMINATION_REPLAY.json"
    if output.exists() or work.exists() or root_report.exists():
        raise TerminationRecoveryError("R1-T1 diagnostic output already exists")
    work.mkdir(parents=True)
    _atomic_json(work / "config.snapshot.json", config)
    _atomic_json(work / "protocol.snapshot.json", protocol)

    base = _json(root / config["f2_t4_config"])
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(_json(root / config["service_config"]))
    )
    identity = client.identity()
    identity_dict = identity.to_dict()
    identity_sha256 = sha256_json(identity_dict)
    if identity_sha256 != config["required_service_identity_sha256"]:
        raise TerminationRecoveryError("R1-T1 live service identity drift")

    adapter = PositionTaskTransplantAdapter(
        PositionTaskTransplantConfig(
            suite=diagnostic["suite"],
            task_id=int(diagnostic["task_id"]),
            episode_index=int(diagnostic["episode_index"]),
            seed=int(diagnostic["environment_seed"]),
            code_root=Path(base["code_root"]),
            data_root=Path(base["data_root"]),
            identity_path=root / base["benchmark_identity_path"],
            canonical_runtime_root=Path(base["canonical_runtime_root"]),
            observation_size=int(base["observation_size"]),
            settle_steps=int(base["settle_steps"]),
            renderer_offsamples=int(base["renderer_offsamples"]),
            control_mode=base["control_mode"],
            max_episode_steps=int(base["max_episode_steps"]),
        )
    )
    action_rows: list[dict[str, Any]] = []
    policy_rows: list[dict[str, Any]] = []
    wrapper_elapsed = 0
    decision_index = 0
    previous_returned_terminated = False
    previous_returned_truncated = False
    previous_success = False
    last_legal: dict[str, Any] | None = None
    illegal: dict[str, Any] | None = None
    terminal_event_row: dict[str, Any] | None = None
    new_chunk_after_internal_terminal = False
    try:
        adapter.reset()
        reset_state = _runtime_episode_state(adapter)
        while wrapper_elapsed < int(diagnostic["max_steps"]):
            if reset_state["internal_done"] if decision_index == 0 else bool(
                last_legal and last_legal.get("internal_done_after")
            ):
                new_chunk_after_internal_terminal = True
            observation_bytes = stable_observation_bytes(adapter.current_observation())
            observation_hash = hashlib.sha256(observation_bytes).hexdigest()
            request_id = f"f2-r1-t1:task-1:episode-0:decision-{decision_index}"
            raw, post, environment, metadata = client.infer(
                observation_bytes=observation_bytes,
                instruction=adapter.task_instruction,
                deterministic_seed=int(diagnostic["policy_seed"]),
                request_id=request_id,
                request_context={
                    "suite": diagnostic["suite"],
                    "task_id": int(diagnostic["task_id"]),
                    "episode_index": int(diagnostic["episode_index"]),
                    "decision_index": decision_index,
                    "environment_step": wrapper_elapsed,
                    "diagnostic_only": True,
                },
            )
            contract = validate_policy_response(
                raw=raw,
                postprocessed=post,
                environment=environment,
                metadata=metadata,
                expected_identity=identity_dict,
                observation_hash=observation_hash,
            )
            policy_rows.append(
                {
                    "decision_index": decision_index,
                    "request_id": request_id,
                    "request_sha256": metadata["request_sha256"],
                    "observation_hash": observation_hash,
                    "raw_action_hash": metadata["raw_action_hash"],
                    "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                    "environment_action_hash": metadata["environment_action_hash"],
                    "pose_clipped_component_count": contract[
                        "pose_clipped_component_count"
                    ],
                    "requested_after_internal_terminal": bool(
                        new_chunk_after_internal_terminal
                    ),
                }
            )
            prefix = min(
                int(diagnostic["execution_prefix"]),
                int(diagnostic["max_steps"]) - wrapper_elapsed,
            )
            stop = False
            for prefix_index, action in enumerate(
                np.asarray(environment[:prefix], dtype=np.float32)
            ):
                runtime_before = _runtime_episode_state(adapter)
                before_observation = stable_observation_bytes(
                    adapter.current_observation()
                )
                row: dict[str, Any] = {
                    "decision_index": decision_index,
                    "prefix_action_index": prefix_index,
                    "action_hash": action_array_hash(action.reshape(1, 7)),
                    "environment_step_before": runtime_before["environment_step"],
                    "environment_horizon": runtime_before["environment_horizon"],
                    "wrapper_elapsed_steps_before": wrapper_elapsed,
                    "previous_returned_terminated": previous_returned_terminated,
                    "previous_returned_truncated": previous_returned_truncated,
                    "previous_task_success": previous_success,
                    "internal_done_before": runtime_before["internal_done"],
                    "state_closure_hash_before": adapter.state_closure_hash(),
                    "observation_hash_before": hashlib.sha256(
                        before_observation
                    ).hexdigest(),
                }
                try:
                    raw_result = adapter.env.step(action)
                except Exception as exc:
                    row.update(
                        {
                            "step_returned": False,
                            "exception_type": type(exc).__name__,
                            "exception_message": str(exc),
                            "environment_step_after": _runtime_episode_state(adapter)[
                                "environment_step"
                            ],
                            "wrapper_elapsed_steps_after": wrapper_elapsed,
                        }
                    )
                    action_rows.append(row)
                    illegal = row
                    stop = True
                    break
                parsed = parse_environment_step_result(raw_result)
                adapter._last_observation = parsed["observation"]
                wrapper_elapsed += 1
                runtime_after = _runtime_episode_state(adapter)
                success = bool(adapter.get_terminal_success())
                after_observation = stable_observation_bytes(
                    adapter.current_observation()
                )
                info = parsed["info"]
                row.update(
                    {
                        "step_returned": True,
                        "api_arity": parsed["api_arity"],
                        "returned_done": parsed["returned_done"],
                        "returned_terminated": parsed["returned_terminated"],
                        "returned_truncated": parsed["returned_truncated"],
                        "task_success_after": success,
                        "environment_step_after": runtime_after["environment_step"],
                        "wrapper_elapsed_steps_after": wrapper_elapsed,
                        "info_keys": sorted(str(key) for key in info.keys()),
                        "info_is_success": bool(info.get("is_success", False)),
                        "internal_done_after": runtime_after["internal_done"],
                        "max_steps_reached_after": wrapper_elapsed
                        >= int(diagnostic["max_steps"]),
                        "environment_horizon_reached_after": runtime_after[
                            "environment_step"
                        ]
                        >= runtime_after["environment_horizon"],
                        "state_closure_hash_after": adapter.state_closure_hash(),
                        "observation_hash_after": hashlib.sha256(
                            after_observation
                        ).hexdigest(),
                    }
                )
                action_rows.append(row)
                last_legal = row
                previous_returned_terminated = bool(parsed["returned_terminated"])
                previous_returned_truncated = bool(parsed["returned_truncated"])
                previous_success = success
                original_runner_done = bool(
                    parsed["returned_done"]
                    or success
                    or info.get("is_success", False)
                )
                if (
                    runtime_after["internal_done"]
                    or parsed["returned_terminated"]
                    or parsed["returned_truncated"]
                    or success
                ):
                    terminal_event_row = row
                if original_runner_done:
                    stop = True
                    break
            decision_index += 1
            if stop:
                break
    finally:
        adapter.close()

    reproduced = bool(
        illegal
        and illegal.get("exception_type") == "ValueError"
        and illegal.get("exception_message") == "executing action in terminated episode"
    )
    status = (
        "F2_R1_EXACT_TERMINATION_REPLAY_REPRODUCED"
        if reproduced
        else "F2_R1_EXACT_TERMINATION_REPLAY_NOT_REPRODUCED"
    )
    report = {
        "schema_version": SCHEMA,
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "labels": list(DIAGNOSTIC_LABELS),
        "suite": diagnostic["suite"],
        "task_id": int(diagnostic["task_id"]),
        "episode_index": int(diagnostic["episode_index"]),
        "environment_seed": int(diagnostic["environment_seed"]),
        "execution_prefix": int(diagnostic["execution_prefix"]),
        "max_steps": int(diagnostic["max_steps"]),
        "policy_seed": int(diagnostic["policy_seed"]),
        "provider_request_count": len(policy_rows),
        "legal_environment_action_count": sum(
            bool(row.get("step_returned")) for row in action_rows
        ),
        "attempted_environment_action_count": len(action_rows),
        "last_legal_env_step": _compact_step(last_legal),
        "first_attempted_post_terminal_env_step": _compact_step(illegal),
        "first_terminal_evidence": _compact_step(terminal_event_row),
        "termination_step": (
            terminal_event_row.get("environment_step_after")
            if terminal_event_row
            else None
        ),
        "termination_source_evidence": (
            "UNDERLYING_ROBOSUITE_INTERNAL_DONE_AT_HORIZON"
            if terminal_event_row
            and terminal_event_row.get("internal_done_after")
            and terminal_event_row.get("environment_horizon_reached_after")
            else None
        ),
        "task_success_at_termination": (
            terminal_event_row.get("task_success_after") if terminal_event_row else None
        ),
        "returned_terminated_at_termination": (
            terminal_event_row.get("returned_terminated") if terminal_event_row else None
        ),
        "returned_truncated_at_termination": (
            terminal_event_row.get("returned_truncated") if terminal_event_row else None
        ),
        "internal_done_at_termination": (
            terminal_event_row.get("internal_done_after") if terminal_event_row else None
        ),
        "runner_max_steps_reached_at_termination": (
            terminal_event_row.get("max_steps_reached_after")
            if terminal_event_row
            else None
        ),
        "environment_horizon_reached_at_termination": (
            terminal_event_row.get("environment_horizon_reached_after")
            if terminal_event_row
            else None
        ),
        "new_policy_chunk_requested_after_internal_terminal": bool(
            new_chunk_after_internal_terminal
        ),
        "original_runner_checks_success_after_step": True,
        "original_runner_checks_returned_done_after_step": True,
        "original_runner_checks_separate_truncated": False,
        "post_terminal_exception_reproduced_once": reproduced,
        "task_selection_authorized": False,
        "paper_result_authorized": False,
        "candidate_generation_used": False,
        "selector_or_critic_trained": False,
        "service_started_or_restarted_by_collector": False,
        "service_identity_sha256": identity_sha256,
    }
    _atomic_bytes(
        work / "environment_action_rows.jsonl",
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in action_rows).encode(
            "utf-8"
        ),
    )
    _atomic_bytes(
        work / "policy_request_rows.jsonl",
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in policy_rows).encode(
            "utf-8"
        ),
    )
    _atomic_json(work / "F2_R1_T1_EXACT_REPLAY.json", report)
    files = {
        str(path.relative_to(work)): sha256_file(path)
        for path in sorted(work.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": SCHEMA,
        "status": status,
        "labels": list(DIAGNOSTIC_LABELS),
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(work / "F2_R1_T1_MANIFEST.json", manifest)
    work.replace(output)
    _atomic_json(root_report, report)
    return report


def classify_termination_root_cause(replay: Mapping[str, Any]) -> str:
    """Return the single primary F2-R1 classification or fail closed."""

    last = replay.get("last_legal_env_step") or {}
    illegal = replay.get("first_attempted_post_terminal_env_step") or {}
    time_limit_signature = bool(
        replay.get("status") == "F2_R1_EXACT_TERMINATION_REPLAY_REPRODUCED"
        and replay.get("termination_source_evidence")
        == "UNDERLYING_ROBOSUITE_INTERNAL_DONE_AT_HORIZON"
        and replay.get("environment_horizon_reached_at_termination") is True
        and replay.get("runner_max_steps_reached_at_termination") is False
        and replay.get("task_success_at_termination") is False
        and replay.get("returned_terminated_at_termination") is False
        and replay.get("returned_truncated_at_termination") is False
        and replay.get("internal_done_at_termination") is True
        and last.get("environment_step_before") == 399
        and last.get("environment_step_after") == 400
        and last.get("environment_horizon") == 400
        and illegal.get("internal_done_before") is True
        and illegal.get("environment_step_before") == 400
        and illegal.get("exception_type") == "ValueError"
        and illegal.get("exception_message")
        == "executing action in terminated episode"
        and replay.get("new_policy_chunk_requested_after_internal_terminal") is True
    )
    return "TIME_LIMIT_TERMINATION_NOT_HANDLED" if time_limit_signature else "UNRESOLVED"


def write_root_cause_report(
    *, repo_root: Path | str, protocol_path: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    protocol = _json(protocol_path)
    if protocol.get("status") != "F2_R1_T2_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise TerminationRecoveryError("R1-T2 protocol is not locked")
    for relative, expected in protocol.get("source_sha256", {}).items():
        if sha256_file(root / relative) != expected:
            raise TerminationRecoveryError(f"R1-T2 source drift: {relative}")
    replay_path = root / "F2_R1_EXACT_TERMINATION_REPLAY.json"
    if sha256_file(replay_path) != protocol.get("exact_replay_report_sha256"):
        raise TerminationRecoveryError("R1-T2 replay evidence drift")
    replay = _json(replay_path)
    classification = classify_termination_root_cause(replay)
    if classification == "UNRESOLVED":
        raise TerminationRecoveryError("R1-T2 root cause remains UNRESOLVED")

    json_path = root / "outputs/f2_r1_episode_termination/root_cause.json"
    md_path = root / "F2_R1_EPISODE_TERMINATION_ROOT_CAUSE.md"
    manifest_path = (
        root
        / "outputs/f2_r1_episode_termination/F2_R1_T2_ROOT_CAUSE_MANIFEST.json"
    )
    if json_path.exists() or md_path.exists() or manifest_path.exists():
        raise TerminationRecoveryError("R1-T2 output already exists")
    report = {
        "schema_version": SCHEMA,
        "status": "F2_R1_TERMINATION_ROOT_CAUSE_UNIQUE",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "primary_classification": classification,
        "allowed_classifications": list(ROOT_CAUSE_CLASSES),
        "last_legal_step": replay["last_legal_env_step"],
        "first_terminal_flag_location": replay["first_terminal_evidence"],
        "first_attempted_post_terminal_step": replay[
            "first_attempted_post_terminal_env_step"
        ],
        "runner_success_check": {
            "timing": "after each env.step",
            "source": "c3g/sim/libero.py:258",
            "observed_value_at_time_limit": False,
        },
        "runner_termination_checks": {
            "returned_done": True,
            "task_success": True,
            "info_is_success": True,
            "separate_terminated": False,
            "separate_truncated": False,
            "underlying_internal_done": False,
            "source": "c3g/sim/libero.py:255-260",
        },
        "why_next_action_executed": (
            "robosuite set internal done at timestep 400, but LIBERO BDDL step "
            "replaced the returned horizon done with task success=false; the adapter "
            "therefore returned terminated=false"
        ),
        "unnecessary_new_policy_chunk_requested": True,
        "unnecessary_policy_decision_index": 39,
        "terminal_event_repeatability": {
            "original_f2_t4_failure": True,
            "exact_diagnostic_replay": True,
            "deterministic_three_repeat_acceptance": "NOT_RUN_R1_T5",
        },
        "rejected_classifications": {
            "ENV_TERMINATED_FAILURE_NOT_HANDLED": "event occurred exactly at horizon, not before it",
            "TRUNCATION_NOT_HANDLED": "4-tuple info contained no explicit truncation flag",
            "SUCCESS_AND_TERMINATION_ORDERING_BUG": "task success was false at the terminal step",
            "ENV_WRAPPER_TERMINATION_STATE_BUG": (
                "the legacy BDDL done overwrite is the loss mechanism, but the "
                "underlying state is internally consistent and the uniquely observed "
                "terminal source is the time limit"
            ),
            "RUNNER_STEP_ACCOUNTING_BUG": (
                "390 legal policy actions were counted exactly once; the ten reset "
                "settle steps explain environment timestep 400"
            ),
        },
        "root_cause_evidence": {
            "robosuite_horizon_rule": "robosuite/environments/base.py:428-431",
            "libero_done_overwrite": "libero/libero/envs/bddl_base_domain.py:808-811",
            "post_terminal_guard": "robosuite/environments/base.py:375-376",
            "exact_replay_report_sha256": sha256_file(replay_path),
            "action_journal_sha256": protocol["action_journal_sha256"],
            "policy_journal_sha256": protocol["policy_journal_sha256"],
        },
        "r1_t3_patch_authorized": True,
        "base_runner_modified": False,
        "candidate_generation_used": False,
        "selector_or_critic_trained": False,
        "task_selection_authorized": False,
        "paper_result_authorized": False,
    }
    _atomic_json(json_path, report)
    markdown = f"""# F2-R1 Episode Termination Root Cause

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED
- Version Label: f2_r1_t2_root_cause_v1

## Unique classification

`{classification}`

At the last legal action (decision 38, prefix index 9), the underlying robosuite
timestep changed from 399 to 400 and its internal `done` changed from false to
true. The environment horizon is 400. Task success remained false, the real
legacy 4-tuple returned `done=false`, no truncation key existed in `info`, and
the terminal observation and closure were saved.

Robosuite computes the horizon state in `robosuite/environments/base.py:428-431`.
The LIBERO BDDL layer then replaces that returned value with `_check_success()`
at `libero/libero/envs/bddl_base_domain.py:808-811`. Consequently the adapter's
post-step checks at `c3g/sim/libero.py:255-260` saw neither returned done nor
success and returned `terminated=false`.

The runner therefore requested an unnecessary new policy chunk for decision 39.
Its first action was attempted with environment timestep 400 and internal
`done=true`; robosuite's pre-step guard at `robosuite/environments/base.py:375-376`
raised `ValueError: executing action in terminated episode`. The illegal call was
recorded once and not retried.

## Required questions

- Last legal step: environment 399→400; runner elapsed 389→390.
- First terminal flag: underlying `internal_done=true` after that step.
- Success check: after every legal `env.step`; value was false.
- Terminated/truncated check: legacy returned done was checked; separate
  terminated/truncated and underlying internal done were not available to the adapter.
- Why another action ran: the horizon done was replaced by task success=false.
- Unnecessary policy request: yes, decision 39.
- Repeatability: the original F2-T4 exception and the single exact replay agree;
  three-repeat deterministic acceptance remains R1-T5 and is not claimed here.

## Classification exclusions

- Not `ENV_TERMINATED_FAILURE_NOT_HANDLED`: the event is exactly at horizon.
- Not `TRUNCATION_NOT_HANDLED`: the 4-tuple carried no explicit truncation flag.
- Not `SUCCESS_AND_TERMINATION_ORDERING_BUG`: success remained false.
- Not primary `ENV_WRAPPER_TERMINATION_STATE_BUG`: the wrapper overwrite is the
  signal-loss mechanism, while the uniquely established terminal source is time limit.
- Not `RUNNER_STEP_ACCOUNTING_BUG`: all 390 legal policy actions were counted once;
  reset settling accounts for the other ten environment timesteps.

R1-T3 is authorized to patch termination semantics. No Base runner code was
modified during R1-T2.
"""
    _atomic_bytes(md_path, markdown.encode("utf-8"))
    manifest = {
        "schema_version": SCHEMA,
        "status": report["status"],
        "primary_classification": classification,
        "files_sha256": {
            str(json_path.relative_to(root)): sha256_file(json_path),
            str(md_path.relative_to(root)): sha256_file(md_path),
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(manifest_path, manifest)
    return report
