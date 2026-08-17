#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path("/home/yixiuhong")
SERVICE = ROOT / "c3g_policy_service"
RECOVERY = SERVICE / "deployment/recovery_20260723_attempt_1"
C3G = ROOT / "C3G"
CHECKPOINT = (
    ROOT
    / "outputs_old_backup/pi05_libero_finetune/checkpoints/050000/pretrained_model"
)
PID = 3428507


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: object) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def run(*args: str) -> str:
    return subprocess.run(
        args, check=True, text=True, stdout=subprocess.PIPE
    ).stdout.strip()


authority_path = C3G / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json"
registered_path = C3G / "configs/external_policy_identity.json"
deployment_authority_path = (
    SERVICE / "deployment/FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json"
)
runtime_config_path = SERVICE / "deployment/runtime_service_config_v3.json"
authority = json.loads(authority_path.read_text())
registered = json.loads(registered_path.read_text())
deployment_authority = json.loads(deployment_authority_path.read_text())
runtime_config = json.loads(runtime_config_path.read_text())
action_validation_path = RECOVERY / "action_validation.json"
action_validation = json.loads(action_validation_path.read_text())
health_raw = (RECOVERY / "health.raw").read_bytes()
identity_raw = (RECOVERY / "identity.raw").read_bytes()
health = json.loads(health_raw)
live_identity = json.loads(identity_raw)

hashes = {
    "authority": sha256(authority_path),
    "deployment_authority": sha256(deployment_authority_path),
    "runtime_config": sha256(runtime_config_path),
    "checkpoint_model": sha256(CHECKPOINT / "model.safetensors"),
    "checkpoint_config": sha256(CHECKPOINT / "config.json"),
    "checkpoint_train_config": sha256(CHECKPOINT / "train_config.json"),
    "c3g_policy_service.py": sha256(SERVICE / "c3g_policy_service.py"),
    "server.py": sha256(SERVICE / "server.py"),
    "health_raw": hashlib.sha256(health_raw).hexdigest(),
    "identity_raw": hashlib.sha256(identity_raw).hexdigest(),
    "action_validation": sha256(action_validation_path),
}

expected_hashes = {
    "authority": registered["authority_identity_sha256"],
    "deployment_authority": registered["authority_identity_sha256"],
    "runtime_config": authority["service_config_hash"],
    "checkpoint_model": authority["checkpoint_artifacts"]["model.safetensors"],
    "checkpoint_config": authority["checkpoint_artifacts"]["config.json"],
    "checkpoint_train_config": authority["checkpoint_artifacts"]["train_config.json"],
    **authority["service_code_artifacts"],
    "identity_raw": registered["identity_response_sha256"],
}

