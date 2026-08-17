"""Fail-closed readiness, collection, and validation for real Fresh Lineage."""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.action.adapter import EEFDeltaAdapter
from c3g.candidates.first_round import FirstRoundConfig, generate_first_round
from c3g.candidates.safety import SafetyConfig, apply_safety_filter
from c3g.data.atomic_bundle_writer import (
    ARRAY_FILES,
    REAL_BASE_ENVIRONMENT_ACTION_FILE,
    REAL_SAFETY_ARRAY_FILES,
    AtomicBundleWriter,
)
from c3g.data.fresh_lineage import FreshLineageIdentity
from c3g.data.fresh_lineage_validator import (
    FreshLineageValidationError,
    validate_collection,
    validate_parent_bundle,
)
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.sim.libero import LiberoAdapterConfig, LiberoSimulationAdapter
from c3g.types import ActionChunk, Candidate, CandidateSet
from c3g.utils.hashing import canonical_json_bytes, sha256_file, sha256_json


REAL_BUNDLE_SCHEMA = "c3g_real_fresh_lineage_v1"
REAL_BUNDLE_SCHEMA_V3 = "c3g_real_fresh_lineage_v3"
REAL_CANDIDATE_FAMILIES = (
    "base",
    "temporal_residual",
    "structured_probe",
    "gripper_timing",
)


class RealFreshLineageError(RuntimeError):
    pass


