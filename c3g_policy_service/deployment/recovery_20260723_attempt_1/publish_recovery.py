#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

ROOT = Path("/home/yixiuhong")
SERVICE = ROOT / "c3g_policy_service"
RECOVERY = SERVICE / "deployment/recovery_20260723_attempt_1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    )


validation_path = (
    RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_INDEPENDENT_VALIDATION.json"
)
validation = json.loads(validation_path.read_text())
if not validation["pass"]:
    raise RuntimeError("independent validation did not pass")
now = datetime.now().astimezone().isoformat(timespec="seconds")
pid = validation["service_pid"]
cmdline_bytes = Path(f"/proc/{pid}/cmdline").read_bytes()
log_path = (
    SERVICE / "logs/policy_service_v3_recovery_20260723_attempt_1_8765.log"
)
health = json.loads((RECOVERY / "health.raw").read_bytes())
identity = json.loads((RECOVERY / "identity.raw").read_bytes())
actions = json.loads((RECOVERY / "action_validation.json").read_text())

route = {
    "schema_version": "c3g_external_policy_service_recovery_route_v1",
    "published_at": now,
    "route": "EXTERNAL_POLICY_SERVICE_RECOVERY_PASS",
    "root_cause": "SERVICE_PROCESS_ABSENT",
    "service_available": True,
    "service_pid": pid,
    "endpoint": "http://127.0.0.1:8765",
    "service_started_by_codex": True,
    "start_attempts": 1,
    "automatic_retries": 0,
    "c3g_m4_authorized_or_run": False,
    "stop_boundary": "STOP_AFTER_EXTERNAL_SERVICE_RECOVERY_ROUTE",
}
route_path = RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_ROUTE.json"
write_json(route_path, route)

report = {
    "schema_version": "c3g_external_policy_service_recovery_report_v1",
    "published_at": now,
    "route": route["route"],
    "authority_lock": {
        "status": "EXACT",
        "recomputed_hashes": validation["recomputed_hashes"],
        "expected_hashes": validation["expected_hashes"],
        "repository_head": "4cbb06b51e9969f7b8e847fac03c57c552ea9fc5",
        "service_code_commit": "88cd89391e001f01e907714f196de9764b0fd28a",
        "tracked_worktree_clean": True,
    },
    "diagnosis": {
        "root_cause": "SERVICE_PROCESS_ABSENT",
        "hostname": "gpu03",
        "user": "yixiuhong",
        "network_namespace": "net:[4026531840]",
        "pre_recovery_listener_count_8765": 0,
        "pre_recovery_fuser_pid_count_8765": 0,
        "pre_recovery_exact_process_count": 0,
        "pre_recovery_tmux_session_present": False,
        "classification_unique": True,
    },
    "prestart": {
        "port_8765_conflict": False,
        "same_config_instance_count": 0,
        "runtime_config_exact": True,
        "checkpoint_complete": True,
        "python_environment": "/home/yixiuhong/.conda/envs/lerobotpi0",
        "gpu_index": 2,
        "gpu_uuid": "GPU-eb22e795-17aa-d14d-4ed6-dff343fbaaeb",
        "new_log_path": str(log_path),
        "new_runtime_record_path": str(
            RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_REPORT.json"
        ),
        "old_artifacts_overwritten": False,
    },
    "recovered_service": {
        "service_started_by_codex": True,
        "start_attempts": 1,
        "automatic_retries": 0,
        "pid": pid,
        "process_start_time": "2026-07-23T14:40:38+08:00",
        "tmux_session": "c3g_pi05_service_8765",
        "bind_address": "127.0.0.1",
        "port": 8765,
        "gpu_index": 2,
        "gpu_uuid": "GPU-eb22e795-17aa-d14d-4ed6-dff343fbaaeb",
        "command_sha256": hashlib.sha256(cmdline_bytes).hexdigest(),
        "command_argv": [
            item.decode()
            for item in cmdline_bytes.rstrip(b"\0").split(b"\0")
        ],
        "environment": {
            "CUDA_VISIBLE_DEVICES": "2",
            "C3G_DEVICE": "cpu",
            "OMP_NUM_THREADS": "4",
            "MKL_NUM_THREADS": "4",
            "TOKENIZERS_PARALLELISM": "false",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_DATASETS_OFFLINE": "1",
            "CUBLAS_WORKSPACE_CONFIG": ":4096:8",
        },
        "log_path": str(log_path),
        "log_sha256_at_publication": sha256(log_path),
        "listener_count": 1,
        "service_process_count": 1,
    },
    "online_validation": {
        "health_http_status": 200,
        "identity_http_status": 200,
        "health": health,
        "health_semantic_healthy": health.get("status") == "healthy",
        "health_schema_note": validation["health_schema_note"],
        "identity": identity,
        "identity_missing_fields": [],
        "identity_extra_fields": [],
        "identity_mismatches": {},
        "health_raw_sha256": sha256(RECOVERY / "health.raw"),
        "identity_raw_sha256": sha256(RECOVERY / "identity.raw"),
    },
    "determinism_and_contract": {
        "fixture_observation": actions["observation_file"],
        "fixture_observation_sha256": actions["observation_sha256"],
        "instruction": actions["instruction"],
        "instruction_sha256": actions["instruction_sha256"],
        "deterministic_seed": actions["deterministic_seed"],
        "action_request_count": 3,
        "http_200_count": 3,
        "exact_across_repeats": actions["exact_across_repeats"],
        "shape": [50, 7],
        "dtype": "float64",
        "all_finite": True,
        "environment_action_in_valid_range": True,
        "raw_action_hash": actions["repeats"][0]["raw_action_hash"],
        "postprocessed_action_hash": actions["repeats"][0][
            "postprocessed_action_hash"
        ],
        "environment_action_hash": actions["repeats"][0][
            "environment_action_hash"
        ],
        "transform_exact": True,
        "action_validation_sha256": sha256(RECOVERY / "action_validation.json"),
    },
    "independent_validation": {
        "pass": validation["pass"],
        "failed_checks": [
            key for key, passed in validation["checks"].items() if not passed
        ],
        "sha256": sha256(validation_path),
    },
    "c3g_state_preserved": {
        "target_branches": 624,
        "exact_reuse": 330,
        "attempt_1_complete_prefix": 19,
        "formal_completed_prefix": 349,
        "remaining_suffix": 275,
        "first_remaining_coordinate": {
            "canonical_row": 8,
            "candidate_index": 7,
            "repeat": 1,
        },
        "m4_scientific_route_published": False,
        "m5": 0,
        "calibration": 0,
        "locked": 0,
        "formal_selector": 0,
    },
    "prohibited_counts": validation["prohibited_counts"],
}
report_path = RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_REPORT.json"
write_json(report_path, report)

