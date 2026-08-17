"""Independent content and simulator-restore validation for F3-A attempt 2."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.position_restore_gate import closure_mismatch_fields
from c3g.sim.libero import LIBERO_SNAPSHOT_SCHEMA, LiberoSimulationSnapshot
from c3g.sim.libero_pro_task_transplant import (
    PositionTaskTransplantAdapter,
    PositionTaskTransplantConfig,
)
from c3g.sim.libero_state import LiberoStateClosure
from c3g.utils.hashing import sha256_file, sha256_json


PASS = "F3_A_INDEPENDENT_VALIDATION_PASS"


class F3AValidationError(RuntimeError):
    pass


def _json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def _atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    _atomic_bytes(
        path,
        b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows),
    )


def _recursive_keys(value: Any) -> set[str]:
    result: set[str] = set()
    if isinstance(value, Mapping):
        for key, nested in value.items():
            result.add(str(key))
            result.update(_recursive_keys(nested))
    elif isinstance(value, list):
        for nested in value:
            result.update(_recursive_keys(nested))
    return result


def _normalized_repeat_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _normalized_repeat_value(nested)
            for key, nested in value.items()
            if key not in {"parent_id", "bundle_id", "repeat_index"}
        }
    if isinstance(value, list):
        return [_normalized_repeat_value(nested) for nested in value]
    return value


def _adapter(root: Path, base: Mapping[str, Any], init_row: int) -> PositionTaskTransplantAdapter:
    authority = base["authority"]
    runtime = base["runtime"]
    seed = int(runtime["environment_seed_base"]) + int(authority["selected_task"]) * 100 + init_row
    return PositionTaskTransplantAdapter(
        PositionTaskTransplantConfig(
            suite=authority["selected_suite"],
            task_id=int(authority["selected_task"]),
            episode_index=init_row,
            seed=seed,
            code_root=Path(runtime["code_root"]),
            data_root=Path(runtime["data_root"]),
            identity_path=root / runtime["benchmark_identity_path"],
            canonical_runtime_root=Path(runtime["canonical_runtime_root"]),
            observation_size=int(runtime["observation_size"]),
            settle_steps=int(runtime["settle_steps"]),
            renderer_offsamples=int(runtime["renderer_offsamples"]),
            control_mode=runtime["control_mode"],
            max_episode_steps=int(runtime["max_episode_steps"]),
        )
    )


def _snapshot(parent: Path, metadata: Mapping[str, Any]) -> LiberoSimulationSnapshot:
    with np.load(parent / "snapshot.npz", allow_pickle=False) as archive:
        payload = {key: np.asarray(archive[key]).copy() for key in archive.files}
    closure = LiberoStateClosure.from_payload(payload)
    if len(payload) != 203 or closure.state_hash != metadata["snapshot_closure_sha256"]:
        raise F3AValidationError("snapshot field count or closure hash differs from metadata")
    state = np.asarray(closure.payload["sim/flattened_state"]).copy()
    state.setflags(write=False)
    return LiberoSimulationSnapshot(
        schema_version=LIBERO_SNAPSHOT_SCHEMA,
        state=state,
        state_hash=closure.state_hash,
        closure=closure,
        observation_hash=str(metadata["snapshot_observation_tree_sha256"]),
    )


def _verify_manifest(directory: Path, name: str) -> dict[str, Any]:
    manifest = _json(directory / name)
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise F3AValidationError(f"manifest self-hash invalid: {directory / name}")
    for relative, expected in manifest["files_sha256"].items():
        path = directory / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise F3AValidationError(f"manifest file drift: {path}")
    return manifest


def _compare_action_archives(first: Path, second: Path) -> bool:
    with np.load(first, allow_pickle=False) as left, np.load(second, allow_pickle=False) as right:
        if set(left.files) != set(right.files):
            return False
        return all(np.array_equal(np.asarray(left[key]), np.asarray(right[key])) for key in left.files)


def validate_attempt_2(*, repo_root: Path | str, protocol_path: Path | str, recovery_path: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    protocol_path = Path(protocol_path).resolve()
    recovery_path = Path(recovery_path).resolve()
    protocol = _json(protocol_path)
    recovery = _json(recovery_path)
    if recovery.get("status") != "F3_A_ATTEMPT_2_RECOVERY_PROTOCOL_LOCKED_NOT_EXECUTED" or recovery.get("execution_authorization") != "EXPLICIT_USER_AUTHORIZATION_RECEIVED":
        raise F3AValidationError("attempt-2 recovery authority missing")
    if sha256_file(protocol_path) != recovery["base_protocol_sha256"]:
        raise F3AValidationError("base F3-A protocol drift")
    for relative, expected in recovery["preserved_attempt_1_files_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise F3AValidationError("attempt-1 evidence drift")
    for relative, expected in recovery["frozen_implementation_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise F3AValidationError(f"locked recovery source drift: {relative}")
    base_path = root / protocol["authority"]["base_protocol"]
    schema_path = root / protocol["authority"]["observability_schema"]
    if sha256_file(base_path) != protocol["authority"]["base_protocol_sha256"] or sha256_file(schema_path) != protocol["authority"]["observability_schema_sha256"]:
        raise F3AValidationError("accepted Base protocol or schema drift")
    base = _json(base_path)
    schema = _json(schema_path)
    output = root / recovery["attempt_2"]["output_dir"]
    _verify_manifest(output, "F3_A_COLLECTION_MANIFEST.json")
    summaries = _json(output / "episode_rows.json")
    parents = _jsonl(output / "parent_timeseries_rows.jsonl")
    if len(summaries) != 8 or len(parents) != 312:
        raise F3AValidationError("collection is not exactly 8 rollouts and 312 parents")
    forbidden = set(schema["privileged_fields_forbidden_from_policy_or_critic"])
    provider_schema = set(schema["policy_provider_request_fields"])
    critic_schema = set(schema["future_critic_feature_fields"])
    if forbidden & provider_schema or forbidden & critic_schema:
        raise F3AValidationError("privileged schema overlap")

    repeat_checks: dict[str, Any] = {}
    for init_row in [1, 2, 3, 5]:
        pair = sorted(
            [row for row in summaries if int(row["init_row"]) == init_row],
            key=lambda row: int(row["repeat_index"]),
        )
        if len(pair) != 2:
            raise F3AValidationError("missing deterministic repeat")
        summary_fields = [
            "initial_state_closure_hash", "initial_observation_hash", "termination_reason",
            "terminal_success", "step_count", "decision_count", "parent_count",
            "action_sequence_hash", "parent_sequence_hash", "maximum_reached_stage",
            "primary_failure_type", "object_event_sequence_hash",
            "stage_transition_sequence_hash", "final_state_closure_hash",
            "final_observation_hash",
        ]
        summary_exact = {field: pair[0][field] == pair[1][field] for field in summary_fields}
        parent_exact: list[bool] = []
        for decision_index in range(39):
            rows = sorted(
                [row for row in parents if int(row["init_row"]) == init_row and int(row["decision_index"]) == decision_index],
                key=lambda row: int(row["repeat_index"]),
            )
            if len(rows) != 2:
                raise F3AValidationError("missing parent repeat row")
            first_dir = output / "episodes" / rows[0]["bundle_id"] / "parents" / f"decision-{decision_index:03d}"
            second_dir = output / "episodes" / rows[1]["bundle_id"] / "parents" / f"decision-{decision_index:03d}"
            first_snapshot = _snapshot(first_dir, rows[0])
            second_snapshot = _snapshot(second_dir, rows[1])
            exact = (
                not closure_mismatch_fields(first_snapshot.closure.payload, second_snapshot.closure.payload)
                and (first_dir / "observation.bin").read_bytes() == (second_dir / "observation.bin").read_bytes()
                and _compare_action_archives(first_dir / "base_actions.npz", second_dir / "base_actions.npz")
                and _normalized_repeat_value(rows[0]) == _normalized_repeat_value(rows[1])
            )
            parent_exact.append(exact)
        if not all(summary_exact.values()) or not all(parent_exact):
            raise F3AValidationError(f"deterministic repeat mismatch for init row {init_row}")
        repeat_checks[str(init_row)] = {
            "summary_fields_exact": summary_exact,
            "all_39_parent_contents_exact": True,
            "rollouts_deterministic": True,
        }

    restore_rows: list[dict[str, Any]] = []
    validated_timeseries: list[dict[str, Any]] = []
    canonical_keys: set[str] | None = None
    provider_context_leaks: list[dict[str, Any]] = []
    for init_row in [1, 2, 3, 5]:
        adapter = _adapter(root, base, init_row)
        try:
            adapter.reset()
            row_parents = sorted(
                [row for row in parents if int(row["init_row"]) == init_row],
                key=lambda row: (int(row["repeat_index"]), int(row["decision_index"])),
            )
            for metadata in row_parents:
                parent = output / "episodes" / metadata["bundle_id"] / "parents" / f"decision-{int(metadata['decision_index']):03d}"
                _verify_manifest(parent, "PARENT_MANIFEST.json")
                snapshot = _snapshot(parent, metadata)
                keys = set(snapshot.closure.payload)
                if canonical_keys is not None and keys != canonical_keys:
                    raise F3AValidationError("snapshot canonical key set drift")
                canonical_keys = keys
                context_keys = _recursive_keys(metadata["provider_request_context"])
                leaked = sorted(context_keys & forbidden)
                if leaked:
                    provider_context_leaks.append({"parent_id": metadata["parent_id"], "fields": leaked})
                adapter.restore_state(snapshot)
                restored = adapter.save_state()
                mismatch = closure_mismatch_fields(snapshot.closure.payload, restored.closure.payload)
                observation_bytes_hash = hashlib.sha256(stable_observation_bytes(adapter.current_observation())).hexdigest()
                exact = (
                    not mismatch
                    and restored.state_hash == snapshot.state_hash
                    and restored.observation_hash == snapshot.observation_hash
                    and observation_bytes_hash == metadata["observation_bytes_sha256"]
                )
                if not exact:
                    raise F3AValidationError(f"exact restore failed: {metadata['parent_id']}")
                restore_rows.append({
                    "parent_id": metadata["parent_id"], "init_row": init_row,
                    "repeat_index": metadata["repeat_index"], "decision_index": metadata["decision_index"],
                    "snapshot_field_count": len(keys), "closure_mismatch_count": len(mismatch),
                    "closure_hash_exact": restored.state_hash == snapshot.state_hash,
                    "observation_tree_hash_exact": restored.observation_hash == snapshot.observation_hash,
                    "observation_bytes_hash_exact": observation_bytes_hash == metadata["observation_bytes_sha256"],
                    "exact_restore": exact, "env_step_executed": False,
                })
                validated_timeseries.append({**metadata, "exact_restore": True})
        finally:
            adapter.close()
    if provider_context_leaks:
        raise F3AValidationError(f"privileged provider context leakage: {provider_context_leaks}")

    by_failure: dict[str, Any] = {}
    for init_row in [1, 2, 3, 5]:
        rows = [row for row in validated_timeseries if int(row["init_row"]) == init_row]
        by_failure[str(init_row)] = {
            "parent_count_all_repeats": len(rows),
            "parents_per_repeat": 39,
            "decision_indices_per_repeat": list(range(39)),
            "environment_timesteps_per_repeat": list(range(0, 390, 10)),
            "all_pre_terminal": all(row["pre_terminal"] for row in rows),
            "all_exact_restore": all(row["exact_restore"] for row in rows),
        }
    validation = output / "independent_validation"
    if validation.exists():
        raise F3AValidationError("independent validation output is not fresh")
    validation.mkdir()
    _atomic_jsonl(validation / "restore_validation_rows.jsonl", restore_rows)
    _atomic_jsonl(validation / "validated_parent_timeseries_rows.jsonl", validated_timeseries)
    _atomic_json(validation / "parent_timeseries_by_failure.json", by_failure)
    report = {
        "schema_version": "c3g_f3_a_independent_validation_v2",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(), "verification_status": "VERIFIED",
            "version_label": "f3_a_stage_aware_multi_parent_replay_v1",
        },
        "status": PASS,
        "independent_validator_source": "c3g/experiments/f3_a_multi_parent_validation.py",
        "collection_manifest_sha256": sha256_file(output / "F3_A_COLLECTION_MANIFEST.json"),
        "rollout_count": 8, "deterministic_rollout_count": 8, "repeat_checks": repeat_checks,
        "parent_snapshot_count": len(restore_rows),
        "exact_restore_count": sum(row["exact_restore"] for row in restore_rows),
        "snapshot_field_count": 203, "canonical_snapshot_key_set_exact": True,
        "no_post_terminal_step": all(int(row["post_terminal_step_attempts"]) == 0 for row in summaries),
        "no_provider_call_after_terminal": all(int(row["provider_calls_after_terminal"]) == 0 for row in summaries),
        "privileged_fields_absent_from_actual_provider_contexts": not provider_context_leaks,
        "privileged_fields_absent_from_provider_schema": not bool(forbidden & provider_schema),
        "privileged_fields_absent_from_future_critic_schema": not bool(forbidden & critic_schema),
        "restore_environment_resets": 4, "restore_env_steps": 0, "restore_policy_requests": 0,
        "candidate_generated": False, "opportunity_used": False, "critic_used": False,
        "parents_by_failure": by_failure,
    }
    if not report["no_post_terminal_step"] or not report["no_provider_call_after_terminal"]:
        raise F3AValidationError("post-terminal execution detected")
    _atomic_json(validation / "F3_A_INDEPENDENT_VALIDATION.json", report)
    files = {
        str(path.relative_to(validation)): sha256_file(path)
        for path in sorted(validation.rglob("*"))
        if path.is_file() and path.name != "F3_A_INDEPENDENT_VALIDATION_MANIFEST.json"
    }
    manifest = {"schema_version": "c3g_f3_a_independent_validation_manifest_v1", "status": PASS, "files_sha256": files}
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(validation / "F3_A_INDEPENDENT_VALIDATION_MANIFEST.json", manifest)
    return report
