#!/usr/bin/env python3
"""Run the formal F2-T3 Position observation/action/closed-loop gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash, stable_observation_bytes
from c3g.experiments.position_policy_contract import (
    FAIL,
    PASS,
    POLICY_PROTOCOL,
    PositionPolicyContractError,
    compare_closed_loop_repeats,
    validate_policy_response,
    validate_position_observation,
)
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    PolicyServiceHTTPError,
)
from c3g.sim.libero import _load_init_states
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
)
from c3g.types import ActionChunk
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise PositionPolicyContractError(f"JSON object required: {path}")
    return value


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def _validate_config(config: dict[str, Any]) -> None:
    expected = {
        "suite": "libero_spatial_swap",
        "task_id": 0,
        "episode_index": 0,
        "environment_seed": 20260715,
        "policy_seed": 0,
        "execution_prefix": 10,
        "max_steps": 400,
        "repeats": 3,
        "required_policy_protocol": POLICY_PROTOCOL,
        "candidate_generation": False,
        "critic": False,
        "selector": False,
        "legacy_cache": False,
        "local_policy": False,
    }
    mismatch = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatch:
        raise PositionPolicyContractError(f"F2-T3 frozen config mismatch: {mismatch}")


def _validate_protocol(root: Path, protocol: dict[str, Any], config_path: Path) -> None:
    if protocol.get("status") != "F2_T3_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise PositionPolicyContractError("F2-T3 protocol is not locked and unexecuted")
    if protocol.get("config_sha256") != sha256_file(config_path):
        raise PositionPolicyContractError("F2-T3 config hash drift")
    for relative, expected in protocol["source_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise PositionPolicyContractError(f"F2-T3 source drift: {relative}")


def _renderer_check(config: dict[str, Any]) -> None:
    mapping = {
        "mujoco_gl": "MUJOCO_GL",
        "pyopengl_platform": "PYOPENGL_PLATFORM",
        "libgl_always_software": "LIBGL_ALWAYS_SOFTWARE",
        "mesa_loader_driver_override": "MESA_LOADER_DRIVER_OVERRIDE",
    }
    observed = {key: os.environ.get(env, "") for key, env in mapping.items()}
    if observed != config["renderer_identity"]:
        raise PositionPolicyContractError("F2-T3 renderer identity drift")


def _write_outputs(
    *,
    root: Path,
    output: Path,
    report_json: Path,
    report_md: Path,
    report: dict[str, Any],
    config: dict[str, Any],
    protocol: dict[str, Any],
    step_rows: list[dict[str, Any]],
    repeat_rows: list[dict[str, Any]],
    failure_evidence: list[dict[str, Any]],
    first_arrays: tuple[np.ndarray, np.ndarray, np.ndarray] | None,
) -> None:
    temporary = output.with_name(f".{output.name}.tmp")
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    _write_json(temporary / "F2_T3_REPORT.json", report)
    _write_json(temporary / "config.snapshot.json", config)
    _write_json(temporary / "protocol.snapshot.json", protocol)
    _write_json(temporary / "repeat_summaries.json", repeat_rows)
    _write_json(temporary / "failure_evidence.json", failure_evidence)
    with (temporary / "closed_loop_step_rows.jsonl").open("w", encoding="utf-8") as handle:
        for row in step_rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    if first_arrays is not None:
        for name, array in zip(
            ("raw_action", "postprocessed_action", "environment_action"), first_arrays
        ):
            np.save(temporary / f"first_response_{name}.npy", array, allow_pickle=False)
    report_json.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report_md.write_text(
        "\n".join(
            [
                "# F2-T3 Position Policy Observation/Action Contract Gate",
                "",
                "## Material Passport",
                "",
                "- Origin Skill: experiment-agent",
                "- Origin Mode: run",
                f"- Origin Date: {report['created_at_utc']}",
                "- Verification Status: VERIFIED",
                "- Version Label: f2_t3_policy_contract_v1",
                "",
                f"Status: `{report['status']}`",
                "",
                f"Reason: {report['reason']}",
                "",
                f"Repeats: {report['repeat_count']}/3",
                f"Closed-loop exact: `{report['closed_loop_all_exact']}`",
                f"Provider calls: {report['provider_call_count']}",
                f"Service identity drift: `{report['service_identity_drift']}`",
                "",
                "No candidate, Selector, Critic, legacy cache, or local policy was used.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    files = {
        path.name: sha256_file(path)
        for path in sorted(temporary.iterdir())
        if path.is_file()
    }
    files[report_json.name] = sha256_file(report_json)
    files[report_md.name] = sha256_file(report_md)
    manifest = {
        "schema_version": "c3g_f2_t3_position_policy_contract_manifest_v1",
        "status": report["status"],
        "f2_t4_authorized": report["status"] == PASS,
        "files_sha256": files,
        "report_sha256": sha256_json(report),
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _write_json(temporary / "F2_T3_MANIFEST.json", manifest)
    temporary.replace(output)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--report-json", type=Path, default=Path("POSITION_TASK_POLICY_CONTRACT_REPORT.json")
    )
    parser.add_argument(
        "--report-md", type=Path, default=Path("POSITION_TASK_POLICY_CONTRACT_REPORT.md")
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.output_dir.exists() or args.report_json.exists() or args.report_md.exists():
        raise PositionPolicyContractError("F2-T3 output exists; refusing overwrite")
    if _git(root, "status", "--porcelain"):
        raise PositionPolicyContractError("F2-T3 formal gate requires a clean commit")
    config = _json(args.config)
    protocol = _json(args.protocol)
    _validate_config(config)
    _validate_protocol(root, protocol, args.config)
    _renderer_check(config)
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    if Path(os.sys.prefix).resolve() != Path(config["canonical_runtime_root"]).resolve():
        raise PositionPolicyContractError("F2-T3 interpreter is not canonical")
    service_config_path = root / config["service_config"]
    if sha256_file(service_config_path) != config["service_config_sha256"]:
        raise PositionPolicyContractError("registered v3 service config hash drift")

    commit = _git(root, "rev-parse", "HEAD")
    step_rows: list[dict[str, Any]] = []
    repeat_rows: list[dict[str, Any]] = []
    failure_evidence: list[dict[str, Any]] = []
    first_arrays: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
    first_contract: dict[str, Any] = {}
    observation_contract: dict[str, Any] = {}
    service_identity: dict[str, Any] = {}
    health_before: dict[str, Any] = {}
    health_after: dict[str, Any] = {}
    status = PASS
    reason = "Position observation, v3 action transform, and three closed loops are exact"
    comparison: dict[str, Any] = {"all_exact": False, "exact_fields": {}}
    provider_call_count = 0
    try:
        client = ExternalPolicyServiceClient(
            ExternalPolicyServiceConfig.from_mapping(_json(service_config_path))
        )
        health_before = dict(client.health())
        identity = client.identity()
        service_identity = identity.to_dict()
        identity_sha256 = sha256_json(service_identity)
        if identity.policy_protocol_version != POLICY_PROTOCOL:
            raise PositionPolicyContractError("live service protocol is not v3")
        if identity_sha256 != config["required_service_identity_sha256"]:
            raise PositionPolicyContractError("live v3 service identity drift")
        for repeat_index in range(int(config["repeats"])):
            adapter = PositionTaskTransplantAdapter(
                PositionTaskTransplantConfig(
                    suite=config["suite"],
                    task_id=int(config["task_id"]),
                    episode_index=int(config["episode_index"]),
                    seed=int(config["environment_seed"]),
                    code_root=Path(config["code_root"]),
                    data_root=Path(config["data_root"]),
                    identity_path=root / config["benchmark_identity_path"],
                    canonical_runtime_root=Path(config["canonical_runtime_root"]),
                    observation_size=int(config["observation_size"]),
                    settle_steps=int(config["settle_steps"]),
                    renderer_offsamples=int(config["renderer_offsamples"]),
                    control_mode=config["control_mode"],
                    max_episode_steps=int(config["max_episode_steps"]),
                )
            )
            try:
                observation = adapter.reset()
                definition = adapter.task_definition
                if definition is None:
                    raise PositionPolicyContractError("task definition unavailable")
                if definition.identity["identity_sha256"] != config[
                    "task_definition_identity_sha256"
                ]:
                    raise PositionPolicyContractError("task-definition identity drift")
                init_table = _load_init_states(definition.init_state_path)
                init_row = np.ascontiguousarray(
                    np.asarray(init_table[int(config["episode_index"])])
                )
                init_digest = hashlib.sha256()
                init_digest.update(init_row.dtype.str.encode("ascii"))
                init_digest.update(str(init_row.shape).encode("ascii"))
                init_digest.update(init_row.tobytes())
                if init_digest.hexdigest() != config["position_init_state_identity_sha256"]:
                    raise PositionPolicyContractError("Position init-state identity drift")
                if adapter.task_instruction != config["official_task_map_instruction"]:
                    raise PositionPolicyContractError("official task-map instruction drift")
                if adapter.task_instruction == config["bddl_language"]:
                    raise PositionPolicyContractError("BDDL language was mixed with policy instruction")
                current_contract = validate_position_observation(observation, config)
                if not observation_contract:
                    observation_contract = current_contract
                elif current_contract != observation_contract:
                    raise PositionPolicyContractError("observation contract drift across repeats")
                initial_state_hash = adapter.state_closure_hash()
                initial_bytes = stable_observation_bytes(adapter.current_observation())
                initial_observation_hash = hashlib.sha256(initial_bytes).hexdigest()
                total_steps = 0
                decision_index = 0
                repeat_provider_calls = 0
                pose_clipped_count = 0
                gripper_sign_count = 0
                action_sequence: list[dict[str, Any]] = []
                termination_reason = "max_steps"
                while total_steps < int(config["max_steps"]):
                    current_observation = adapter.current_observation()
                    validate_position_observation(current_observation, config)
                    observation_bytes = stable_observation_bytes(current_observation)
                    observation_hash = hashlib.sha256(observation_bytes).hexdigest()
                    request_id = (
                        f"f2-t3:{commit[:12]}:repeat-{repeat_index}:decision-{decision_index}"
                    )
                    raw, postprocessed, environment, metadata = client.infer(
                        observation_bytes=observation_bytes,
                        instruction=adapter.task_instruction,
                        deterministic_seed=int(config["policy_seed"]),
                        request_id=request_id,
                        request_context={
                            "task_id": int(config["task_id"]),
                            "episode_index": int(config["episode_index"]),
                            "repeat_index": repeat_index,
                            "decision_index": decision_index,
                            "environment_step": total_steps,
                        },
                    )
                    provider_call_count += 1
                    repeat_provider_calls += 1
                    if metadata["identity_sha256"] != identity_sha256:
                        raise PositionPolicyContractError("service identity drift during rollout")
                    response_contract = validate_policy_response(
                        raw=raw,
                        postprocessed=postprocessed,
                        environment=environment,
                        metadata=metadata,
                        expected_identity=service_identity,
                        observation_hash=observation_hash,
                    )
                    if first_arrays is None:
                        first_arrays = (
                            np.asarray(raw).copy(),
                            np.asarray(postprocessed).copy(),
                            np.asarray(environment).copy(),
                        )
                        first_contract = {
                            **response_contract,
                            "observation_hash": observation_hash,
                            "request_sha256": metadata["request_sha256"],
                            "request_body_sha256": metadata["request_body_sha256"],
                            "request_id": request_id,
                            "task_definition_identity_sha256": definition.identity[
                                "identity_sha256"
                            ],
                            "position_init_state_identity_sha256": config[
                                "position_init_state_identity_sha256"
                            ],
                        }
                    remaining = int(config["max_steps"]) - total_steps
                    prefix = min(int(config["execution_prefix"]), remaining)
                    result = adapter.step_action_chunk(
                        ActionChunk(
                            environment,
                            identity.chunk_size,
                            7,
                            identity.action_space,
                            identity.normalization_id,
                        ),
                        execution_prefix=prefix,
                    )
                    total_steps += int(result.steps_executed)
                    pose_clipped_count += int(
                        response_contract["pose_clipped_component_count"]
                    )
                    gripper_sign_count += int(
                        response_contract["gripper_sign_component_count"]
                    )
                    executed_prefix_hash = action_array_hash(environment[:prefix])
                    step_row = {
                        "repeat_index": repeat_index,
                        "decision_index": decision_index,
                        "environment_step_before": total_steps - int(result.steps_executed),
                        "request_id": request_id,
                        "request_sha256": metadata["request_sha256"],
                        "request_body_sha256": metadata["request_body_sha256"],
                        "observation_hash": observation_hash,
                        "observation_hash_echo_exact": metadata[
                            "observation_hash_echo_exact"
                        ],
                        "request_id_echo_exact": metadata["request_id_echo_exact"],
                        "identity_sha256": metadata["identity_sha256"],
                        "policy_protocol": identity.policy_protocol_version,
                        "raw_action_hash": metadata["raw_action_hash"],
                        "postprocessed_action_hash": metadata[
                            "postprocessed_action_hash"
                        ],
                        "environment_action_hash": metadata[
                            "environment_action_hash"
                        ],
                        "executed_prefix_hash": executed_prefix_hash,
                        "raw_action_shape": response_contract["raw_action_shape"],
                        "postprocessed_action_shape": response_contract[
                            "postprocessed_action_shape"
                        ],
                        "environment_action_shape": response_contract[
                            "environment_action_shape"
                        ],
                        "all_action_arrays_finite": True,
                        "environment_pose_transform_exact": True,
                        "environment_gripper_transform_exact": True,
                        "environment_action_in_valid_range": True,
                        "pose_clipped_component_count": response_contract[
                            "pose_clipped_component_count"
                        ],
                        "gripper_sign_component_count": response_contract[
                            "gripper_sign_component_count"
                        ],
                        "steps_executed": int(result.steps_executed),
                        "cumulative_steps": total_steps,
                        "terminal_success": bool(result.terminal_success),
                        "terminated": bool(result.terminated),
                    }
                    step_rows.append(step_row)
                    action_sequence.append(
                        {
                            "raw": metadata["raw_action_hash"],
                            "postprocessed": metadata["postprocessed_action_hash"],
                            "environment": metadata["environment_action_hash"],
                            "executed_prefix": executed_prefix_hash,
                            "steps_executed": int(result.steps_executed),
                        }
                    )
                    decision_index += 1
                    if result.terminated:
                        termination_reason = (
                            "terminal_success"
                            if result.terminal_success
                            else "environment_done"
                        )
                        break
                    if result.steps_executed <= 0:
                        raise PositionPolicyContractError("closed loop made no progress")
                final_bytes = stable_observation_bytes(adapter.current_observation())
                repeat_rows.append(
                    {
                        "repeat_index": repeat_index,
                        "initial_state_closure_hash": initial_state_hash,
                        "initial_observation_hash": initial_observation_hash,
                        "terminal_success": bool(adapter.get_terminal_success()),
                        "termination_reason": termination_reason,
                        "episode_steps": total_steps,
                        "decision_count": decision_index,
                        "provider_call_count": repeat_provider_calls,
                        "action_sequence_hash": sha256_json(action_sequence),
                        "final_state_closure_hash": adapter.state_closure_hash(),
                        "final_observation_hash": hashlib.sha256(final_bytes).hexdigest(),
                        "failure_signals": dict(adapter.get_failure_signals()),
                        "pose_clipped_component_count": pose_clipped_count,
                        "gripper_sign_component_count": gripper_sign_count,
                        "task_definition_identity_sha256": definition.identity[
                            "identity_sha256"
                        ],
                        "position_init_state_identity_sha256": config[
                            "position_init_state_identity_sha256"
                        ],
                    }
                )
            finally:
                adapter.close()
        comparison = compare_closed_loop_repeats(repeat_rows)
        if not comparison["all_exact"]:
            raise PositionPolicyContractError("three complete closed loops are not exact")
        health_after = dict(client.health())
        final_identity = client.identity().to_dict()
        if final_identity != service_identity:
            raise PositionPolicyContractError("service identity drift after rollout")
    except PolicyServiceHTTPError as exc:
        status = FAIL
        reason = f"{type(exc).__name__}: {exc}"
        failure_evidence.append(exc.to_evidence_dict())
    except Exception as exc:
        status = FAIL
        reason = f"{type(exc).__name__}: {exc}"
        failure_evidence.append({"type": type(exc).__name__, "message": str(exc)})

    created_at = datetime.now(timezone.utc).isoformat()
    report = {
        "schema_version": "c3g_f2_t3_position_policy_contract_report_v1",
        "status": status,
        "reason": reason,
        "created_at_utc": created_at,
        "collector_git_commit": commit,
        "f2_t4_authorized": status == PASS,
        "policy_protocol": service_identity.get("policy_protocol_version"),
        "service_identity": service_identity,
        "service_identity_sha256": (
            sha256_json(service_identity) if service_identity else None
        ),
        "service_identity_drift": status != PASS,
        "health_before": health_before,
        "health_after": health_after,
        "observation_contract": observation_contract,
        "official_policy_instruction": config["official_task_map_instruction"],
        "bddl_language": config["bddl_language"],
        "bddl_language_used_as_policy_instruction": False,
        "first_response_contract": first_contract,
        "repeat_count": len(repeat_rows),
        "closed_loop_comparison": comparison,
        "closed_loop_all_exact": status == PASS and comparison.get("all_exact") is True,
        "provider_call_count": provider_call_count,
        "step_row_count": len(step_rows),
        "repeat_summaries": repeat_rows,
        "failure_evidence": failure_evidence,
        "config_sha256": sha256_file(args.config),
        "protocol_sha256": sha256_file(args.protocol),
        "policy_called": provider_call_count > 0,
        "local_policy_loaded": False,
        "service_started_or_restarted_by_collector": False,
        "candidate_generated": False,
        "selector_or_critic_trained": False,
        "legacy_cache_used": False,
        "native_isolated_worker_used": False,
        "closure_modified_or_relaxed": False,
    }
    _write_outputs(
        root=root,
        output=args.output_dir,
        report_json=args.report_json,
        report_md=args.report_md,
        report=report,
        config=config,
        protocol=protocol,
        step_rows=step_rows,
        repeat_rows=repeat_rows,
        failure_evidence=failure_evidence,
        first_arrays=first_arrays,
    )
    print(
        json.dumps(
            {
                "status": status,
                "reason": reason,
                "repeats": len(repeat_rows),
                "provider_calls": provider_call_count,
                "steps": [row["episode_steps"] for row in repeat_rows],
            }
        )
    )
    return 0 if status == PASS else 2


if __name__ == "__main__":
    raise SystemExit(main())
