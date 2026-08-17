"""Real same-parent CCD repeats and closed-loop terminal continuation for F0-T3."""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.data.ccd_store import CCDStore, CCD_SCHEMA_VERSION
from c3g.data.fresh_lineage_validator import validate_parent_bundle
from c3g.data.real_fresh_lineage import (
    REAL_CANDIDATE_FAMILIES,
    action_array_hash,
    stable_observation_bytes,
)
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.sim.libero import (
    LiberoAdapterConfig,
    LiberoSimulationAdapter,
    LiberoSimulationSnapshot,
)
from c3g.sim.libero_state import LIBERO_SNAPSHOT_SCHEMA, LiberoStateClosure
from c3g.types import (
    ActionChunk,
    BranchOutcome,
    Candidate,
    CandidateSet,
    ObservationRef,
    ParentStateRecord,
)
from c3g.utils.hashing import sha256_file, sha256_json


REAL_CCD_SCHEMA = "c3g_f0_t3_real_ccd_closed_loop_v1"
REAL_CCD_SCHEMA_V3 = "c3g_f0_t3_real_ccd_closed_loop_v3"
PASS_STATUS = "F0_T3_REAL_CCD_AND_CLOSED_LOOP_PASS"
PASS_STATUS_V3 = "F0_T3_V3_REAL_CCD_AND_CLOSED_LOOP_PASS"
V3_POLICY_PROTOCOL = "c3g_frozen_policy_v3"


class RealCCDError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise RealCCDError(f"required JSON missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RealCCDError(f"JSON object required: {path}")
    return value


def _git_state(root: Path) -> tuple[str, bool, list[str]]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=False
    )
    if commit.returncode or status.returncode:
        raise RealCCDError("git commit/status unavailable")
    rows = status.stdout.splitlines()
    return commit.stdout.strip(), not rows, rows


def decode_stable_array_mapping(raw: bytes) -> dict[str, np.ndarray]:
    """Decode the canonical array mapping used by Fresh Lineage snapshots."""

    try:
        encoded = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RealCCDError("stored snapshot is not canonical JSON") from exc
    if not isinstance(encoded, dict) or not encoded:
        raise RealCCDError("stored snapshot mapping is empty")
    result: dict[str, np.ndarray] = {}
    for key in sorted(encoded):
        item = encoded[key]
        if not isinstance(item, dict) or set(item) != {"dtype", "shape", "bytes_base64"}:
            raise RealCCDError(f"invalid stored snapshot field: {key}")
        try:
            dtype = np.dtype(str(item["dtype"]))
            shape = tuple(int(value) for value in item["shape"])
            payload = base64.b64decode(str(item["bytes_base64"]), validate=True)
        except (TypeError, ValueError) as exc:
            raise RealCCDError(f"invalid stored snapshot encoding: {key}") from exc
        if any(value < 0 for value in shape):
            raise RealCCDError(f"negative stored snapshot shape: {key}")
        expected = int(np.prod(shape, dtype=np.int64)) * dtype.itemsize
        if len(payload) != expected:
            raise RealCCDError(f"stored snapshot byte count mismatch: {key}")
        array = np.frombuffer(payload, dtype=dtype).reshape(shape).copy()
        if array.dtype.kind not in "biufc" or not np.isfinite(array).all():
            raise RealCCDError(f"stored snapshot field is nonnumeric or nonfinite: {key}")
        result[str(key)] = array
    return result


def normalize_legacy_fresh_snapshot_scalars(
    payload: Mapping[str, np.ndarray],
) -> tuple[dict[str, np.ndarray], tuple[str, ...]]:
    """Normalize the F0-T2 singleton-vector scalar serialization artifact.

    The immutable F0-T2 bytes are validated before this function is called.
    Its historical writer encoded every runtime scalar as shape ``(1,)``.
    Current LIBERO closure capture represents those same fields as shape ``()``.
    The normalized mapping is a runtime restore copy; source evidence is never
    modified.  A later restore/capture hash equality check rejects any field
    that was actually a one-element vector rather than a scalar.
    """

    normalized: dict[str, np.ndarray] = {}
    changed: list[str] = []
    for key, value in payload.items():
        array = np.asarray(value).copy()
        if array.shape == (1,):
            array = array.reshape(())
            changed.append(str(key))
        normalized[str(key)] = array
    return normalized, tuple(sorted(changed))


