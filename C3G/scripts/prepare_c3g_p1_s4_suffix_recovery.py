#!/usr/bin/env python3
"""Lock the 1278-prefix and prepare one exact 18-branch S4 suffix recovery."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
FORMAL = CONTROL / "s4_formal_execution"
RECOVERY = P1 / "p1_r6r2_s4_suffix_recovery_v1"
ORDER = AUTHORITY / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
CANDIDATES = AUTHORITY / "P1_S4_CANDIDATE_CONTRACT.jsonl"
FAILURE = CONTROL / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json"
OLD_AUTH = CONTROL / "P1_S4_FORMAL_EXECUTION_AUTHORIZATION.json"
OLD_T0 = CONTROL / "P1_S4_FORMAL_EXECUTION_T0.json"
OLD_PREFLIGHT = CONTROL / "P1_S4_FORMAL_PREFLIGHT.json"
BLIND_VIEW = P1 / "p1_t5_r3_blind_view_v1/blind_view.json"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
PREFIX = 1278
TOTAL = 1296


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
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


def expected_path(coordinate: dict, inventory: dict[str, dict], root: Path = FORMAL) -> Path:
    row = int(inventory[coordinate["parent_id"]]["synthetic_row"])
    return root / "branches/oc" / f"row-{row:02d}" / f"candidate-{int(coordinate['candidate_id']):02d}" / f"repeat-{int(coordinate['repeat_id'])}"


def expected_branch_id(coordinate: dict, inventory: dict[str, dict]) -> str:
    row = int(inventory[coordinate["parent_id"]]["synthetic_row"])
    return f"oc-row-{row:02d}-candidate-{int(coordinate['candidate_id']):02d}-repeat-{int(coordinate['repeat_id'])}"


def audit_manifest(directory: Path, branch_id: str) -> tuple[str, int]:
    path = directory / "branch_manifest.json"
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f"missing or symlink manifest: {path}")
    manifest = load(path)
    if set(manifest) != {"schema_version", "status", "branch_id", "files_sha256", "manifest_sha256"}:
        raise RuntimeError(f"manifest schema drift: {path}")
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    if not (
        manifest["schema_version"] == "c3g_f6_r2_branch_manifest_v1"
        and manifest["status"] == "COMPLETE"
        and manifest["branch_id"] == branch_id
        and manifest["manifest_sha256"] == sha256_json(canonical)
        and set(manifest["files_sha256"]) == {"branch_summary.json", "launcher.json", "provider_rows.jsonl", "stderr.log", "stdout.log", "step_rows.jsonl"}
    ):
        raise RuntimeError(f"manifest identity drift: {path}")
    total_bytes = 0
    for name, expected in manifest["files_sha256"].items():
        item = directory / name
        if item.is_symlink() or not item.is_file() or sha256_file(item) != expected:
            raise RuntimeError(f"registered file drift: {item}")
        total_bytes += item.stat().st_size
    launcher = load(directory / "launcher.json")
    if not (
        launcher["branch_id"] == branch_id
        and launcher["launcher_exit_code"] == 0
        and launcher["python_runner_complete"] is True
        and launcher["automatic_retry"] is False
    ):
        raise RuntimeError(f"launcher drift: {directory}")
    return manifest["manifest_sha256"], total_bytes


class CachedIdentityClient(ExternalPolicyServiceClient):
    def identity(self):  # type: ignore[override]
        if self.config.expected_identity is None:
            raise RuntimeError("missing expected identity")
        return self.config.expected_identity


def get_json(url: str, timeout: float) -> tuple[bytes, dict, float]:
    started = time.monotonic()
    with urlopen(Request(url, method="GET"), timeout=timeout) as response:
        raw = response.read()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError("service response not object")
    return raw, value, time.monotonic() - started


def service_equivalence() -> dict:
    config_path = ROOT / "configs/external_policy_identity.json"
    config_raw = load(config_path)
    config = ExternalPolicyServiceConfig.from_mapping(config_raw)
    if float(config_raw["timeout_seconds"]) != 120.0:
        raise RuntimeError("frozen timeout drift")
    fixed = load(BLIND_VIEW)["service_contract"]["fixed_probe"]
    observation_path = ROOT / fixed["observation_file"]
    observation = observation_path.read_bytes()
    if hashlib.sha256(observation).hexdigest() != fixed["observation_sha256"]:
        raise RuntimeError("fixed observation drift")
    health_rows, identity_rows, action_rows = [], [], []
    for index in range(3):
        raw, value, elapsed = get_json(config.base_url + config.health_path, config.timeout_seconds)
        exact = value.get("status") == "healthy" and value.get("policy_loaded") is True and value.get("service_started_by_c3g") is False and value.get("policy_protocol_version") == "c3g_frozen_policy_v3"
        health_rows.append({"index": index, "elapsed_seconds": elapsed, "response_bytes_sha256": hashlib.sha256(raw).hexdigest(), "pid": value.get("pid"), "exact": exact})
        if not exact:
            raise RuntimeError(f"health mismatch {index}")
    for index in range(3):
        raw, value, elapsed = get_json(config.base_url + config.identity_path, config.timeout_seconds)
        digest = sha256_json(value)
        exact = value == config_raw["expected_identity"] and digest == EXPECTED_SERVICE
        identity_rows.append({"index": index, "elapsed_seconds": elapsed, "response_bytes_sha256": hashlib.sha256(raw).hexdigest(), "identity_sha256": digest, "exact": exact})
        if not exact:
            raise RuntimeError(f"identity mismatch {index}")
    client = CachedIdentityClient(config)
    for index in range(3):
        started = time.monotonic()
        _, _, _, metadata = client.infer(observation_bytes=observation, instruction=fixed["instruction"], deterministic_seed=int(fixed["deterministic_seed"]), request_id=f"c3g-p1-s4-suffix-recovery-fixed-probe-{index}")
        exact = metadata["raw_action_hash"] == fixed["raw_action_hash"] and metadata["postprocessed_action_hash"] == fixed["postprocessed_action_hash"] and metadata["environment_action_hash"] == fixed["environment_action_hash"] and metadata["identity_sha256"] == EXPECTED_SERVICE and metadata["observation_hash"] == fixed["observation_sha256"]
        action_rows.append({"index": index, "elapsed_seconds": time.monotonic() - started, "raw_action_hash": metadata["raw_action_hash"], "postprocessed_action_hash": metadata["postprocessed_action_hash"], "environment_action_hash": metadata["environment_action_hash"], "identity_sha256": metadata["identity_sha256"], "observation_hash": metadata["observation_hash"], "exact": exact})
        if not exact:
            raise RuntimeError(f"fixed action mismatch {index}")
    return {"schema_version": "c3g_p1_s4_suffix_service_equivalence_v1", "status": "P1_S4_SUFFIX_SERVICE_EQUIVALENCE_PASS", "created_at_utc": datetime.now(timezone.utc).isoformat(), "timeout_seconds": 120.0, "health_rows": health_rows, "identity_rows": identity_rows, "fixed_action_rows": action_rows, "health_pass_count": 3, "identity_pass_count": 3, "fixed_action_pass_count": 3, "identity_bytes_exact": len({x["response_bytes_sha256"] for x in identity_rows}) == 1, "fixed_action_hashes_exact": len({(x["raw_action_hash"], x["postprocessed_action_hash"], x["environment_action_hash"]) for x in action_rows}) == 1, "service_started_by_c3g": False, "local_policy_loaded": False, "simulator_resets": 0, "env_steps": 0, "formal_provider_requests": 0, "fixed_probe_provider_requests": 3, "automatic_retry": False, "source_sha256": {"config": sha256_file(config_path), "blind_view": sha256_file(BLIND_VIEW), "fixed_observation": fixed["observation_sha256"], "fixed_probe_authority": fixed["authority_sha256"]}}


def main() -> int:
    if RECOVERY.exists():
        raise SystemExit("P1_S4_SUFFIX_RECOVERY_OUTPUT_NOT_FRESH")
    RECOVERY.mkdir()
    order = rows(ORDER)
    inventory_rows = rows(INVENTORY)
    inventory = {row["formal_parent_id"]: row for row in inventory_rows}
    failure = load(FAILURE)
    failure_exact = failure["status"] == "P1_S4_INFRASTRUCTURE_HARD_STOP" and failure["completed_prefix_branches"] == PREFIX and failure["error_type"] == "ExternalPolicyServiceUnavailable" and failure["incomplete_branch_excluded"] is True and failure["automatic_retry"] is False and failure["scientific_outcome_inspection"] == 0 and failure["failure_sha256"] == sha256_json({k: v for k, v in failure.items() if k != "failure_sha256"})
    if not failure_exact or len(order) != TOTAL or len(inventory_rows) != 54 or len(rows(CANDIDATES)) != 432:
        raise SystemExit("P1_S4_SUFFIX_RECOVERY_AUTHORITY_INVALID")
    registry, opaque_bytes = [], 0
    for coordinate in order[:PREFIX]:
        directory = expected_path(coordinate, inventory)
        digest, count = audit_manifest(directory, expected_branch_id(coordinate, inventory))
        registry.append({"execution_index": int(coordinate["execution_index"]), "formal_branch_id": coordinate["branch_id"], "relative_manifest": str((directory / "branch_manifest.json").relative_to(ROOT)), "manifest_sha256": sha256_file(directory / "branch_manifest.json"), "manifest_self_hash": digest})
        opaque_bytes += count
    observed_manifests = sorted((FORMAL / "branches").rglob("branch_manifest.json"))
    if len(observed_manifests) != PREFIX or {str(path.relative_to(ROOT)) for path in observed_manifests} != {row["relative_manifest"] for row in registry}:
        raise SystemExit("P1_S4_PREFIX_MANIFEST_SET_INVALID")
    for coordinate in order[PREFIX:]:
        if (expected_path(coordinate, inventory) / "branch_manifest.json").exists():
            raise SystemExit("P1_S4_SUFFIX_ALREADY_PRESENT")
    failed_dirs = sorted(path for path in FORMAL.rglob("*.failed") if path.is_dir())
    expected_failed = expected_path(order[PREFIX], inventory).with_name(f".repeat-{int(order[PREFIX]['repeat_id'])}.p1-s4.tmp.failed")
    if failed_dirs != [expected_failed]:
        raise SystemExit("P1_S4_INCOMPLETE_FAILURE_SCENE_INVALID")
    atomic_jsonl(RECOVERY / "P1_S4_PREFIX_1278_MANIFEST_REGISTRY.jsonl", registry)
    prefix_audit = {"schema_version": "c3g_p1_s4_prefix_reuse_audit_v1", "status": "P1_S4_PREFIX_EXACT_REUSE_PASS_1278_OF_1278", "completed_prefix": PREFIX, "expected_total": TOTAL, "coordinates_exact": True, "manifests_exact": PREFIX, "atomic_complete": PREFIX, "incomplete_branch_excluded": True, "opaque_registered_file_bytes_hashed": opaque_bytes, "scientific_outcome_fields_read": 0, "automatic_retry": False, "registry_sha256": sha256_file(RECOVERY / "P1_S4_PREFIX_1278_MANIFEST_REGISTRY.jsonl"), "source_sha256": {"failure_lock": sha256_file(FAILURE), "order": sha256_file(ORDER), "inventory": sha256_file(INVENTORY), "candidate_contract": sha256_file(CANDIDATES), "old_authorization": sha256_file(OLD_AUTH), "old_t0": sha256_file(OLD_T0), "old_preflight": sha256_file(OLD_PREFLIGHT)}}
    prefix_audit["audit_sha256"] = sha256_json(prefix_audit)
    atomic_json(RECOVERY / "P1_S4_PREFIX_1278_EXACT_REUSE_AUDIT.json", prefix_audit)
    service = service_equivalence()
    service["report_sha256"] = sha256_json(service)
    atomic_json(RECOVERY / "P1_S4_SUFFIX_SERVICE_EQUIVALENCE.json", service)
    suffix = order[PREFIX:]
    atomic_jsonl(RECOVERY / "P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl", suffix)
    authorization = {"schema_version": "c3g_p1_s4_suffix_recovery_authorization_v1", "status": "P1_S4_SUFFIX_18_EXPLICITLY_AUTHORIZED", "user_authorization_verbatim": "继续完成S4", "read_only_prefix_branches": PREFIX, "new_suffix_branches": len(suffix), "first_suffix_coordinate": suffix[0], "last_suffix_coordinate": suffix[-1], "failed_incomplete_branch_reuse": 0, "automatic_retry": False, "candidate_or_protocol_mutation": 0, "source_sha256": {"failure_lock": sha256_file(FAILURE), "prefix_audit": sha256_file(RECOVERY / "P1_S4_PREFIX_1278_EXACT_REUSE_AUDIT.json"), "prefix_registry": sha256_file(RECOVERY / "P1_S4_PREFIX_1278_MANIFEST_REGISTRY.jsonl"), "service_equivalence": sha256_file(RECOVERY / "P1_S4_SUFFIX_SERVICE_EQUIVALENCE.json"), "suffix_order": sha256_file(RECOVERY / "P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl"), "full_order": sha256_file(ORDER), "inventory": sha256_file(INVENTORY), "candidate_contract": sha256_file(CANDIDATES), "formal_runner": sha256_file(ROOT / "scripts/run_c3g_p1_s4_formal_1296.py")}}
    authorization["authorization_sha256"] = sha256_json(authorization)
    atomic_json(RECOVERY / "P1_S4_SUFFIX_RECOVERY_AUTHORIZATION.json", authorization)
    t0 = {"schema_version": "c3g_p1_s4_suffix_recovery_t0_v1", "status": "P1_S4_PREFIX_1278_REUSE_SUFFIX_18_PREPARED_PENDING_INDEPENDENT_VALIDATION", "created_at_utc": datetime.now(timezone.utc).isoformat(), "prefix": PREFIX, "suffix": len(suffix), "target": TOTAL, "service_identity_sha256": EXPECTED_SERVICE, "simulator_reset": 0, "env_step": 0, "formal_provider_request": 0, "fixed_service_probe_requests": 3, "candidate_execution": 0, "scientific_outcome_fields_read": 0, "source_sha256": {"authorization": sha256_file(RECOVERY / "P1_S4_SUFFIX_RECOVERY_AUTHORIZATION.json"), "prefix_audit": sha256_file(RECOVERY / "P1_S4_PREFIX_1278_EXACT_REUSE_AUDIT.json"), "service_equivalence": sha256_file(RECOVERY / "P1_S4_SUFFIX_SERVICE_EQUIVALENCE.json"), "suffix_order": sha256_file(RECOVERY / "P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl")}}
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(RECOVERY / "P1_S4_SUFFIX_RECOVERY_T0.json", t0)
    print(t0["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