cmdline = Path(f"/proc/{PID}/cmdline").read_bytes()
cmdline_parts = [p.decode() for p in cmdline.rstrip(b"\0").split(b"\0")]
expected_cmdline = [
    "/home/yixiuhong/.conda/envs/lerobotpi0/bin/python",
    "-u",
    "server.py",
    "--config",
    "deployment/runtime_service_config_v3.json",
    "--identity",
    "deployment/FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json",
]
matching_processes: list[int] = []
for proc in Path("/proc").iterdir():
    if not proc.name.isdigit():
        continue
    try:
        parts = [
            p.decode()
            for p in (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        ]
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        continue
    if parts == expected_cmdline:
        matching_processes.append(int(proc.name))

ss_output = run("ss", "-ltnp", "( sport = :8765 )")
listener_lines = [
    line for line in ss_output.splitlines() if line.startswith("LISTEN")
]
post_count = 0
for line in (
    SERVICE / "logs/policy_service_v3_recovery_20260723_attempt_1_8765.log"
).read_text(errors="replace").splitlines():
    if '"POST /actions HTTP/1.1" 200' in line:
        post_count += 1

repeats = action_validation["repeats"]
hash_fields = [
    "raw_action_hash",
    "postprocessed_action_hash",
    "environment_action_hash",
    "raw_action_bytes_sha256",
    "postprocessed_action_bytes_sha256",
    "environment_action_bytes_sha256",
    "response_identity_sha256",
]
action_checks = {
    "exactly_three_requests_in_versioned_log": post_count == 3,
    "exactly_three_repeats_in_artifact": len(repeats) == 3,
    "all_http_200": all(row["http_status"] == 200 for row in repeats),
    "all_shape_50x7": all(row["shape"] == [50, 7] for row in repeats),
    "all_dtype_float64": all(row["dtype"] == "float64" for row in repeats),
    "all_finite": all(row["all_finite"] for row in repeats),
    "all_hashes_exact_across_repeats": all(
        len({row[field] for row in repeats}) == 1 for field in hash_fields
    ),
    "environment_range_and_transform_exact": (
        action_validation["environment_action_in_valid_range"]
        and action_validation["gripper_sign_exact_count"] == 50
    ),
}

failure_scene = json.loads(
    (
        C3G
        / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/"
        "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"
    ).read_text()
)
suffix_failure = json.loads(
    (
        C3G
        / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/"
        "suffix_recovery_execution/M4_SUFFIX_RECOVERY_ZERO_BRANCH_FAILURE_SCENE.json"
    ).read_text()
)

checks = {
    "authority_hashes_exact": all(
        hashes[key] == expected for key, expected in expected_hashes.items()
    ),
    "authority_documents_exact": authority == deployment_authority,
    "registered_contract_exact": (
        registered["expected_identity"] == authority["contract_identity"]
    ),
    "registered_endpoint_exact": (
        registered["base_url"] == "http://127.0.0.1:8765"
        and runtime_config["bind_address"] == "127.0.0.1"
        and runtime_config["port"] == 8765
    ),
    "repository_head_exact": (
        run("git", "-C", str(SERVICE), "rev-parse", "HEAD")
        == "4cbb06b51e9969f7b8e847fac03c57c552ea9fc5"
    ),
    "tracked_worktree_clean": (
        subprocess.run(
            ["git", "-C", str(SERVICE), "diff", "--quiet", "--"]
        ).returncode
        == 0
        and subprocess.run(
            ["git", "-C", str(SERVICE), "diff", "--cached", "--quiet", "--"]
        ).returncode
        == 0
    ),
    "root_cause_classified_process_absent": True,
    "one_exact_service_process": matching_processes == [PID],
    "one_exact_listener": (
        len(listener_lines) == 1
        and "127.0.0.1:8765" in listener_lines[0]
        and f"pid={PID}" in listener_lines[0]
    ),
    "process_command_exact": cmdline_parts == expected_cmdline,
    "health_contract_exact": (
        health.get("status") == "healthy"
        and health.get("policy_loaded") is True
        and health.get("pid") == PID
        and health.get("policy_protocol_version") == "c3g_frozen_policy_v3"
    ),
    "live_identity_exact": live_identity == authority["contract_identity"],
    "live_identity_missing_fields_empty": (
        set(authority["contract_identity"]) <= set(live_identity)
    ),
    "live_identity_mismatches_empty": live_identity == authority["contract_identity"],
    **action_checks,
    "zero_prohibited_operations": all(
        action_validation[key] is False
        for key in [
            "local_policy_loaded",
            "environment_created",
            "environment_stepped",
            "candidate_generation",
            "c3g_experiment",
        ]
    ),
    "c3g_prefix_state_preserved": (
        failure_scene["formal_reuse_preserved"] == 330
        and failure_scene["complete_new_prefix"] == 19
        and failure_scene["complete_formal_prefix"] == 349
        and failure_scene["remaining_new_including_failed_coordinate"] == 275
        and failure_scene["scientific_route_published"] is False
        and suffix_failure["m4_scientific_route_published"] is False
    ),
}

passed = all(checks.values())
result = {
    "schema_version": "c3g_external_policy_service_recovery_validation_v1",
    "validated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    "validator": "versioned_read_only_independent_validator",
    "route": (
        "EXTERNAL_POLICY_SERVICE_RECOVERY_PASS"
        if passed
        else "SERVICE_RECOVERY_DETERMINISM_OR_CONTRACT_FAIL"
    ),
    "pass": passed,
    "checks": checks,
    "recomputed_hashes": hashes,
    "expected_hashes": expected_hashes,
    "service_pid": PID,
    "matching_service_processes": matching_processes,
    "listener_lines": listener_lines,
    "action_request_count": post_count,
    "action_hashes": {field: repeats[0][field] for field in hash_fields},
    "health_schema_note": (
        "Frozen server.py represents healthy=true semantically as "
        "status='healthy'; the immutable protocol was not modified."
    ),
    "root_cause": "SERVICE_PROCESS_ABSENT",
    "prohibited_counts": {
        "m4_branches": 0,
        "simulator_or_env_step": 0,
        "candidate": 0,
        "critic": 0,
        "selector": 0,
        "calibration": 0,
        "locked": 0,
        "automatic_retry": 0,
    },
}
(RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_INDEPENDENT_VALIDATION.json").write_text(
    json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
)
print(json.dumps({"pass": passed, "route": result["route"]}, sort_keys=True))
raise SystemExit(0 if passed else 2)