def validate_f0_t3_config(config: Mapping[str, Any]) -> None:
    expected = {
        "device": "cpu",
        "parent_count": 2,
        "candidate_count": 4,
        "candidate_repeats": 3,
        "execution_prefix": 20,
        "closed_loop_parent_index": 0,
        "closed_loop_repeats": 3,
        "closed_loop_policy_seed": 0,
        "closed_loop_max_steps": 400,
        "observation_size": 64,
        "settle_steps": 10,
        "renderer_offsamples": 0,
        "suite": "libero_spatial",
        "task_id": 0,
    }
    mismatches = {
        key: {"expected": value, "observed": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise RealCCDError(f"F0-T3 frozen config mismatch: {mismatches}")
    parents = config.get("parents")
    expected_parents = [
        {
            "parent_state_id": "real-libero_spatial-t0-e0-s20260713",
            "episode_index": 0,
            "environment_seed": 20260713,
        },
        {
            "parent_state_id": "real-libero_spatial-t0-e1-s20260714",
            "episode_index": 1,
            "environment_seed": 20260714,
        },
    ]
    if parents != expected_parents:
        raise RealCCDError("F0-T3 parent identities are not frozen")
    for field in (
        "fresh_lineage_dir",
        "service_config",
        "output_dir",
        "required_fresh_report_sha256",
        "required_lineage_id",
    ):
        value = str(config.get(field, "")).strip()
        if not value or value.upper() == "UNKNOWN":
            raise RealCCDError(f"F0-T3 config field is not explicit: {field}")
    protocol = config.get("required_policy_protocol_version")
    if protocol is not None:
        if protocol != V3_POLICY_PROTOCOL:
            raise RealCCDError("F0-T3 migration config permits only frozen policy v3")
        v3_expected = {
            "fresh_lineage_dir": "outputs/real_fresh_lineage_smoke_v3",
            "output_dir": "outputs/f0_t3_real_ccd_closed_loop_v3",
            "required_fresh_schema_version": "c3g_real_fresh_lineage_v3",
            "allow_legacy_cache": False,
        }
        v3_mismatches = {
            key: {"expected": value, "observed": config.get(key)}
            for key, value in v3_expected.items()
            if config.get(key) != value
        }
        if v3_mismatches:
            raise RealCCDError(f"F0-T3 v3 frozen config mismatch: {v3_mismatches}")
        identity_sha = str(config.get("required_service_identity_sha256", ""))
        if len(identity_sha) != 64:
            raise RealCCDError("F0-T3 v3 service identity SHA256 is not explicit")
        forbidden = config.get("forbidden_lineage_ids")
        if not isinstance(forbidden, list) or not forbidden or any(
            not isinstance(item, str) or len(item) != 64 for item in forbidden
        ):
            raise RealCCDError("F0-T3 v3 forbidden lineage list is incomplete")
        if config["required_lineage_id"] in forbidden:
            raise RealCCDError("F0-T3 v3 lineage is also marked forbidden")


def _protocol_schema_status(config: Mapping[str, Any]) -> tuple[str | None, str, str]:
    protocol = config.get("required_policy_protocol_version")
    if protocol == V3_POLICY_PROTOCOL:
        return V3_POLICY_PROTOCOL, REAL_CCD_SCHEMA_V3, PASS_STATUS_V3
    return None, REAL_CCD_SCHEMA, PASS_STATUS


def is_f0_t3_pass_status(status: Any) -> bool:
    return status in {PASS_STATUS, PASS_STATUS_V3}


def _load_snapshot(bundle: Path, manifest: Mapping[str, Any]) -> LiberoSimulationSnapshot:
    encoded = np.load(bundle / "snapshot.npy", allow_pickle=False)
    raw = np.asarray(encoded, dtype=np.uint8).tobytes()
    source_closure = LiberoStateClosure.from_payload(decode_stable_array_mapping(raw))
    if source_closure.state_hash != manifest["snapshot_closure_sha256"]:
        raise RealCCDError("stored snapshot closure hash differs from Fresh Lineage manifest")
    normalized, changed = normalize_legacy_fresh_snapshot_scalars(source_closure.payload)
    if not changed:
        raise RealCCDError("stored F0-T2 snapshot lacks the locked scalar encoding artifact")
    closure = LiberoStateClosure.from_payload(normalized)
    state = np.asarray(closure.payload["sim/flattened_state"]).copy()
    state.setflags(write=False)
    return LiberoSimulationSnapshot(
        schema_version=LIBERO_SNAPSHOT_SCHEMA,
        state=state,
        state_hash=closure.state_hash,
        closure=closure,
        observation_hash=str(manifest["observation_bytes_sha256"]),
    )


def _load_candidates(bundle: Path, manifest: Mapping[str, Any]) -> CandidateSet:
    before = np.load(bundle / "before_safety_action_chunks.npy", allow_pickle=False)
    after = np.load(bundle / "after_safety_action_chunks.npy", allow_pickle=False)
    lineage = manifest.get("candidate_lineage")
    if before.shape != (4, 50, 7) or after.shape != (4, 50, 7):
        raise RealCCDError("candidate action arrays have unexpected shape")
    if not isinstance(lineage, list) or len(lineage) != 4:
        raise RealCCDError("candidate lineage is incomplete")
    candidates: list[Candidate] = []
    for index, row in enumerate(lineage):
        before_action = ActionChunk(
            before[index], 50, 7, str(manifest["action_space"]), str(manifest["normalization_id"])
        )
        after_action = ActionChunk(
            after[index], 50, 7, str(manifest["action_space"]), str(manifest["normalization_id"])
        )
        candidates.append(
            Candidate(
                candidate_id=str(row["candidate_id"]),
                parent_state_id=str(manifest["parent_state_id"]),
                family=str(row["transform_family"]),
                before_safety=before_action,
                after_safety=after_action,
                valid=True,
                parameters=dict(row["transform_parameters"]),
            )
        )
    result = CandidateSet(str(manifest["parent_state_id"]), tuple(candidates))
    if tuple(item.family for item in result.candidates) != REAL_CANDIDATE_FAMILIES:
        raise RealCCDError("candidate family order differs from F0-T2")
    return result


def compare_repeat_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 3:
        raise RealCCDError("candidate repeat comparison requires exactly three rows")
    fields = (
        "initial_state_hash",
        "initial_observation_hash",
        "initial_observation_tree_hash",
        "final_state_hash",
        "final_observation_hash",
        "final_observation_tree_hash",
        "environment_action_hash",
        "executed_prefix_hash",
        "steps_executed",
        "terminal_success",
        "terminated",
        "progress_before",
        "progress_after",
        "failure_signals_before",
        "failure_signals_after",
    )
    exact = {field: all(row[field] == rows[0][field] for row in rows) for field in fields}
    return {"exact_fields": exact, "all_exact": all(exact.values())}


def compare_closed_loop_repeats(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 3:
        raise RealCCDError("closed-loop comparison requires exactly three repeats")
    fields = (
        "terminal_success",
        "termination_reason",
        "step_count",
        "decision_count",
        "action_sequence_hash",
        "final_state_hash",
        "final_observation_hash",
        "failure_signals",
    )
    exact = {field: all(row[field] == rows[0][field] for row in rows) for field in fields}
    return {"exact_fields": exact, "all_exact": all(exact.values())}


def _observation_hash(adapter: LiberoSimulationAdapter) -> tuple[bytes, str]:
    payload = stable_observation_bytes(adapter.current_observation())
    return payload, hashlib.sha256(payload).hexdigest()


def _make_adapter(config: Mapping[str, Any], parent: Mapping[str, Any]) -> LiberoSimulationAdapter:
    return LiberoSimulationAdapter(
        LiberoAdapterConfig(
            suite=str(config["suite"]),
            task_id=int(config["task_id"]),
            episode_index=int(parent["episode_index"]),
            seed=int(parent["environment_seed"]),
            observation_size=int(config["observation_size"]),
            settle_steps=int(config["settle_steps"]),
            renderer_offsamples=int(config["renderer_offsamples"]),
        )
    )


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(dict(row), sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def _write_output(
    output: Path,
    *,
    config: Mapping[str, Any],
    report: dict[str, Any],
    ccd_rows: Sequence[Mapping[str, Any]],
    comparisons: Sequence[Mapping[str, Any]],
    closed_loop_steps: Sequence[Mapping[str, Any]],
    closed_loop_repeats: Sequence[Mapping[str, Any]],
    ccd_store: CCDStore,
    schema_version: str,
) -> None:
    temporary = output.with_name(f".{output.name}.tmp")
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    _write_json(temporary / "config.snapshot.json", config)
    _write_jsonl(temporary / "ccd_repeat_rows.jsonl", ccd_rows)
    _write_json(temporary / "ccd_comparisons.json", list(comparisons))
    _write_jsonl(temporary / "closed_loop_step_rows.jsonl", closed_loop_steps)
    _write_json(temporary / "closed_loop_repeat_summary.json", list(closed_loop_repeats))
    # The CCDStore was built in an isolated sibling temporary directory. Move it
    # into the atomic result only after every record has passed its own hashes.
    shutil.move(str(ccd_store.root), str(temporary / "ccd_store"))
    _write_json(temporary / "F0_T3_REPORT.json", report)
    files = {
        str(path.relative_to(temporary)): sha256_file(path)
        for path in sorted(temporary.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": schema_version,
        "status": report["status"],
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _write_json(temporary / "F0_T3_MANIFEST.json", manifest)
    temporary.replace(output)


def run_f0_t3(*, config_path: Path | str, repo_root: Path | str) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    config_path = Path(config_path).resolve()
    config = _load_json(config_path)
    validate_f0_t3_config(config)
    required_protocol, result_schema, pass_status = _protocol_schema_status(config)
    commit, clean, porcelain = _git_state(root)
    if not clean:
        raise RealCCDError(f"F0-T3 requires a clean collector commit: {porcelain}")
    output = root / str(config["output_dir"])
    if output.exists() or output.with_name(f".{output.name}.tmp").exists():
        raise RealCCDError("F0-T3 output or temporary directory already exists")
    fresh = root / str(config["fresh_lineage_dir"])
    fresh_report = fresh / "REAL_FRESH_LINEAGE_REPORT.json"
    if sha256_file(fresh_report) != config["required_fresh_report_sha256"]:
        raise RealCCDError("F0-T2 report SHA256 differs from frozen F0-T3 config")
    report_value = _load_json(fresh_report)
    expected_fresh_status = (
        "REAL_FRESH_LINEAGE_V3_PASS"
        if required_protocol == V3_POLICY_PROTOCOL
        else "REAL_FRESH_LINEAGE_PASS"
    )
    if report_value.get("status") != expected_fresh_status:
        raise RealCCDError("F0-T2 real Fresh Lineage is not PASS")
    if required_protocol == V3_POLICY_PROTOCOL:
        if report_value.get("policy_protocol_version") != required_protocol:
            raise RealCCDError("v3 Fresh Lineage report protocol mismatch")
        if report_value.get("schema_version") != config["required_fresh_schema_version"]:
            raise RealCCDError("v3 Fresh Lineage report schema mismatch")
        if config["required_lineage_id"] in set(config["forbidden_lineage_ids"]):
            raise RealCCDError("v3 Fresh Lineage reuses a forbidden lineage")
    bundle_paths = sorted((fresh / "bundles").glob("*/bundle_manifest.json"))
    if len(bundle_paths) != int(config["parent_count"]):
        raise RealCCDError("F0-T3 real parent count mismatch")

    service_raw = _load_json(root / str(config["service_config"]))
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(service_raw))
    service_identity = client.identity()
    identity_sha256 = sha256_json(service_identity.to_dict())
    if required_protocol == V3_POLICY_PROTOCOL:
        if service_identity.policy_protocol_version != required_protocol:
            raise RealCCDError("live policy service is not frozen protocol v3")
        if identity_sha256 != config["required_service_identity_sha256"]:
            raise RealCCDError("live v3 service identity differs from frozen config")
    ccd_rows: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    manifests: list[dict[str, Any]] = []
    candidates_by_parent: list[CandidateSet] = []
    snapshots: list[LiberoSimulationSnapshot] = []
    ccd_temp = output.with_name(f".{output.name}.ccd-store.tmp")
    if ccd_temp.exists():
        shutil.rmtree(ccd_temp)
    ccd_store = CCDStore(ccd_temp)
    try:
        for parent_index, (manifest_path, parent_spec) in enumerate(
            zip(bundle_paths, config["parents"], strict=True)
        ):
            manifest = validate_parent_bundle(manifest_path.parent)
            if manifest["parent_state_id"] != parent_spec["parent_state_id"]:
                raise RealCCDError("Fresh Lineage parent order differs from frozen F0-T3 config")
            if manifest["lineage_id"] != config["required_lineage_id"]:
                raise RealCCDError("Fresh Lineage ID differs from frozen F0-T3 config")
            if required_protocol == V3_POLICY_PROTOCOL:
                if manifest.get("policy_protocol_version") != required_protocol:
                    raise RealCCDError("v3 CCD parent contains a non-v3 policy response")
                if manifest.get("real_bundle_schema") != config["required_fresh_schema_version"]:
                    raise RealCCDError("v3 CCD parent bundle schema mismatch")
                if manifest.get("policy_identity_sha256") != identity_sha256:
                    raise RealCCDError("v3 CCD parent policy identity differs from live service")
                if manifest["lineage_id"] in set(config["forbidden_lineage_ids"]):
                    raise RealCCDError("v3 CCD parent reuses forbidden v2 lineage")
            snapshot = _load_snapshot(manifest_path.parent, manifest)
            candidates = _load_candidates(manifest_path.parent, manifest)
            manifests.append(manifest)
            candidates_by_parent.append(candidates)
            snapshots.append(snapshot)
            adapter = _make_adapter(config, parent_spec)
            parent_rows: list[dict[str, Any]] = []
            try:
                adapter.reset()
                adapter.restore_state(snapshot)
                _, restored_observation_hash = _observation_hash(adapter)
                if restored_observation_hash != manifest["observation_bytes_sha256"]:
                    raise RealCCDError("restored parent observation differs from Fresh Lineage")
                for candidate_index, candidate in enumerate(candidates.candidates):
                    candidate_rows: list[dict[str, Any]] = []
                    if candidate.after_safety is None:
                        raise RealCCDError("F0-T3 candidate is unexpectedly invalid")
                    for repeat_index in range(int(config["candidate_repeats"])):
                        adapter.restore_state(snapshot)
                        _, initial_observation_hash = _observation_hash(adapter)
                        initial_state_hash = adapter.state_closure_hash()
                        initial_observation_tree_hash = adapter.observation_hash()
                        if initial_state_hash != snapshot.state_hash:
                            raise RealCCDError("candidate repeat did not start from the parent snapshot")
                        if initial_observation_hash != manifest["observation_bytes_sha256"]:
                            raise RealCCDError("candidate repeat did not start from the parent observation")
                        progress_before = adapter.get_task_progress()
                        failure_before = dict(adapter.get_failure_signals())
                        result = adapter.step_action_chunk(
                            candidate.after_safety,
                            execution_prefix=int(config["execution_prefix"]),
                        )
                        _, final_observation_hash = _observation_hash(adapter)
                        row = {
                            "parent_index": parent_index,
                            "parent_state_id": manifest["parent_state_id"],
                            "candidate_index": candidate_index,
                            "candidate_id": candidate.candidate_id,
                            "candidate_family": candidate.family,
                            "repeat_index": repeat_index,
                            "initial_state_hash": initial_state_hash,
                            "initial_observation_hash": initial_observation_hash,
                            "initial_observation_tree_hash": initial_observation_tree_hash,
                            "final_state_hash": result.final_state_hash,
                            "final_observation_hash": final_observation_hash,
                            "final_observation_tree_hash": adapter.observation_hash(),
                            "environment_action_hash": action_array_hash(
                                candidate.after_safety.values
                            ),
                            "executed_prefix_hash": action_array_hash(
                                candidate.after_safety.values[: int(config["execution_prefix"])]
                            ),
                            "steps_executed": result.steps_executed,
                            "terminal_success": result.terminal_success,
                            "terminated": result.terminated,
                            "progress_before": progress_before,
                            "progress_after": result.progress,
                            "failure_signals_before": failure_before,
                            "failure_signals_after": dict(result.failure_signals),
                        }
                        ccd_rows.append(row)
                        parent_rows.append(row)
                        candidate_rows.append(row)
                    comparison = {
                        "parent_state_id": manifest["parent_state_id"],
                        "candidate_id": candidate.candidate_id,
                        "candidate_family": candidate.family,
                        **compare_repeat_rows(candidate_rows),
                    }
                    comparisons.append(comparison)
                reference_rows = [
                    next(
                        row
                        for row in parent_rows
                        if row["candidate_id"] == candidate.candidate_id
                        and row["repeat_index"] == 0
                    )
                    for candidate in candidates.candidates
                ]
                observation_array = np.load(
                    manifest_path.parent / "observation.npy", allow_pickle=False
                )
                parent_record = ParentStateRecord(
                    parent_state_id=manifest["parent_state_id"],
                    task_id=manifest["task_id"],
                    episode_seed=int(manifest["episode_seed"]),
                    decision_step=int(manifest["decision_step"]),
                    instruction=manifest["instruction"],
                    observation_refs=(
                        ObservationRef(
                            sensor="stable_observation_bytes",
                            path=manifest_path.parent / "observation.npy",
                            sha256=manifest["observation_hash"],
                            shape=tuple(observation_array.shape),
                            dtype=str(observation_array.dtype),
                        ),
                    ),
                    sim_state_hash=manifest["snapshot_closure_sha256"],
                )
                outcomes = tuple(
                    BranchOutcome(
                        parent_state_id=manifest["parent_state_id"],
                        candidate_id=row["candidate_id"],
                        label_mode="short_horizon",
                        terminal_success=None,
                        progress_before=float(row["progress_before"]),
                        progress_after=float(row["progress_after"]),
                        executed_prefix_length=int(row["steps_executed"]),
                        rollout_length=int(row["steps_executed"]),
                        censored=True,
                        failure_signals=dict(row["failure_signals_after"]),
                    )
                    for row in reference_rows
                )
                ccd_store.write_parent(
                    parent=parent_record,
                    candidates=candidates,
                    outcomes=outcomes,
                    lineage_id=manifest["lineage_id"],
                    debug_labels=(),
                )
            finally:
                adapter.close()

        if not comparisons or not all(row["all_exact"] for row in comparisons):
            raise RealCCDError("one or more candidate repeat comparisons are inconsistent")

        closed_parent_index = int(config["closed_loop_parent_index"])
        closed_manifest = manifests[closed_parent_index]
        closed_snapshot = snapshots[closed_parent_index]
        closed_spec = config["parents"][closed_parent_index]
        closed_steps: list[dict[str, Any]] = []
        closed_repeats: list[dict[str, Any]] = []
        adapter = _make_adapter(config, closed_spec)
        try:
            adapter.reset()
            for repeat_index in range(int(config["closed_loop_repeats"])):
                adapter.restore_state(closed_snapshot)
                _, restored_observation_hash = _observation_hash(adapter)
                if adapter.state_closure_hash() != closed_snapshot.state_hash:
                    raise RealCCDError("closed-loop repeat did not start from the parent snapshot")
                if restored_observation_hash != closed_manifest["observation_bytes_sha256"]:
                    raise RealCCDError("closed-loop repeat did not start from the parent observation")
                total_steps = 0
                decision_index = 0
                action_sequence: list[dict[str, Any]] = []
                termination_reason = "max_steps"
                while total_steps < int(config["closed_loop_max_steps"]):
                    observation_bytes, observation_hash = _observation_hash(adapter)
                    raw, post, environment, metadata = client.infer(
                        observation_bytes=observation_bytes,
                        instruction=closed_manifest["instruction"],
                        deterministic_seed=int(config["closed_loop_policy_seed"]),
                        request_id=(
                            f"f0-t3:{commit[:12]}:{closed_manifest['parent_state_id']}:"
                            f"repeat-{repeat_index}:decision-{decision_index}"
                        ),
                    )
                    if metadata["identity_sha256"] != identity_sha256:
                        raise RealCCDError("closed-loop service identity changed")
                    remaining = int(config["closed_loop_max_steps"]) - total_steps
                    prefix = min(int(config["execution_prefix"]), remaining)
                    action = ActionChunk(
                        environment,
                        service_identity.chunk_size,
                        7,
                        service_identity.action_space,
                        service_identity.normalization_id,
                    )
                    initial_state_hash = adapter.state_closure_hash()
                    result = adapter.step_action_chunk(action, execution_prefix=prefix)
                    total_steps += int(result.steps_executed)
                    _, final_observation_hash = _observation_hash(adapter)
                    step_row = {
                        "repeat_index": repeat_index,
                        "decision_index": decision_index,
                        "request_id": metadata["request_id"],
                        "request_sha256": metadata["request_sha256"],
                        "identity_sha256": metadata["identity_sha256"],
                        "policy_protocol_version": service_identity.policy_protocol_version,
                        "observation_hash": observation_hash,
                        "raw_action_hash": metadata["raw_action_hash"],
                        "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                        "environment_action_hash": metadata["environment_action_hash"],
                        "executed_prefix_hash": action_array_hash(environment[:prefix]),
                        "requested_prefix": prefix,
                        "steps_executed": result.steps_executed,
                        "cumulative_steps": total_steps,
                        "initial_state_hash": initial_state_hash,
                        "final_state_hash": result.final_state_hash,
                        "final_observation_hash": final_observation_hash,
                        "terminal_success": result.terminal_success,
                        "terminated": result.terminated,
                        "progress": result.progress,
                        "failure_signals": dict(result.failure_signals),
                    }
                    closed_steps.append(step_row)
                    action_sequence.append(
                        {
                            "raw": metadata["raw_action_hash"],
                            "postprocessed": metadata["postprocessed_action_hash"],
                            "environment": metadata["environment_action_hash"],
                            "executed_prefix": step_row["executed_prefix_hash"],
                            "steps_executed": result.steps_executed,
                        }
                    )
                    decision_index += 1
                    if result.terminated:
                        termination_reason = (
                            "terminal_success" if result.terminal_success else "environment_done"
                        )
                        break
                    if result.steps_executed <= 0:
                        raise RealCCDError("closed-loop continuation made no progress")
                _, final_observation_hash = _observation_hash(adapter)
                closed_repeats.append(
                    {
                        "repeat_index": repeat_index,
                        "terminal_success": adapter.get_terminal_success(),
                        "termination_reason": termination_reason,
                        "step_count": total_steps,
                        "decision_count": decision_index,
                        "action_sequence_hash": sha256_json(action_sequence),
                        "final_state_hash": adapter.state_closure_hash(),
                        "final_observation_hash": final_observation_hash,
                        "failure_signals": dict(adapter.get_failure_signals()),
                        "provider_call_count": decision_index,
                    }
                )
        finally:
            adapter.close()

        closed_comparison = compare_closed_loop_repeats(closed_repeats)
        if not closed_comparison["all_exact"]:
            raise RealCCDError("closed-loop terminal repeats are inconsistent")
        report = {
            "schema_version": result_schema,
            "status": pass_status,
            "ccd_schema_version": CCD_SCHEMA_VERSION,
            "rollout_mode": "closed_loop_terminal",
            "collector_git_commit": commit,
            "config_sha256": sha256_file(config_path),
            "fresh_lineage_report_sha256": sha256_file(fresh_report),
            "lineage_id": config["required_lineage_id"],
            "service_identity": service_identity.to_dict(),
            "service_identity_sha256": identity_sha256,
            "policy_protocol_version": service_identity.policy_protocol_version,
            "parent_count": len(manifests),
            "candidate_count": sum(len(value.candidates) for value in candidates_by_parent),
            "candidate_repeat_count": int(config["candidate_repeats"]),
            "ccd_repeat_row_count": len(ccd_rows),
            "ccd_comparison_count": len(comparisons),
            "ccd_all_exact": True,
            "closed_loop_parent_state_id": closed_manifest["parent_state_id"],
            "closed_loop_repeat_count": len(closed_repeats),
            "closed_loop_all_exact": True,
            "closed_loop_comparison": closed_comparison,
            "closed_loop_terminal_success": closed_repeats[0]["terminal_success"],
            "closed_loop_step_count": closed_repeats[0]["step_count"],
            "closed_loop_decision_count": closed_repeats[0]["decision_count"],
            "closed_loop_action_sequence_hash": closed_repeats[0]["action_sequence_hash"],
            "local_policy_loaded": False,
            "legacy_cache_used": False,
            "original_trajectory_cache_used": False,
            "service_started_by_collector": False,
            "critic_used": False,
        }
        _write_output(
            output,
            config=config,
            report=report,
            ccd_rows=ccd_rows,
            comparisons=comparisons,
            closed_loop_steps=closed_steps,
            closed_loop_repeats=closed_repeats,
            ccd_store=ccd_store,
            schema_version=result_schema,
        )
        return report
    except Exception:
        if ccd_temp.exists():
            shutil.rmtree(ccd_temp)
        temporary = output.with_name(f".{output.name}.tmp")
        if temporary.exists():
            shutil.rmtree(temporary)
        raise


def validate_f0_t3_output(output_dir: Path | str) -> dict[str, Any]:
    root = Path(output_dir)
    report = _load_json(root / "F0_T3_REPORT.json")
    manifest = _load_json(root / "F0_T3_MANIFEST.json")
    if not is_f0_t3_pass_status(report.get("status")) or report.get("rollout_mode") != "closed_loop_terminal":
        raise RealCCDError("F0-T3 report is not terminal PASS")
    if report.get("status") == PASS_STATUS_V3:
        if report.get("schema_version") != REAL_CCD_SCHEMA_V3:
            raise RealCCDError("F0-T3 v3 report schema mismatch")
        if report.get("policy_protocol_version") != V3_POLICY_PROTOCOL:
            raise RealCCDError("F0-T3 v3 report policy protocol mismatch")
        if report.get("legacy_cache_used") or report.get("original_trajectory_cache_used"):
            raise RealCCDError("F0-T3 v3 report used forbidden legacy cache")
    if not report.get("ccd_all_exact") or not report.get("closed_loop_all_exact"):
        raise RealCCDError("F0-T3 exact-repeat gate is not PASS")
    if report.get("ccd_repeat_row_count") != 24 or report.get("ccd_comparison_count") != 8:
        raise RealCCDError("F0-T3 fixed CCD counts differ")
    if report.get("closed_loop_repeat_count") != 3:
        raise RealCCDError("F0-T3 fixed closed-loop repeat count differs")
    for relative, expected in manifest.get("files_sha256", {}).items():
        path = root / relative
        if not path.is_file() or sha256_file(path) != expected:
            raise RealCCDError(f"F0-T3 artifact hash mismatch: {relative}")
    canonical = {
        "schema_version": manifest["schema_version"],
        "status": manifest["status"],
        "files_sha256": manifest["files_sha256"],
    }
    if sha256_json(canonical) != manifest.get("manifest_sha256"):
        raise RealCCDError("F0-T3 manifest SHA256 mismatch")
    store = CCDStore(root / "ccd_store")
    parent_dirs = sorted((store.root / "parents").glob("*"))
    if len(parent_dirs) != 2:
        raise RealCCDError("F0-T3 CCDStore parent count differs")
    for parent in parent_dirs:
        metadata = store.validate_parent(parent)
        if metadata.get("debug_labels"):
            raise RealCCDError("F0-T3 real CCD record carries debug labels")
        if metadata.get("lineage_id") != report["lineage_id"]:
            raise RealCCDError("F0-T3 CCD lineage mismatch")
    return report
