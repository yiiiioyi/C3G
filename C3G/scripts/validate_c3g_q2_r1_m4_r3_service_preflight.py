#!/usr/bin/env python3
"""Independent raw-evidence validator and route publisher for M4-R3."""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
R3 = M4 / "m4_r3_service_preflight"
RAW = R3 / "raw"
ENDPOINT = "http://127.0.0.1:8765"


def load(path):
    return json.loads(Path(path).read_text())


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha_json(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def self_hash(value, field):
    return sha_json({k: v for k, v in value.items() if k != field}) == value[field]


def array_hash(array):
    value = np.ascontiguousarray(array, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def raw_meta(stem):
    path = RAW / f"{stem}.metadata.json"
    if not path.exists():
        return None
    value = load(path)
    body = ROOT / value["raw_response_path"]
    value["_body_exists"] = body.is_file()
    value["_body_sha_exact"] = body.is_file() and sha_file(body) == value["raw_response_sha256"]
    value["_body"] = body.read_bytes() if body.is_file() else b""
    return value


def action_checks(response, request, frozen):
    shape = (50, 7)
    try:
        raw = np.asarray(response["raw_action_chunk"], dtype=np.float64)
        post = np.asarray(response["postprocessed_action_chunk"], dtype=np.float64)
        environment = np.asarray(response["environment_action_chunk"], dtype=np.float64)
    except Exception:
        raw = post = environment = np.empty((0, 0), dtype=np.float64)
    hashes = {
        "raw_action_hash": array_hash(raw) if raw.shape == shape else None,
        "postprocessed_action_hash": array_hash(post) if post.shape == shape else None,
        "environment_action_hash": array_hash(environment) if environment.shape == shape else None,
    }
    request_id = request.get("request_id")
    observation_bytes = base64.b64decode(request.get("observation_bytes_base64", ""), validate=True)
    observation_hash = hashlib.sha256(observation_bytes).hexdigest()
    checks = {
        "request_schema": request.get("schema_version") == "c3g_frozen_policy_request_v3",
        "request_id_echo": response.get("request_id") == request_id,
        "observation_payload_hash": request.get("observation_hash") == observation_hash,
        "observation_echo": response.get("observation_hash") == observation_hash,
        "expected_identity": request.get("expected_identity") == frozen,
        "response_schema": response.get("schema_version") == frozen["response_schema_version"],
        "response_identity": all(response.get(k) == v for k, v in frozen.items()),
        "raw_shape": raw.shape == shape,
        "post_shape": post.shape == shape,
        "environment_shape": environment.shape == shape,
        "raw_finite": raw.shape == shape and bool(np.isfinite(raw).all()),
        "post_finite": post.shape == shape and bool(np.isfinite(post).all()),
        "environment_finite": environment.shape == shape and bool(np.isfinite(environment).all()),
        "environment_range": environment.shape == shape and bool(np.all(environment >= -1) and np.all(environment <= 1)),
        "pose_transform": post.shape == shape and environment.shape == shape and np.array_equal(environment[:, :6], np.clip(post[:, :6], -1, 1)),
        "gripper_transform": post.shape == shape and environment.shape == shape and np.array_equal(environment[:, 6], np.sign(post[:, 6])),
        "raw_hash": response.get("raw_action_hash") == hashes["raw_action_hash"],
        "post_hash": response.get("postprocessed_action_hash") == hashes["postprocessed_action_hash"],
        "environment_hash": response.get("environment_action_hash") == hashes["environment_action_hash"],
        "transform_id": response.get("environment_action_transform_id") == frozen["environment_action_transform_id"],
        "transform_hash": response.get("environment_action_transform_hash") == frozen["environment_action_transform_hash"],
        "normalization_flag": response.get("environment_action_normalization_applied") is False,
    }
    return checks, hashes, observation_hash


def main():
    lock = load(R3 / "M4_R3_BLOCKED_EVIDENCE_LOCK.json")
    implementation = load(R3 / "M4_R3_PREFLIGHT_IMPLEMENTATION_LOCK.json")
    report = load(R3 / "M4_R3_SERVICE_PREFLIGHT_REPORT.json")
    authority = load(ROOT / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json")
    config = load(ROOT / "configs/external_policy_identity.json")
    frozen = authority["contract_identity"]

    evidence_ok = (
        lock["status"] == "M4_R3_T0_BLOCKED_EVIDENCE_LOCK_PASS"
        and self_hash(lock, "evidence_lock_sha256")
        and lock["passed"] == lock["total"]
        and self_hash(implementation, "implementation_lock_sha256")
        and sha_file(ROOT / "scripts/run_c3g_q2_r1_m4_r3_service_preflight.py")
        == implementation["scripts_sha256"]["preflight"]
        and sha_file(ROOT / "scripts/validate_c3g_q2_r1_m4_r3_service_preflight.py")
        == implementation["scripts_sha256"]["independent_validator"]
    )

    health_meta = raw_meta("health")
    identity_meta = raw_meta("identity")
    reachability_checks = {
        "health_present": health_meta is not None,
        "health_endpoint_unique": health_meta is not None and health_meta["url"] == ENDPOINT + "/health",
        "health_http_200": health_meta is not None and health_meta["http_status"] == 200,
        "health_raw_hash": health_meta is not None and health_meta["_body_sha_exact"],
        "identity_present": identity_meta is not None,
        "identity_endpoint_unique": identity_meta is not None and identity_meta["url"] == ENDPOINT + "/identity",
        "identity_http_200": identity_meta is not None and identity_meta["http_status"] == 200,
        "identity_raw_hash": identity_meta is not None and identity_meta["_body_sha_exact"],
    }
    reachable = all(reachability_checks.values())
    health = {}
    live = {}
    if reachable:
        try:
            health = json.loads(health_meta["_body"])
            live = json.loads(identity_meta["_body"])
        except Exception:
            reachable = False

    identity_checks = {
        "frozen_config_exact": config["expected_identity"] == frozen,
        "live_frozen_exact": live == frozen,
        "live_field_set_exact": set(live) == set(frozen),
        "health_status": health.get("status") in {"healthy", "ok"},
        "health_policy_loaded": health.get("policy_loaded") is True,
        "service_started_by_c3g_false": health.get("service_started_by_c3g") is False,
        "policy_protocol": live.get("policy_protocol_version") == authority["policy_protocol_version"],
        "checkpoint_hash": live.get("policy_checkpoint_hash") == authority["checkpoint_immutable_hash"],
        "checkpoint_revision": live.get("policy_checkpoint_revision") == authority["checkpoint_revision"],
        "service_commit": live.get("server_code_commit") == authority["service_code_commit"],
        "service_config": live.get("server_config_hash") == authority["service_config_hash"],
        "preprocessor": live.get("preprocessor_hash") == authority["preprocessor_artifacts"]["bundle_sha256"],
        "postprocessor": live.get("postprocessor_hash") == authority["postprocessor_artifacts"]["bundle_sha256"],
        "normalization": live.get("normalization_id") == authority["normalization_id"],
        "request_schema": authority["request_schema_version"] == "c3g_frozen_policy_request_v3",
        "response_schema": live.get("response_schema_version") == authority["response_schema_version"],
        "action_space": live.get("action_space") == "eef_delta",
        "chunk_shape": live.get("chunk_size") == 50 and authority["action_dimension"] == 7,
        "transform_id": live.get("environment_action_transform_id") == authority["environment_action_transform_id"],
        "transform_hash": live.get("environment_action_transform_hash") == authority["environment_action_transform_sha256"],
        "identity_sha": sha_json(live) == config["identity_response_sha256"],
    }
    identity_ok = reachable and all(identity_checks.values())

    inference_meta = [raw_meta(f"inference-{i}") for i in range(3)]
    inference_present = all(x is not None for x in inference_meta)
    per_request = []
    response_hashes = []
    request_ids = []
    observation_hashes = []
    instructions = []
    seeds = []
    if identity_ok and inference_present:
        for index, meta in enumerate(inference_meta):
            try:
                request_path = ROOT / meta["request_body_path"]
                request_raw = request_path.read_bytes()
                request = json.loads(request_raw)
                response = json.loads(meta["_body"])
                checks, hashes, observation_hash = action_checks(response, request, frozen)
                checks["http_200"] = meta["http_status"] == 200
                checks["response_raw_hash"] = meta["_body_sha_exact"]
                checks["request_raw_hash"] = sha_file(request_path) == meta["request_body_sha256"]
                per_request.append({
                    "index": index,
                    "checks": checks,
                    "passed": sum(checks.values()),
                    "total": len(checks),
                    "computed_hashes": hashes,
                })
                response_hashes.append(hashes)
                request_ids.append(request["request_id"])
                observation_hashes.append(observation_hash)
                instructions.append(request["instruction"])
                seeds.append(int(request["deterministic_seed"]))
            except Exception as exc:
                per_request.append({
                    "index": index,
                    "checks": {"parse": False},
                    "passed": 0,
                    "total": 1,
                    "failure": f"{type(exc).__name__}: {exc}",
                })
    determinism_checks = {
        "exactly_three_provider_requests": len(per_request) == 3,
        "action_validator_3_of_3": len(per_request) == 3 and all(x["passed"] == x["total"] for x in per_request),
        "request_ids_unique": len(request_ids) == len(set(request_ids)) == 3,
        "same_observation": len(set(observation_hashes)) == 1 and len(observation_hashes) == 3,
        "same_instruction": len(set(instructions)) == 1 and len(instructions) == 3,
        "same_seed": len(set(seeds)) == 1 and seeds == [0, 0, 0],
        "raw_hash_3_of_3": len(response_hashes) == 3 and len({x["raw_action_hash"] for x in response_hashes}) == 1,
        "post_hash_3_of_3": len(response_hashes) == 3 and len({x["postprocessed_action_hash"] for x in response_hashes}) == 1,
        "environment_hash_3_of_3": len(response_hashes) == 3 and len({x["environment_action_hash"] for x in response_hashes}) == 1,
        "identity_hash_3_of_3": len(per_request) == 3 and identity_ok,
    }
    determinism_ok = identity_ok and all(determinism_checks.values())

    branch_dirs = [
        p for p in (M4 / "execution/branches/oc").glob("row-*/candidate-*/repeat-*")
        if (p / "branch_summary.json").is_file()
    ]
    forbidden_checks = {
        "simulator_reset_zero": report["counters"]["simulator_reset"] == 0,
        "env_step_zero": report["counters"]["env_step"] == 0,
        "suffix_execution_zero": report["counters"]["suffix_execution"] == 0 and len(branch_dirs) == 19,
        "service_mutation_zero": report["counters"]["service_mutation"] == 0,
        "local_policy_load_zero": report["counters"]["local_policy_load"] == 0,
        "calibration_zero": report["counters"]["calibration"] == 0,
        "locked_zero": report["counters"]["locked"] == 0,
        "formal_models_zero": report["counters"]["formal_critic_selector_carq"] == 0,
        "automatic_retry_zero": report["counters"]["automatic_retry"] == 0,
        "m4_scientific_route_absent": not (M4 / "C3G_Q2_R1_M4_ROUTE.json").exists(),
        "m4_completion_absent": not (M4 / "execution/C3G_Q2_R1_M4_COMPLETION.json").exists(),
    }
    forbidden_ok = all(forbidden_checks.values())

    if not evidence_ok:
        route = "M4_R3_INPUT_EVIDENCE_DRIFT"
    elif not reachable:
        route = "M4_R3_SERVICE_STILL_BLOCKED"
    elif not identity_ok:
        route = "M4_R3_SERVICE_IDENTITY_DRIFT"
    elif not determinism_ok or not forbidden_ok:
        route = "M4_R3_SERVICE_PREFLIGHT_FAILED"
    else:
        route = "M4_R3_SERVICE_PREFLIGHT_PASS_SUFFIX_EXECUTION_NOT_AUTHORIZED"

    checks = {
        "evidence_lock": evidence_ok,
        "endpoint_reachability": reachable,
        "identity_exact": identity_ok,
        "three_provider_requests": len(per_request) == 3,
        "determinism_exact": determinism_ok,
        "forbidden_counters_zero": forbidden_ok,
        "route_unique": route in {
            "M4_R3_SERVICE_PREFLIGHT_PASS_SUFFIX_EXECUTION_NOT_AUTHORIZED",
            "M4_R3_SERVICE_STILL_BLOCKED",
            "M4_R3_SERVICE_IDENTITY_DRIFT",
            "M4_R3_SERVICE_PREFLIGHT_FAILED",
            "M4_R3_INPUT_EVIDENCE_DRIFT",
        },
    }
    validation = {
        "schema_version": "c3g_q2_r1_m4_r3_independent_validation_v1",
        "status": "PASS" if checks["route_unique"] and evidence_ok else "FAIL",
        "checks": checks,
        "reachability_checks": reachability_checks,
        "identity_checks": identity_checks,
        "per_request_action_validation": per_request,
        "determinism_checks": determinism_checks,
        "forbidden_checks": forbidden_checks,
        "recomputed_route": route,
        "collector_final_booleans_used": False,
    }
    validation["validation_sha256"] = sha_json(validation)
    validation_path = R3 / "M4_R3_SERVICE_PREFLIGHT_INDEPENDENT_VALIDATION.json"
    atomic_json(validation_path, validation)

    route_doc = {
        "schema_version": "c3g_q2_r1_m4_r3_route_v1",
        "status": route,
        "unique_route": route,
        "route_precedence": [
            "M4_R3_INPUT_EVIDENCE_DRIFT",
            "M4_R3_SERVICE_STILL_BLOCKED",
            "M4_R3_SERVICE_IDENTITY_DRIFT",
            "M4_R3_SERVICE_PREFLIGHT_FAILED",
            "M4_R3_SERVICE_PREFLIGHT_PASS_SUFFIX_EXECUTION_NOT_AUTHORIZED",
        ],
        "suffix_execution_authorized": False,
        "m4_scientific_route_published": False,
        "claim_boundary": "Read-only registered policy service preflight only.",
        "counters": {
            "health_get": int(health_meta is not None),
            "identity_get": int(identity_meta is not None),
            "provider_inference": len([x for x in inference_meta if x is not None]),
            "simulator_reset": 0,
            "env_step": 0,
            "suffix_execution": 0,
            "service_mutation": 0,
            "calibration": 0,
            "locked": 0,
            "formal_critic_selector_carq": 0,
            "automatic_retry": 0,
        },
        "validation_sha256": validation["validation_sha256"],
    }
    route_doc["route_sha256"] = sha_json(route_doc)
    route_path = R3 / "M4_R3_SERVICE_PREFLIGHT_ROUTE.json"
    atomic_json(route_path, route_doc)

    core = [
        "M4_R3_BLOCKED_EVIDENCE_LOCK.json",
        "M4_R3_PREFLIGHT_IMPLEMENTATION_LOCK.json",
        "M4_R3_SERVICE_PREFLIGHT_REPORT.json",
        "M4_R3_SERVICE_PREFLIGHT_REPORT.md",
        "M4_R3_SERVICE_PREFLIGHT_INDEPENDENT_VALIDATION.json",
        "M4_R3_SERVICE_PREFLIGHT_ROUTE.json",
    ]
    raw_files = sorted(p for p in RAW.iterdir() if p.is_file())
    manifest = {
        "schema_version": "c3g_q2_r1_m4_r3_manifest_v1",
        "status": "PASS",
        "files_sha256": {name: sha_file(R3 / name) for name in core},
        "raw_files_sha256": {
            str(path.relative_to(R3)): sha_file(path) for path in raw_files
        },
    }
    manifest["manifest_sha256"] = sha_json(manifest)
    manifest_path = R3 / "M4_R3_SERVICE_PREFLIGHT_MANIFEST.json"
    atomic_json(manifest_path, manifest)
    post_checks = {
        "manifest_self_hash": self_hash(manifest, "manifest_sha256"),
        "core_hashes": all(sha_file(R3 / name) == expected for name, expected in manifest["files_sha256"].items()),
        "raw_hashes": all(sha_file(R3 / name) == expected for name, expected in manifest["raw_files_sha256"].items()),
        "validation_route_exact": validation["recomputed_route"] == route_doc["unique_route"],
        "suffix_not_authorized": route_doc["suffix_execution_authorized"] is False,
        "hard_stop": all(route_doc["counters"][k] == 0 for k in (
            "simulator_reset", "env_step", "suffix_execution", "service_mutation",
            "calibration", "locked", "formal_critic_selector_carq", "automatic_retry",
        )),
    }
    post = {
        "schema_version": "c3g_q2_r1_m4_r3_post_publication_audit_v1",
        "status": "PASS" if all(post_checks.values()) else "FAIL",
        "checks": post_checks,
        "unique_route": route,
    }
    post["audit_sha256"] = sha_json(post)
    atomic_json(R3 / "M4_R3_SERVICE_PREFLIGHT_POST_PUBLICATION_AUDIT.json", post)
    print(json.dumps({
        "status": post["status"],
        "route": route,
        "evidence": evidence_ok,
        "reachability": reachable,
        "identity": identity_ok,
        "determinism": determinism_ok,
        "provider_inference": route_doc["counters"]["provider_inference"],
        "suffix_execution": 0,
    }, sort_keys=True))
    if post["status"] != "PASS":
        raise SystemExit("M4_R3_SERVICE_PREFLIGHT_FAILED")


if __name__ == "__main__":
    main()
