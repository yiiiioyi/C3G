#!/usr/bin/env python3
"""One-shot read-only HTTP preflight for the registered frozen pi0.5 service."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
R3 = M4 / "m4_r3_service_preflight"
RAW = R3 / "raw"

sys.path.insert(0, str(ROOT))
from c3g.policy.service_preflight import (
    PolicyServiceIdentity,
    build_inference_payload,
    inference_request_body,
)
from c3g.utils.hashing import sha256_file, sha256_json


def load(path):
    return json.loads(Path(path).read_text())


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


def atomic_bytes(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(value)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def atomic_text(path, value):
    atomic_bytes(path, value.encode())


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def array_hash(array):
    value = np.ascontiguousarray(array, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(value.shape).encode("ascii"))
    digest.update(value.tobytes())
    return digest.hexdigest()


def request_once(*, method, url, body, timeout, stem):
    started = utcnow()
    request = Request(
        url,
        data=body,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    status = None
    response_body = b""
    error = None
    try:
        with urlopen(request, timeout=timeout) as response:
            status = int(response.status)
            response_body = response.read()
    except HTTPError as exc:
        status = int(exc.code)
        response_body = exc.read()
        error = f"HTTPError: {exc}"
    except (OSError, URLError, TimeoutError) as exc:
        error = f"{type(exc).__name__}: {exc}"
    finished = utcnow()
    body_path = RAW / f"{stem}.response.body"
    atomic_bytes(body_path, response_body)
    if body is not None:
        atomic_bytes(RAW / f"{stem}.request.body", body)
    meta = {
        "method": method,
        "url": url,
        "http_status": status,
        "probe_started_at_utc": started,
        "probe_finished_at_utc": finished,
        "raw_response_path": str(body_path.relative_to(ROOT)),
        "raw_response_bytes": len(response_body),
        "raw_response_sha256": hashlib.sha256(response_body).hexdigest(),
        "request_body_path": (
            None if body is None else str((RAW / f"{stem}.request.body").relative_to(ROOT))
        ),
        "request_body_sha256": (
            None if body is None else hashlib.sha256(body).hexdigest()
        ),
        "error": error,
        "single_attempt": True,
    }
    atomic_json(RAW / f"{stem}.metadata.json", meta)
    return meta, response_body


def validate_action_response(response, expected_identity, request_id, observation_hash):
    identity_fields = expected_identity
    shape = (50, 7)
    raw = np.asarray(response.get("raw_action_chunk"), dtype=np.float64)
    post = np.asarray(response.get("postprocessed_action_chunk"), dtype=np.float64)
    environment = np.asarray(response.get("environment_action_chunk"), dtype=np.float64)
    hashes = {
        "raw_action_hash": array_hash(raw) if raw.shape == shape else None,
        "postprocessed_action_hash": array_hash(post) if post.shape == shape else None,
        "environment_action_hash": array_hash(environment) if environment.shape == shape else None,
    }
    checks = {
        "request_id_legal_independent": bool(re.fullmatch(r"c3g-m4-r3-preflight-[0-2]", request_id)),
        "request_id_echo_exact": response.get("request_id") == request_id,
        "observation_echo_exact": response.get("observation_hash") == observation_hash,
        "response_schema_exact": response.get("schema_version") == identity_fields["response_schema_version"],
        "identity_exact": all(response.get(k) == v for k, v in identity_fields.items()),
        "raw_shape": raw.shape == shape,
        "postprocessed_shape": post.shape == shape,
        "environment_shape": environment.shape == shape,
        "raw_dtype_float64": raw.dtype == np.float64,
        "postprocessed_dtype_float64": post.dtype == np.float64,
        "environment_dtype_float64": environment.dtype == np.float64,
        "raw_finite": raw.shape == shape and bool(np.isfinite(raw).all()),
        "postprocessed_finite": post.shape == shape and bool(np.isfinite(post).all()),
        "environment_finite": environment.shape == shape and bool(np.isfinite(environment).all()),
        "environment_range": (
            environment.shape == shape
            and bool(np.all(environment >= -1.0) and np.all(environment <= 1.0))
        ),
        "pose_transform_exact": (
            post.shape == shape
            and environment.shape == shape
            and np.array_equal(environment[:, :6], np.clip(post[:, :6], -1.0, 1.0))
        ),
        "gripper_transform_exact": (
            post.shape == shape
            and environment.shape == shape
            and np.array_equal(environment[:, 6], np.sign(post[:, 6]))
        ),
        "raw_hash_exact": response.get("raw_action_hash") == hashes["raw_action_hash"],
        "postprocessed_hash_exact": response.get("postprocessed_action_hash") == hashes["postprocessed_action_hash"],
        "environment_hash_exact": response.get("environment_action_hash") == hashes["environment_action_hash"],
        "transform_id_exact": (
            response.get("environment_action_transform_id")
            == identity_fields["environment_action_transform_id"]
        ),
        "transform_hash_exact": (
            response.get("environment_action_transform_hash")
            == identity_fields["environment_action_transform_hash"]
        ),
        "no_environment_double_normalization": (
            response.get("environment_action_normalization_applied") is False
        ),
    }
    return checks, hashes


def write_report(report):
    report["report_sha256"] = sha256_json(report)
    atomic_json(R3 / "M4_R3_SERVICE_PREFLIGHT_REPORT.json", report)
    md = f"""# M4-R3 Read-Only Policy Service Preflight

