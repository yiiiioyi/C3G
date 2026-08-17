#!/usr/bin/env python3
"""Independent offline validation of the R6R2-S4-S6 Track-A stop."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_r6r2_s4_s6_authority_reconciliation_v1"
RECON = OUT / "P1_R6R2_S4_S6_TRACK_A_AUTHORITY_RECONCILIATION.json"
REPORT = OUT / "P1_R6R2_S4_S6_TRACK_A_RECONCILIATION_INDEPENDENT_VALIDATION.json"
PROTOCOL = Path(
    "/home/yixiuhong/.codex/attachments/"
    "f48b855e-6eb8-4e3c-a328-3128deac6364/pasted-text-1.txt"
)
ALIAS_DIR = P1 / "p1_s3_s6_r6_r1_alias_aware_audit_v1"
V5_DIR = P1 / "p1_s3_s6_r6_r1_last_writer_audit_recovery_v5"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("TRACK_A_RECONCILIATION_VALIDATION_NOT_FRESH")
    recon = json.loads(RECON.read_text(encoding="utf-8"))
    protocol_text = PROTOCOL.read_text(encoding="utf-8")
    alias_status = json.loads(
        (
            ALIAS_DIR / "P1_S3_S6_R6_R1_ALIAS_ROOT_CAUSE_IDENTIFIED_STATUS.json"
        ).read_text(encoding="utf-8")
    )
    alias_validation = json.loads(
        (
            ALIAS_DIR / "P1_S3_S6_R6_R1_ALIAS_AUDIT_INDEPENDENT_VALIDATION.json"
        ).read_text(encoding="utf-8")
    )
    v5_validation = json.loads(
        (
            V5_DIR / "P1_S3_S6_R6_R1_INDEPENDENT_CAUSAL_VALIDATION.json"
        ).read_text(encoding="utf-8")
    )
    branch_files = list(
        (
            P1 / "p1_s3_s6_execution_v1/s4_formal_execution/branches"
        ).glob("**/*")
    )
    checks = {
        "protocol_hash_exact": sha256_file(PROTOCOL)
        == recon["source_sha256"]["big_task_protocol"],
        "protocol_taxonomy_contains_ten_classes": all(
            text in protocol_text
            for text in (
                "1. SIM_FORWARD_RECOMPUTES_CONTROLLER_CACHE",
                "7. WRONG_CONTROLLER_INSTANCE_MAPPING",
                "10. UNRESOLVED",
            )
        ),
        "protocol_only_1_to_7_repairable": "只有1–7允许一次条件式修复"
        in protocol_text,
        "protocol_8_9_10_stop": "若为8、9或10，停止Track A" in protocol_text,
        "current_alias_status_exact": alias_status["status"]
        == "P1_S3_S6_R6_R1_ALIAS_ROOT_CAUSE_IDENTIFIED_RESTORE_REPAIR_NOT_AUTHORIZED",
        "current_alias_class_exact": alias_status["classification"]
        == "CONTROLLER_NDARRAY_ALIAS_IN_PLACE_RESTORE_OVERWRITE",
        "alias_validation_pass_17": alias_validation["checks_passed"]
        == alias_validation["checks_total"]
        == 17,
        "v5_controller_identity_stable": v5_validation["checks"][
            "controller_identity_stable"
        ],
        "v5_capture_no_side_effect": v5_validation["checks"][
            "capture_side_effect_recomputed"
        ],
        "wrong_instance_mapping_contradicted": alias_status["unique_last_writers"][
            "ee_ori_mat"
        ]["same_ndarray_object"]
        and alias_status["unique_last_writers"]["ee_pos"]["same_ndarray_object"]
        and alias_status["unique_last_writers"]["initial_joint"][
            "same_ndarray_object"
        ],
        "alias_class_absent_from_frozen_taxonomy": (
            "CONTROLLER_NDARRAY_ALIAS_IN_PLACE_RESTORE_OVERWRITE"
            not in protocol_text
        ),
        "a3_mapped_to_10": recon["a3_frozen_classification"]
        == "10. UNRESOLVED",
        "a4_not_authorized": recon["a4_conditional_repair_authorized"] is False
        and recon["track_a"]["A4"] == "NOT_AUTHORIZED_NOT_RUN",
        "a5_a7_not_run": all(
            recon["track_a"][stage] == "NOT_RUN"
            for stage in ("A5", "A6", "A7")
        ),
        "tracks_b_f_not_run": recon["tracks_b_to_f"]
        == "NOT_RUN_DUE_TO_SEQUENTIAL_TRACK_A_STOP",
        "formal_branch_files_zero": len([path for path in branch_files if path.is_file()])
        == 0
        and recon["formal_s4_branches"] == 0,
        "no_restore_repair": alias_status["restore_repair"]
        == "NOT_AUTHORIZED_NOT_RUN",
        "automatic_retry_false": recon["automatic_retry"] is False,
    }
    status = (
        "P1_R6R2_S4_S6_TRACK_A_RECONCILIATION_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_R6R2_S4_S6_TRACK_A_RECONCILIATION_INDEPENDENT_VALIDATION_FAILED"
    )
    report = {
        "schema_version": "c3g_p1_r6r2_s4_s6_track_a_reconciliation_independent_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "independent_a3_mapping": "10. UNRESOLVED",
        "independent_repair_authority": "NOT_AUTHORIZED",
        "reconciliation_sha256": sha256_file(RECON),
        "imports_restore": False,
        "imports_probe": False,
        "imports_formal_runner": False
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(status)
    print(f"{report['checks_passed']}/{report['checks_total']}")
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
