#!/usr/bin/env python3
"""V2 import-path recovery wrapper for the frozen G3 task3 Base collector."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

V1_RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base.py"
V1_RUNNER_SHA256 = "7bf7e4b982b923c7820fce14b1cc17a7d0202b1a6c32ca0f581ccb745b8f4b0b"
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
AUTHORIZATION = PREREG / "G3_SOURCE_LIBRARY_TASK3_BASE_V2_AUTHORIZATION.json"
OUT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v2"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_v1_module():
    if sha256_file(V1_RUNNER) != V1_RUNNER_SHA256:
        raise SystemExit("G3_SOURCE_TASK3_V2_V1_RUNNER_IDENTITY_MISMATCH")
    spec = importlib.util.spec_from_file_location("c3g_g3_source_task3_v1_frozen", V1_RUNNER)
    if spec is None or spec.loader is None:
        raise SystemExit("G3_SOURCE_TASK3_V2_IMPORT_SPEC_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_recovery_authorization() -> None:
    authorization = json.loads(AUTHORIZATION.read_text())
    checks = {
        "compatibility_status": authorization.get("status")
        == "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE",
        "recovery_status": authorization.get("recovery_status")
        == "G3_SOURCE_LIBRARY_TASK3_BASE_V2_IMPORT_RECOVERY_AUTHORIZED_ONCE",
        "recovery_runner_hash": authorization.get("recovery_runner_sha256")
        == sha256_file(Path(__file__)),
        "v1_runner_hash": authorization.get("runner_sha256") == V1_RUNNER_SHA256,
        "fresh_output_root": authorization.get("output_root")
        == str(OUT.relative_to(ROOT)),
        "automatic_retry_false": authorization.get("automatic_retry") is False,
    }
    if not all(checks.values()):
        raise SystemExit(f"G3_SOURCE_TASK3_V2_AUTHORIZATION_BLOCKED:{checks}")


def main() -> int:
    validate_recovery_authorization()
    module = load_v1_module()
    module.AUTHORIZATION = AUTHORIZATION
    module.OUT = OUT
    module.T0 = OUT / "G3_TASK3_BASE_COLLECTION_T0.json"
    module.PROGRESS = OUT / "progress.json"
    module.COMPLETION = OUT / "G3_TASK3_BASE_COLLECTION_COMPLETION.json"
    module.FAILURE = OUT / "G3_TASK3_BASE_COLLECTION_FAILURE.json"
    module.PARENTS = OUT / "screened_parents"
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