def git_state(repo_root: Path | str) -> tuple[str, bool, str]:
    root = Path(repo_root)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if commit.returncode or status.returncode:
        raise RealFreshLineageError("git commit/status unavailable")
    return commit.stdout.strip(), not bool(status.stdout.strip()), status.stdout


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise RealFreshLineageError(f"required JSON artifact missing: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RealFreshLineageError(f"JSON artifact must be an object: {path}")
    return value


def validate_registered_real_config(config: Mapping[str, Any]) -> None:
    frozen = {
        "suite": "libero_spatial",
        "task_id": 0,
        "parent_count": 2,
        "candidate_count": 4,
        "execution_prefix": 20,
        "observation_size": 64,
        "renderer_offsamples": 0,
    }
    for field, expected in frozen.items():
        if config.get(field) != expected:
            raise RealFreshLineageError(
                f"registered real collection field changed: {field}={config.get(field)!r}"
            )
    if config.get("episode_indices") != [0, 1]:
        raise RealFreshLineageError("episode_indices must remain [0, 1]")
    if config.get("environment_seeds") != [20260713, 20260714]:
        raise RealFreshLineageError("environment_seeds are not frozen")
    if config.get("base_policy_seed") != 0:
        raise RealFreshLineageError("base_policy_seed must remain 0")
    if config.get("candidate_generation_seed") != 0:
        raise RealFreshLineageError("candidate_generation_seed must remain 0")
    if tuple(config.get("candidate_families", ())) != REAL_CANDIDATE_FAMILIES:
        raise RealFreshLineageError("candidate families are not frozen")
    expected_generator = {
        "temporal_scale": 0.04,
        "pose_scale": 0.03,
        "gripper_shift_steps": -2,
    }
    if config.get("first_round_generator") != expected_generator:
        raise RealFreshLineageError("first-round generator parameters are not frozen")
    if config.get("device") != "cpu":
        raise RealFreshLineageError("real collection device must be cpu")
    required_protocol = config.get("required_policy_protocol_version")
    if required_protocol is not None:
        if required_protocol != "c3g_frozen_policy_v3":
            raise RealFreshLineageError("migration collection requires frozen policy v3")
        if config.get("output_dir") != "outputs/real_fresh_lineage_smoke_v3":
            raise RealFreshLineageError("v3 output directory is not frozen")
        if config.get("service_preflight_report") != (
            "outputs/f0_r2_v3_migration/r2_t3_action_gate/identity_preflight.json"
        ):
            raise RealFreshLineageError("v3 identity preflight artifact is not frozen")
        if config.get("service_determinism_report") != (
            "outputs/f0_r2_v3_migration/r2_t3_action_gate/standard_observation_validation.json"
        ):
            raise RealFreshLineageError("v3 action determinism artifact is not frozen")
        required_identity = str(config.get("required_policy_identity_sha256", ""))
        if len(required_identity) != 64:
            raise RealFreshLineageError("v3 policy identity SHA256 is missing")
        forbidden = config.get("forbidden_lineage_ids")
        if not isinstance(forbidden, list) or not forbidden:
            raise RealFreshLineageError("v3 collection must forbid the v2 lineage ID")


def assess_real_collection_readiness(
    *, config_path: Path | str, repo_root: Path | str
) -> dict[str, Any]:
    path = Path(config_path).resolve()
    root = Path(repo_root).resolve()
    config = _load_json(path)
    checks: list[dict[str, Any]] = []
    try:
        validate_registered_real_config(config)
        checks.append({"name": "frozen_collection_config", "status": "PASS"})
    except RealFreshLineageError as exc:
        return {
            "status": "REAL_COLLECTION_CONFIG_FAIL",
            "collection_authorized": False,
            "reason": str(exc),
            "checks": checks,
        }

    commit, clean, porcelain = git_state(root)
    checks.append(
        {
            "name": "clean_git_commit",
            "status": "PASS" if clean else "FAIL",
            "collector_git_commit": commit,
            "porcelain": porcelain.splitlines(),
        }
    )
    if not clean:
        return {
            "status": "BLOCKED_DIRTY_GIT",
            "collection_authorized": False,
            "reason": "real collection requires a clean committed worktree",
            "checks": checks,
        }

    restore_manifest_path = root / str(config["restore_manifest"])
    restore_report_path = root / str(config["restore_report"])
    try:
        restore_manifest = _load_json(restore_manifest_path)
        restore_report = _load_json(restore_report_path)
        restore_ok = (
            restore_manifest.get("status") == "REAL_RESTORE_PASS"
            and restore_manifest.get("formal_fresh_lineage_authorized") is True
            and restore_report.get("status") == "REAL_RESTORE_PASS"
            and restore_report.get("all_comparisons_exact") is True
            and restore_manifest.get("manifest_sha256")
            == config.get("required_restore_manifest_sha256")
            and sha256_file(restore_report_path)
            == restore_manifest.get("files_sha256", {}).get(restore_report_path.name)
        )
    except (RealFreshLineageError, OSError, KeyError, TypeError) as exc:
        restore_ok = False
        restore_manifest = {"error": str(exc)}
    checks.append(
        {
            "name": "real_restore_gate",
            "status": "PASS" if restore_ok else "FAIL",
            "manifest_sha256": restore_manifest.get("manifest_sha256"),
        }
    )
    if not restore_ok:
        return {
            "status": "REAL_RESTORE_REQUIRED",
            "collection_authorized": False,
            "reason": "registered REAL_RESTORE_PASS artifact did not validate",
            "checks": checks,
        }

    preflight = _load_json(root / str(config["service_preflight_report"]))
    determinism = _load_json(root / str(config["service_determinism_report"]))
    required_protocol = config.get("required_policy_protocol_version")
    if required_protocol == "c3g_frozen_policy_v3":
        preflight_identity = preflight.get("identity")
        preflight_identity_sha = (
            sha256_json(preflight_identity)
            if isinstance(preflight_identity, Mapping)
            else None
        )
        exact = determinism.get("exact_across_repeats")
        service_ok = (
            preflight.get("status") == "EXTERNAL_POLICY_IDENTITY_PASS"
            and preflight.get("service_available") is True
            and determinism.get("status") == "C3G_POLICY_SERVICE_V3_PREFLIGHT_PASS"
            and determinism.get("all_contract_checks") is True
            and isinstance(exact, Mapping)
            and all(bool(value) for value in exact.values())
            and preflight_identity_sha == determinism.get("identity_sha256")
            and preflight_identity_sha == config.get("required_policy_identity_sha256")
            and preflight_identity.get("policy_protocol_version") == required_protocol
        )
    else:
        service_ok = (
            preflight.get("status")
            in {"EXTERNAL_POLICY_SERVICE_PASS", "C3G_POLICY_SERVICE_V2_PREFLIGHT_PASS"}
            and preflight.get("collection_authorized") is True
            and determinism.get("status") == "EXTERNAL_POLICY_SERVICE_PASS"
            and determinism.get("collection_authorized") is True
            and preflight.get("identity_sha256") == determinism.get("identity_sha256")
        )
    checks.append(
        {
            "name": "external_policy_identity_and_determinism",
            "status": "PASS" if service_ok else "BLOCKED",
            "preflight_status": preflight.get("status"),
            "determinism_status": determinism.get("status"),
        }
    )
    if not service_ok:
        return {
            "status": "BLOCKED_SERVICE_REQUIRED",
            "collection_authorized": False,
            "reason": "user-managed external policy service identity/determinism gate is not PASS",
            "checks": checks,
            "collector_git_commit": commit,
            "real_restore_pass": True,
            "local_policy_loaded": False,
            "service_started_by_collector": False,
        }

    output = root / str(config["output_dir"])
    output_ok = not output.exists() or bool(config.get("resume", False))
    checks.append(
        {
            "name": "atomic_output_precondition",
            "status": "PASS" if output_ok else "FAIL",
            "output_exists": output.exists(),
            "resume": bool(config.get("resume", False)),
        }
    )
    if not output_ok:
        return {
            "status": "REAL_COLLECTION_OUTPUT_EXISTS",
            "collection_authorized": False,
            "reason": "output exists and resume is not explicitly enabled",
            "checks": checks,
        }
    checks.append(
        {
            "name": "observation_and_request_hash_consistency",
            "status": "PENDING_ATOMIC_COLLECTION",
        }
    )
    return {
        "status": "REAL_COLLECTION_READY",
        "collection_authorized": True,
        "collector_git_commit": commit,
        "config_sha256": sha256_file(path),
        "checks": checks,
        "local_policy_loaded": False,
        "service_started_by_collector": False,
    }


def stable_observation_bytes(observation: Mapping[str, Any]) -> bytes:
    encoded: dict[str, Any] = {}
    for key in sorted(observation):
        array = np.ascontiguousarray(np.asarray(observation[key]))
        encoded[str(key)] = {
            "dtype": array.dtype.str,
            "shape": list(array.shape),
            "bytes_base64": base64.b64encode(array.tobytes()).decode("ascii"),
        }
    return canonical_json_bytes(encoded)


def stable_snapshot_bytes(payload: Mapping[str, np.ndarray]) -> bytes:
    encoded: dict[str, Any] = {}
    for key in sorted(payload):
        array = np.ascontiguousarray(np.asarray(payload[key]))
        encoded[key] = {
            "dtype": array.dtype.str,
            "shape": list(array.shape),
            "bytes_base64": base64.b64encode(array.tobytes()).decode("ascii"),
        }
    return canonical_json_bytes(encoded)


def action_array_hash(array: np.ndarray) -> str:
    value = np.ascontiguousarray(array, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def validate_real_collection(
    collection_root: Path | str,
    *,
    parent_count: int = 2,
    candidate_count: int = 4,
    required_policy_protocol_version: str | None = None,
    forbidden_lineage_ids: tuple[str, ...] = (),
) -> dict[str, Any]:
    root = Path(collection_root)
    generic = validate_collection(root, strict=True)
    manifests = []
    for manifest_path in sorted((root / "bundles").glob("*/bundle_manifest.json")):
        manifest = validate_parent_bundle(manifest_path.parent)
        protocol = manifest.get("policy_protocol_version")
        expected_schema = (
            REAL_BUNDLE_SCHEMA_V3
            if protocol == "c3g_frozen_policy_v3"
            else REAL_BUNDLE_SCHEMA
        )
        if manifest.get("real_bundle_schema") != expected_schema:
            raise FreshLineageValidationError("real bundle schema/protocol mismatch")
        if protocol not in {"c3g_frozen_policy_v2", "c3g_frozen_policy_v3"}:
            raise FreshLineageValidationError("real bundle requires frozen policy v2 or v3")
        if (
            required_policy_protocol_version is not None
            and protocol != required_policy_protocol_version
        ):
            raise FreshLineageValidationError("real bundle policy protocol mismatch")
        if manifest.get("policy_action_count") != 1:
            raise FreshLineageValidationError("real bundle must contain exactly one base policy action")
        for field in (
            "response_schema_version",
            "environment_action_transform_id",
            "environment_action_transform_hash",
        ):
            if not manifest.get(field):
                raise FreshLineageValidationError(f"policy lineage identity incomplete: {field}")
        for field, filename in REAL_SAFETY_ARRAY_FILES.items():
            path = manifest_path.parent / filename
            if not path.is_file() or sha256_file(path) != manifest.get(field):
                raise FreshLineageValidationError(f"real safety file mismatch: {field}")
        base_field = "base_environment_action_chunk_hash"
        base_filename = REAL_BASE_ENVIRONMENT_ACTION_FILE[base_field]
        base_path = manifest_path.parent / base_filename
        if not base_path.is_file() or sha256_file(base_path) != manifest.get(base_field):
            raise FreshLineageValidationError("base environment action file mismatch")
        base_environment = np.load(base_path, allow_pickle=False)
        before = np.load(
            manifest_path.parent
            / REAL_SAFETY_ARRAY_FILES["before_safety_action_chunk_hash"],
            allow_pickle=False,
        )
        after = np.load(
            manifest_path.parent
            / REAL_SAFETY_ARRAY_FILES["after_safety_action_chunk_hash"],
            allow_pickle=False,
        )
        executed = np.load(
            manifest_path.parent / ARRAY_FILES["executed_action_prefix_hash"],
            allow_pickle=False,
        )
        raw = np.load(
            manifest_path.parent / ARRAY_FILES["raw_action_chunk_hash"],
            allow_pickle=False,
        )
        post = np.load(
            manifest_path.parent / ARRAY_FILES["postprocessed_action_chunk_hash"],
            allow_pickle=False,
        )
        if not np.array_equal(base_environment, before[0]):
            raise FreshLineageValidationError("base environment action is not candidate index 0")
        candidate_lineage = manifest.get("candidate_lineage")
        if not isinstance(candidate_lineage, list) or len(candidate_lineage) != candidate_count:
            raise FreshLineageValidationError("candidate lineage row count mismatch")
        families = tuple(row.get("transform_family") for row in candidate_lineage)
        if families != REAL_CANDIDATE_FAMILIES:
            raise FreshLineageValidationError("candidate family order mismatch")
        lineage_fields = {
            "base_environment_action_hash",
            "transform_family",
            "transform_parameters",
            "before_safety_hash",
            "after_safety_hash",
            "executed_prefix_hash",
        }
        if any(
            not lineage_fields.issubset(row)
            or any(row.get(field) in (None, "", "UNKNOWN") for field in lineage_fields)
            for row in candidate_lineage
        ):
            raise FreshLineageValidationError("candidate lineage metadata incomplete")
        base_action_hash = action_array_hash(base_environment)
        if manifest.get("base_environment_action_hash") != base_action_hash:
            raise FreshLineageValidationError("base environment array hash mismatch")
        if manifest.get("base_raw_action_hash") != action_array_hash(raw[0]):
            raise FreshLineageValidationError("base raw action hash mismatch")
        if manifest.get("base_postprocessed_action_hash") != action_array_hash(post[0]):
            raise FreshLineageValidationError("base postprocessed action hash mismatch")
        for index, row in enumerate(candidate_lineage):
            if row["base_environment_action_hash"] != base_action_hash:
                raise FreshLineageValidationError("candidate base environment hash mismatch")
            if row["before_safety_hash"] != action_array_hash(before[index]):
                raise FreshLineageValidationError("candidate before-safety hash mismatch")
            if row["after_safety_hash"] != action_array_hash(after[index]):
                raise FreshLineageValidationError("candidate after-safety hash mismatch")
            if row["executed_prefix_hash"] != action_array_hash(executed[index]):
                raise FreshLineageValidationError("candidate executed-prefix hash mismatch")
        required = (
            "observation_bytes_sha256",
            "snapshot_closure_sha256",
            "policy_request_sha256",
            "policy_identity_sha256",
            "instruction",
            "environment_identity",
            "restore_gate_manifest_sha256",
        )
        if any(not manifest.get(field) for field in required):
            raise FreshLineageValidationError("real provenance metadata incomplete")
        manifests.append(manifest)
    if len(manifests) != parent_count:
        raise FreshLineageValidationError("real parent count mismatch")
    if any(int(item["candidate_count"]) != candidate_count for item in manifests):
        raise FreshLineageValidationError("real per-parent candidate count mismatch")
    if generic["mock_policy"] or generic["debug_only"] or generic["not_for_paper"]:
        raise FreshLineageValidationError("real collection carries mock/debug labels")
    if any(lineage_id in set(forbidden_lineage_ids) for lineage_id in generic["lineage_ids"]):
        raise FreshLineageValidationError("forbidden historical lineage ID reused")
    protocols = {item["policy_protocol_version"] for item in manifests}
    if len(protocols) != 1:
        raise FreshLineageValidationError("real collection mixes policy protocols")
    protocol = next(iter(protocols))
    return {
        **generic,
        "schema_version": (
            REAL_BUNDLE_SCHEMA_V3
            if protocol == "c3g_frozen_policy_v3"
            else REAL_BUNDLE_SCHEMA
        ),
        "status": (
            "REAL_FRESH_LINEAGE_V3_PASS"
            if protocol == "c3g_frozen_policy_v3"
            else "REAL_FRESH_LINEAGE_PASS"
        ),
        "policy_protocol_version": protocol,
        "real_parent_count": len(manifests),
        "real_candidate_count": sum(int(item["candidate_count"]) for item in manifests),
        "observation_request_hash_consistent": True,
        "local_policy_loaded": False,
    }


def collect_real_fresh_lineage(
    *, config_path: Path | str, repo_root: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    config_path = Path(config_path).resolve()
    config = _load_json(config_path)
    readiness = assess_real_collection_readiness(config_path=config_path, repo_root=root)
    if not readiness.get("collection_authorized"):
        return readiness
    output = root / str(config["output_dir"])
    if output.exists() and config.get("resume"):
        return validate_real_collection(output)
    temporary = output.with_name(f".{output.name}.tmp")
    if temporary.exists():
        shutil.rmtree(temporary)
    service_raw = _load_json(root / str(config["service_config"]))
    service_config = ExternalPolicyServiceConfig.from_mapping(service_raw)
    client = ExternalPolicyServiceClient(service_config)
    service_identity = client.identity()
    required_protocol = config.get("required_policy_protocol_version")
    required_identity_sha = config.get("required_policy_identity_sha256")
    if (
        required_protocol is not None
        and service_identity.policy_protocol_version != required_protocol
    ):
        raise RealFreshLineageError("live policy protocol differs from registered v3 config")
    if (
        required_identity_sha is not None
        and sha256_json(service_identity.to_dict()) != required_identity_sha
    ):
        raise RealFreshLineageError("live policy identity hash differs from registered v3 config")
    collector_commit = readiness["collector_git_commit"]
    writer = AtomicBundleWriter(temporary)
    lineage: FreshLineageIdentity | None = None
    try:
        for parent_index, (episode_index, environment_seed) in enumerate(
            zip(config["episode_indices"], config["environment_seeds"], strict=True)
        ):
            adapter = LiberoSimulationAdapter(
                LiberoAdapterConfig(
                    suite=config["suite"],
                    task_id=int(config["task_id"]),
                    episode_index=int(episode_index),
                    seed=int(environment_seed),
                    observation_size=int(config["observation_size"]),
                    settle_steps=int(config["settle_steps"]),
                    renderer_offsamples=int(config["renderer_offsamples"]),
                )
            )
            try:
                observation = adapter.reset()
                snapshot = adapter.save_state()
                observation_bytes = stable_observation_bytes(observation)
                observation_sha = hashlib.sha256(observation_bytes).hexdigest()
                snapshot_bytes = stable_snapshot_bytes(snapshot.closure.payload)
                environment = adapter.environment_identity
                if lineage is None:
                    lineage = FreshLineageIdentity(
                        checkpoint_revision=service_identity.policy_checkpoint_revision,
                        checkpoint_immutable_hash=service_identity.policy_checkpoint_hash,
                        preprocessor_hash=service_identity.preprocessor_hash,
                        postprocessor_hash=service_identity.postprocessor_hash,
                        normalization_id=service_identity.normalization_id,
                        policy_provider_type="external_http_user_managed",
                        policy_endpoint_identity=sha256_json(service_identity.to_dict()),
                        policy_protocol_version=service_identity.policy_protocol_version,
                        action_space=service_identity.action_space,
                        chunk_size=service_identity.chunk_size,
                        execution_prefix=int(config["execution_prefix"]),
                        environment_versions={
                            "LIBERO": environment["libero_version"],
                            "robosuite": environment["robosuite_version"],
                            "mujoco": environment["mujoco_version"],
                        },
                        collector_code_commit=collector_commit,
                        collector_config_hash=sha256_file(config_path),
                        response_schema_version=service_identity.response_schema_version,
                        environment_action_transform_id=(
                            service_identity.environment_action_transform_id
                        ),
                        environment_action_transform_hash=(
                            service_identity.environment_action_transform_hash
                        ),
                    )
                parent_id = f"real-{config['suite']}-t{config['task_id']}-e{episode_index}-s{environment_seed}"
                raw, post, base_environment, metadata = client.infer(
                    observation_bytes=observation_bytes,
                    instruction=adapter.task_instruction,
                    deterministic_seed=int(config["base_policy_seed"]),
                    request_id=f"{parent_id}:base-policy",
                )
                if metadata["observation_hash"] != observation_sha:
                    raise RealFreshLineageError("observation/request hash mismatch")
                action_adapter = EEFDeltaAdapter(0.01, 0.1)
                base_chunk = ActionChunk(
                    values=base_environment,
                    horizon=lineage.chunk_size,
                    action_dim=7,
                    action_space=lineage.action_space,
                    normalization_id=lineage.normalization_id,
                )
                action_adapter.validate(base_chunk)
                generator_raw = config["first_round_generator"]
                generated = generate_first_round(
                    base_chunk,
                    parent_state_id=parent_id,
                    seed=int(config["candidate_generation_seed"]),
                    config=FirstRoundConfig(
                        candidate_count=4,
                        temporal_scale=float(generator_raw["temporal_scale"]),
                        pose_scale=float(generator_raw["pose_scale"]),
                        gripper_shift_steps=int(generator_raw["gripper_shift_steps"]),
                    ),
                )
                before_array = np.stack(
                    [item.before_safety.values for item in generated.candidates]
                )
                filtered = apply_safety_filter(
                    generated,
                    SafetyConfig(max_action_abs=1.0, max_step_delta_norm=2.0),
                )
                if any(not item.valid for item in filtered.candidate_set.candidates):
                    raise RealFreshLineageError(
                        f"real policy candidate failed safety: {filtered.reason_counts}"
                    )
                after_array = np.stack(
                    [item.after_safety.values for item in filtered.candidate_set.candidates]
                )
                base_environment_hash = action_array_hash(base_environment)
                if base_environment_hash != metadata["environment_action_hash"]:
                    raise RealFreshLineageError("base environment action hash mismatch")
                candidate_lineage = []
                for item in filtered.candidate_set.candidates:
                    if item.after_safety is None:
                        raise RealFreshLineageError("valid candidate missing after-safety action")
                    candidate_lineage.append(
                        {
                            "candidate_id": item.candidate_id,
                            "base_environment_action_hash": base_environment_hash,
                            "transform_family": item.family,
                            "transform_parameters": dict(item.parameters),
                            "before_safety_hash": action_array_hash(item.before_safety.values),
                            "after_safety_hash": action_array_hash(item.after_safety.values),
                            "executed_prefix_hash": action_array_hash(
                                item.after_safety.values[: lineage.execution_prefix]
                            ),
                        }
                    )
                request_sha = sha256_json([metadata["request_sha256"]])
                writer.write_parent_bundle(
                    identity=lineage,
                    task_id=f"{config['suite']}:{config['task_id']}",
                    episode_seed=int(environment_seed),
                    decision_step=0,
                    parent_state_id=parent_id,
                    snapshot=np.frombuffer(snapshot_bytes, dtype=np.uint8),
                    observation=np.frombuffer(observation_bytes, dtype=np.uint8),
                    raw_actions=raw[None, ...],
                    postprocessed_actions=post[None, ...],
                    executed_prefix=after_array[:, : lineage.execution_prefix],
                    before_safety_actions=before_array,
                    after_safety_actions=after_array,
                    base_environment_action=base_environment,
                    extra_metadata={
                        "real_bundle_schema": (
                            REAL_BUNDLE_SCHEMA_V3
                            if service_identity.policy_protocol_version
                            == "c3g_frozen_policy_v3"
                            else REAL_BUNDLE_SCHEMA
                        ),
                        "observation_bytes_sha256": observation_sha,
                        "snapshot_closure_sha256": snapshot.state_hash,
                        "policy_request_sha256": request_sha,
                        "policy_request_rows": [metadata],
                        "base_candidate_index": 0,
                        "base_raw_action_hash": metadata["raw_action_hash"],
                        "base_postprocessed_action_hash": metadata[
                            "postprocessed_action_hash"
                        ],
                        "base_environment_action_hash": base_environment_hash,
                        "candidate_lineage": candidate_lineage,
                        "policy_identity_sha256": sha256_json(service_identity.to_dict()),
                        "instruction": adapter.task_instruction,
                        "environment_identity": environment,
                        "restore_gate_manifest_sha256": config[
                            "required_restore_manifest_sha256"
                        ],
                        "safety_reason_counts": filtered.reason_counts,
                    },
                    debug_labels=(),
                )
            finally:
                adapter.close()
        report = validate_real_collection(
            temporary,
            parent_count=int(config["parent_count"]),
            candidate_count=int(config["candidate_count"]),
            required_policy_protocol_version=config.get(
                "required_policy_protocol_version"
            ),
            forbidden_lineage_ids=tuple(config.get("forbidden_lineage_ids", ())),
        )
        report["collector_git_commit"] = collector_commit
        report["config_sha256"] = sha256_file(config_path)
        (temporary / "REAL_FRESH_LINEAGE_REPORT.json").write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        temporary.replace(output)
        return report
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