- Status: `{report['status']}`
- Registered endpoint: `{report['registered_endpoint']}`
- Reachability: `{report['stages']['reachability']}`
- Identity audit: `{report['stages']['identity']}`
- Determinism: `{report['stages']['determinism']}`
- HTTP requests: {report['counters']['http_requests']}
- Provider inference requests: {report['counters']['provider_inference']}
- Simulator reset / env.step / suffix execution: 0 / 0 / 0
- Service mutation / local policy loading / automatic retry: 0 / 0 / 0

This report authorizes no suffix execution and publishes no M4 scientific route.
"""
    atomic_text(R3 / "M4_R3_SERVICE_PREFLIGHT_REPORT.md", md)


def main():
    lock = load(R3 / "M4_R3_BLOCKED_EVIDENCE_LOCK.json")
    implementation = load(R3 / "M4_R3_PREFLIGHT_IMPLEMENTATION_LOCK.json")
    if (
        lock["status"] != "M4_R3_T0_BLOCKED_EVIDENCE_LOCK_PASS"
        or sha256_json({k: v for k, v in lock.items() if k != "evidence_lock_sha256"})
        != lock["evidence_lock_sha256"]
        or sha256_json({
            k: v for k, v in implementation.items()
            if k != "implementation_lock_sha256"
        }) != implementation["implementation_lock_sha256"]
        or sha256_file(ROOT / "scripts/run_c3g_q2_r1_m4_r3_service_preflight.py")
        != implementation["scripts_sha256"]["preflight"]
    ):
        raise SystemExit("M4_R3_INPUT_EVIDENCE_DRIFT")
    report_path = R3 / "M4_R3_SERVICE_PREFLIGHT_REPORT.json"
    if report_path.exists() or RAW.exists():
        raise SystemExit("M4_R3_INPUT_EVIDENCE_DRIFT: preflight output is not fresh")
    RAW.mkdir()

    config = load(ROOT / "configs/external_policy_identity.json")
    authority = load(ROOT / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json")
    standard = load(ROOT / "outputs/f0_r2_v3_migration/r2_t3_action_gate/standard_observation_validation.json")
    endpoint = "http://127.0.0.1:8765"
    timeout = float(config["timeout_seconds"])
    report = {
        "schema_version": "c3g_q2_r1_m4_r3_service_preflight_report_v1",
        "status": None,
        "registered_endpoint": endpoint,
        "stages": {
            "evidence_lock": "PASS",
            "reachability": "NOT_RUN",
            "identity": "NOT_RUN",
            "determinism": "NOT_RUN",
        },
        "http": {},
        "identity_audit": {},
        "determinism": {},
        "counters": {
            "http_requests": 0,
            "health_requests": 0,
            "identity_requests": 0,
            "provider_inference": 0,
            "simulator_reset": 0,
            "env_step": 0,
            "suffix_execution": 0,
            "service_mutation": 0,
            "local_policy_load": 0,
            "calibration": 0,
            "locked": 0,
            "formal_critic_selector_carq": 0,
            "automatic_retry": 0,
        },
        "service_started_by_c3g": False,
        "local_policy_loaded": False,
    }

    health_meta, health_raw = request_once(
        method="GET", url=endpoint + "/health", body=None, timeout=timeout, stem="health"
    )
    report["counters"]["http_requests"] += 1
    report["counters"]["health_requests"] += 1
    report["http"]["health"] = health_meta
    if health_meta["http_status"] != 200:
        report["status"] = "M4_R3_SERVICE_STILL_BLOCKED"
        report["stages"]["reachability"] = "FAIL"
        write_report(report)
        print(json.dumps({"status": report["status"], "http_requests": 1}, sort_keys=True))
        return

    identity_meta, identity_raw = request_once(
        method="GET", url=endpoint + "/identity", body=None, timeout=timeout, stem="identity"
    )
    report["counters"]["http_requests"] += 1
    report["counters"]["identity_requests"] += 1
    report["http"]["identity"] = identity_meta
    if identity_meta["http_status"] != 200:
        report["status"] = "M4_R3_SERVICE_STILL_BLOCKED"
        report["stages"]["reachability"] = "FAIL"
        write_report(report)
        print(json.dumps({"status": report["status"], "http_requests": 2}, sort_keys=True))
        return

    try:
        health = json.loads(health_raw)
        live = json.loads(identity_raw)
    except json.JSONDecodeError:
        report["status"] = "M4_R3_SERVICE_IDENTITY_DRIFT"
        report["stages"]["reachability"] = "PASS"
        report["stages"]["identity"] = "FAIL"
        write_report(report)
        print(json.dumps({"status": report["status"], "http_requests": 2}, sort_keys=True))
        return
    report["stages"]["reachability"] = "PASS"
    configured = config["expected_identity"]
    frozen = authority["contract_identity"]
    required_identity_fields = set(frozen)
    identity_checks = {
        "health_status_healthy": health.get("status") in {"healthy", "ok"},
        "health_policy_loaded": health.get("policy_loaded") is True,
        "health_service_started_by_c3g_false": health.get("service_started_by_c3g") is False,
        "frozen_config_exact": configured == frozen,
        "live_frozen_exact": live == frozen,
        "live_field_set_exact": set(live) == required_identity_fields,
        "policy_protocol_exact": live.get("policy_protocol_version") == authority["policy_protocol_version"],
        "checkpoint_sha_exact": live.get("policy_checkpoint_hash") == authority["checkpoint_immutable_hash"],
        "checkpoint_revision_exact": live.get("policy_checkpoint_revision") == authority["checkpoint_revision"],
        "service_commit_exact": live.get("server_code_commit") == authority["service_code_commit"],
        "service_config_hash_exact": live.get("server_config_hash") == authority["service_config_hash"],
        "preprocessor_exact": live.get("preprocessor_hash") == authority["preprocessor_artifacts"]["bundle_sha256"],
        "postprocessor_exact": live.get("postprocessor_hash") == authority["postprocessor_artifacts"]["bundle_sha256"],
        "normalization_exact": live.get("normalization_id") == authority["normalization_id"],
        "request_schema_exact": authority["request_schema_version"] == "c3g_frozen_policy_request_v3",
        "response_schema_exact": live.get("response_schema_version") == authority["response_schema_version"],
        "action_space_exact": live.get("action_space") == authority["action_space"],
        "chunk_shape_exact": live.get("chunk_size") == 50 and authority["action_dimension"] == 7,
        "environment_transform_id_exact": live.get("environment_action_transform_id") == authority["environment_action_transform_id"],
        "environment_transform_sha_exact": live.get("environment_action_transform_hash") == authority["environment_action_transform_sha256"],
        "live_identity_sha_exact": sha256_json(live) == config["identity_response_sha256"],
    }
    report["identity_audit"] = {
        "checks": identity_checks,
        "passed": sum(identity_checks.values()),
        "total": len(identity_checks),
        "live_identity_sha256": sha256_json(live),
        "configured_identity_sha256": sha256_json(configured),
        "frozen_identity_sha256": sha256_json(frozen),
    }
    if not all(identity_checks.values()):
        report["status"] = "M4_R3_SERVICE_IDENTITY_DRIFT"
        report["stages"]["identity"] = "FAIL"
        write_report(report)
        print(json.dumps({"status": report["status"], "identity": f"{sum(identity_checks.values())}/{len(identity_checks)}"}, sort_keys=True))
        return
    report["stages"]["identity"] = "PASS"

    observation = (ROOT / standard["observation_file"]).read_bytes()
    observation_sha = hashlib.sha256(observation).hexdigest()
    instruction = standard["instruction"]
    seed = int(standard["deterministic_seed"])
    identity_object = PolicyServiceIdentity(**frozen)
    request_records = []
    for index in range(3):
        request_id = f"c3g-m4-r3-preflight-{index}"
        payload = build_inference_payload(
            identity=identity_object,
            observation_bytes=observation,
            instruction=instruction,
            deterministic_seed=seed,
            request_id=request_id,
        )
        request_body = inference_request_body(payload)
        meta, response_raw = request_once(
            method="POST",
            url=endpoint + "/actions",
            body=request_body,
            timeout=timeout,
            stem=f"inference-{index}",
        )
        report["counters"]["http_requests"] += 1
        report["counters"]["provider_inference"] += 1
        record = {"index": index, "request_id": request_id, "http": meta}
        if meta["http_status"] != 200:
            record["action_validation"] = {"http_200": False}
            request_records.append(record)
            report["determinism"]["requests"] = request_records
            report["status"] = "M4_R3_SERVICE_PREFLIGHT_FAILED"
            report["stages"]["determinism"] = "FAIL"
            write_report(report)
            print(json.dumps({"status": report["status"], "provider_inference": index + 1}, sort_keys=True))
            return
        try:
            response = json.loads(response_raw)
            action_checks, action_hashes = validate_action_response(
                response, frozen, request_id, observation_sha
            )
        except Exception as exc:
            action_checks = {"response_parse_and_validate": False}
            action_hashes = {}
            record["failure"] = f"{type(exc).__name__}: {exc}"
        record["action_validation"] = {
            "checks": action_checks,
            "passed": sum(action_checks.values()),
            "total": len(action_checks),
            "computed_hashes": action_hashes,
        }
        request_records.append(record)
        if not all(action_checks.values()):
            report["determinism"]["requests"] = request_records
            report["status"] = "M4_R3_SERVICE_PREFLIGHT_FAILED"
            report["stages"]["determinism"] = "FAIL"
            write_report(report)
            print(json.dumps({"status": report["status"], "provider_inference": index + 1}, sort_keys=True))
            return

    hash_fields = ["raw_action_hash", "postprocessed_action_hash", "environment_action_hash"]
    responses = [
        json.loads((ROOT / item["http"]["raw_response_path"]).read_bytes())
        for item in request_records
    ]
    across = {
        field: len({response[field] for response in responses}) == 1
        for field in hash_fields
    }
    across["identity_hash"] = len({
        sha256_json({key: response[key] for key in frozen})
        for response in responses
    }) == 1
    across["action_validator_3_of_3"] = all(
        item["action_validation"]["passed"] == item["action_validation"]["total"]
        for item in request_records
    )
    across["request_ids_unique"] = len({item["request_id"] for item in request_records}) == 3
    report["determinism"] = {
        "frozen_input": {
            "observation_path": standard["observation_file"],
            "observation_sha256": observation_sha,
            "instruction": instruction,
            "instruction_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
            "policy_seed": seed,
            "expected_identity_sha256": sha256_json(frozen),
        },
        "requests": request_records,
        "exact_across_three": across,
        "passed": sum(across.values()),
        "total": len(across),
    }
    if not all(across.values()):
        report["status"] = "M4_R3_SERVICE_PREFLIGHT_FAILED"
        report["stages"]["determinism"] = "FAIL"
    else:
        report["status"] = "M4_R3_PREFLIGHT_RAW_PASS_PENDING_INDEPENDENT_VALIDATION"
        report["stages"]["determinism"] = "PASS"
    write_report(report)
    print(json.dumps({
        "status": report["status"],
        "http_requests": report["counters"]["http_requests"],
        "provider_inference": report["counters"]["provider_inference"],
        "identity": f"{report['identity_audit']['passed']}/{report['identity_audit']['total']}",
        "determinism": f"{report['determinism']['passed']}/{report['determinism']['total']}",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
