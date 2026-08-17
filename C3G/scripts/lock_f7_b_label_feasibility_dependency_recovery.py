#!/usr/bin/env python3
"""Lock the pre-fit sklearn import failure and validate its one-shot recovery."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1"
FAILURE = OUT / "F7_B_LABEL_FEASIBILITY_DEPENDENCY_FAILURE_LOCK.json"
RECOVERY = OUT / "F7_B_LABEL_FEASIBILITY_DEPENDENCY_RECOVERY.json"
PROTOCOL = OUT / "F7_B_LABEL_FEASIBILITY_PROTOCOL.json"
DATASET_ROUTE = ROOT / "outputs/f7_b_harm_collection_v1/F7_B_COUNTERFACTUAL_DATASET_ROUTE.json"
FORBIDDEN_RESULTS = (
    OUT / "F7_B_LABEL_FEASIBILITY_METRICS.json",
    OUT / "F7_B_LABEL_FEASIBILITY_ROUTE.json",
    OUT / "F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json",
)


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    raw = json.dumps(value, indent=2, sort_keys=True) + "\n"
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(raw)
    os.replace(tmp, path)


def common() -> dict:
    return {
        "canonical_python": sys.executable,
        "protocol_file_sha256": file_hash(PROTOCOL),
        "dataset_route_file_sha256": file_hash(DATASET_ROUTE),
        "result_artifacts_present": [str(p.relative_to(ROOT)) for p in FORBIDDEN_RESULTS if p.exists()],
        "simulator_branches_rerun": 0,
        "simulator_resets": 0,
        "provider_requests": 0,
        "thresholds_changed": False,
        "features_changed": False,
        "splits_changed": False,
        "estimator_changed": False,
    }


def lock_failure() -> None:
    if FAILURE.exists():
        raise RuntimeError(f"failure lock already exists: {FAILURE}")
    payload = {
        "schema_version": "c3g_f7_b_label_feasibility_dependency_failure_lock_v1",
        "status": "F7_B_LABEL_FEASIBILITY_DEPENDENCY_BLOCKED_BEFORE_FIT",
        "failed_command": "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python scripts/run_f7_b_label_feasibility.py",
        "exception_type": "ModuleNotFoundError",
        "exception_message": "No module named 'sklearn'",
        "failure_stage": "module_import_before_dataset_load_or_model_fit",
        "model_fits_completed": 0,
        "traceback": [
            "File scripts/run_f7_b_label_feasibility.py, line 11, in <module>",
            "from sklearn.linear_model import LogisticRegression",
            "ModuleNotFoundError: No module named 'sklearn'",
        ],
        "locked_at_utc": datetime.now(timezone.utc).isoformat(),
        **common(),
    }
    if payload["result_artifacts_present"]:
        raise RuntimeError("refusing to lock an import-before-fit failure with result artifacts present")
    atomic_json(FAILURE, payload)
    print(json.dumps({"status": payload["status"], "model_fits_completed": 0}, sort_keys=True))


def validate_recovery() -> None:
    if not FAILURE.is_file() or RECOVERY.exists():
        raise RuntimeError("failure lock missing or recovery already published")
    sklearn_version = importlib.metadata.version("scikit-learn")
    import sklearn
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score
    from sklearn.preprocessing import StandardScaler

    payload = {
        "schema_version": "c3g_f7_b_label_feasibility_dependency_recovery_v1",
        "status": "F7_B_LABEL_FEASIBILITY_DEPENDENCY_RECOVERED_NOT_RUN",
        "failure_lock_sha256": file_hash(FAILURE),
        "scikit_learn_version": sklearn_version,
        "scikit_learn_module": str(Path(sklearn.__file__).resolve()),
        "required_imports": {
            "LogisticRegression": LogisticRegression.__name__,
            "StandardScaler": StandardScaler.__name__,
            "average_precision_score": average_precision_score.__name__,
        },
        "model_fits_completed": 0,
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        **common(),
    }
    if payload["result_artifacts_present"]:
        raise RuntimeError("recovery validation found premature feasibility result artifacts")
    atomic_json(RECOVERY, payload)
    print(json.dumps({"status": payload["status"], "scikit_learn_version": sklearn_version}, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"lock-failure", "validate-recovery"}:
        raise SystemExit("usage: lock_f7_b_label_feasibility_dependency_recovery.py lock-failure|validate-recovery")
    (lock_failure if sys.argv[1] == "lock-failure" else validate_recovery)()