markdown = f"""# External Frozen π0.5 Service Recovery Report

## Result

`EXTERNAL_POLICY_SERVICE_RECOVERY_PASS`

The frozen external π0.5 service was recovered as exactly one process at
`http://127.0.0.1:8765`. The unique root cause was
`SERVICE_PROCESS_ABSENT`; no conflicting listener, matching process, or frozen
tmux session existed before recovery.

## Frozen authority

- Authority SHA256: `{validation["recomputed_hashes"]["authority"]}`
- Runtime config SHA256: `{validation["recomputed_hashes"]["runtime_config"]}`
- Checkpoint SHA256: `{validation["recomputed_hashes"]["checkpoint_model"]}`
- Repository HEAD: `4cbb06b51e9969f7b8e847fac03c57c552ea9fc5`
- Service code commit: `88cd89391e001f01e907714f196de9764b0fd28a`
- Required source hashes: exact

## Recovered instance

- PID: `{pid}`
- Start time: `2026-07-23T14:40:38+08:00`
- tmux: `c3g_pi05_service_8765`
- Listener: `127.0.0.1:8765`
- GPU: index `2`, UUID `GPU-eb22e795-17aa-d14d-4ed6-dff343fbaaeb`
- Start attempts: `1`
- Automatic retries: `0`
- New log: `{log_path}`

## Online contract

`GET /health` and `GET /identity` returned HTTP 200. The immutable health
schema expresses health as `status="healthy"` and also returned
`policy_loaded=true`; the schema was not changed. Live identity matched the
frozen contract field-for-field, with no missing, extra, or mismatched fields.

Exactly three action requests used the frozen observation fixture, instruction,
and seed 0. All returned HTTP 200. Raw, postprocessed, environment, byte-level,
and identity hashes were exact across repeats; all actions were `[50,7]`
`float64`, finite, in range, and matched the frozen clip/sign transform.

## Boundary

No M4 branch, simulator, `env.step`, Candidate, Critic, Selector, Calibration,
or Locked execution occurred. C3G remains at 349/624 completed branches
(330 reuse + 19 prefix), with 275 suffix branches remaining from row 8 /
candidate 7 / repeat 1. The M4 scientific route remains unpublished.
"""
report_md_path = RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_REPORT.md"
report_md_path.write_text(markdown)

manifest_entries = {}
for path in [
    RECOVERY / "health.raw",
    RECOVERY / "identity.raw",
    RECOVERY / "action_validation.json",
    validation_path,
    route_path,
    report_path,
    report_md_path,
]:
    manifest_entries[path.name] = {
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }
manifest = {
    "schema_version": "c3g_external_policy_service_recovery_manifest_v1",
    "published_at": now,
    "route": route["route"],
    "files": manifest_entries,
    "service_pid": pid,
    "service_started_by_codex": True,
    "start_attempts": 1,
    "automatic_retries": 0,
}
write_json(
    RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_MANIFEST.json", manifest
)
print(json.dumps({"published": True, "route": route["route"]}, sort_keys=True))
