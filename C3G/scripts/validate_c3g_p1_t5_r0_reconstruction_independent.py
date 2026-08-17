#!/usr/bin/env python3
"""Independent byte-level validation; imports no repair builder, loader, or runner."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
PREFLIGHT = P1 / "p1_t5_r0_reconstruction_preflight_v1"
OUTPUT = P1 / "P1_T5_R0_RECONSTRUCTION_INDEPENDENT_VALIDATION.json"
SNAPSHOT_SCHEMA = "c3g_libero_replay_snapshot_v1"


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()


def json_sha(value: object) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def closure_hash(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(SNAPSHOT_SCHEMA.encode())
    with np.load(path, allow_pickle=False) as payload:
        for key in sorted(payload.files):
            array = np.ascontiguousarray(np.asarray(payload[key]))
            digest.update(key.encode())
            digest.update(array.dtype.str.encode("ascii"))
            digest.update(json.dumps(array.shape).encode("ascii"))
            digest.update(array.tobytes())
    return digest.hexdigest()


def observation_hash(path: Path) -> str:
    encoded = {}
    with np.load(path, allow_pickle=False) as observation:
        for key in sorted(observation.files):
            array = np.ascontiguousarray(np.asarray(observation[key]))
            encoded[str(key)] = {
                "dtype": array.dtype.str,
                "shape": list(array.shape),
                "bytes_base64": base64.b64encode(array.tobytes()).decode("ascii"),
            }
    return hashlib.sha256(canonical_json_bytes(encoded)).hexdigest()


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T5_R0_RECONSTRUCTION_VALIDATION_NOT_FRESH")
    contract_path = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    route_path = P1 / "P1_T5_R0_ROOT_CAUSE_AND_AUTHORITY_ROUTE.json"
    report_path = PREFLIGHT / "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_REPORT.json"
    contract = json.loads(contract_path.read_text())
    route = json.loads(route_path.read_text())
    report = json.loads(report_path.read_text())
    parents = contract["parents"]
    vector_checks = []
    reconstruction_checks = []
    for record in parents:
        parent_id = record["parent_id"]
        vector_path = P1 / record["vector_file"]
        vector = np.load(vector_path, allow_pickle=False)
        raw_hash = hashlib.sha256(
            np.ascontiguousarray(vector).tobytes(order="C")
        ).hexdigest()
        vector_checks.append(
            vector.dtype.str == "<f8"
            and vector.shape == (3,)
            and vector.flags.c_contiguous
            and file_sha(vector_path) == record["vector_file_sha256"]
            and raw_hash == record["vector_sha256"]
            and [int(value) for value in vector.view(np.uint64)]
            == record["uint64_bit_patterns"]
        )
        parent_dir = PREFLIGHT / "parents" / parent_id
        summary_path = parent_dir / "reconstruction_summary.json"
        summary = json.loads(summary_path.read_text())
        closure = closure_hash(parent_dir / "closure_payload.npz")
        observation = observation_hash(parent_dir / "observation_arrays.npz")
        reconstruction_checks.append(
            summary["row_sha256"]
            == json_sha(
                {
                    key: value
                    for key, value in summary.items()
                    if key != "row_sha256"
                }
            )
            and file_sha(summary_path) == report["parent_summary_sha256"][parent_id]
            and closure
            == summary["reconstructed_parent_closure_sha256"]
            == record["expected_parent_closure_sha256"]
            and observation
            == summary["reconstructed_parent_observation_sha256"]
            == record["expected_parent_observation_sha256"]
            and summary["parent_id"] == parent_id
            and summary["pass"] is True
            and summary["non_terminal"] is True
            and summary["environment_timestep"] == 20
            and summary["candidate_execution"] == 0
            and summary["provider_inference_requests"] == 0
            and summary["outcomes_read"] == 0
        )
    launcher_log = (
        P1 / "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_LAUNCH.log"
    ).read_text()
    checks = {
        "contract_self_hash": contract["contract_sha256"]
        == json_sha(
            {key: value for key, value in contract.items() if key != "contract_sha256"}
        ),
        "root_cause_route_a": route["status"]
        == "PERTURBATION_VECTOR_RECONSTRUCTION_CONTRACT_MISMATCH"
        and route["authority_route"] == "ROUTE_A_EXACT_D4_VECTOR_RECOVERABLE",
        "parent_ids_exact": len(parents) == 18
        and {row["parent_id"] for row in parents}
        == {f"P1D4R-{index:02d}" for index in range(18)},
        "all_vector_bytes_exact": len(vector_checks) == 18 and all(vector_checks),
        "all_reconstruction_hashes_exact": len(reconstruction_checks) == 18
        and all(reconstruction_checks),
        "report_self_hash": report["report_sha256"]
        == json_sha(
            {key: value for key, value in report.items() if key != "report_sha256"}
        ),
        "report_18_of_18": report["status"]
        == "P1_T5_R0_18_PARENT_RECONSTRUCTION_PASS"
        and report["parents"] == report["parents_passed"] == 18,
        "execution_zeros": report["formal_k8_branches"] == 0
        and report["candidate_execution"] == 0
        and report["provider_inference_requests"] == 0
        and report["continuation_steps"] == 0
        and report["terminal_rollout_steps"] == 0
        and report["outcomes_read"] == 0
        and report["automatic_retry"] is False,
        "no_failure_lock": not (
            PREFLIGHT / "P1_T5_R0_PREFLIGHT_FAILURE_LOCK.json"
        ).exists(),
        "launcher_completed_all_parents": launcher_log.count('"status": "PASS"')
        == 18,
        "old_incomplete_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
        "formal_recovery_not_started": not (
            P1 / "p1_t5_v3_k8_recovery_execution"
        ).exists(),
    }
    payload = {
        "schema_version": "c3g_p1_t5_r0_reconstruction_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "parents_independently_recomputed": 18,
        "launcher_cleanup_anomaly": {
            "present": "kill:" in launcher_log and "No such process" in launcher_log,
            "classification": "xvfb_wrapper_cleanup_after_complete_python_report",
            "automatic_retry": False,
            "scientific_bundle_effect": "none; all 18 atomic bundles and report present",
        },
        "formal_k8_branches": 0,
        "candidate_execution": 0,
        "provider_inference_requests": 0,
        "outcomes_read": 0,
        "automatic_retry": 0,
        "source_sha256": {
            "contract": file_sha(contract_path),
            "root_cause_route": file_sha(route_path),
            "preflight_report": file_sha(report_path),
            "launch_log": file_sha(P1 / "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_LAUNCH.log"),
        },
    }
    payload["validation_sha256"] = json_sha(payload)
    atomic_json(OUTPUT, payload)
    if payload["status"] != "PASS":
        raise SystemExit("P1_T5_R0_RECONSTRUCTION_INDEPENDENT_VALIDATION_FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
