#!/usr/bin/env python3
"""Finalize the early F1-R1 route after a core isolated restore failure."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


OLD_REPORT_SHA = "626bbf7bddfa59c08b9c139d139e5c440e5939ce66f27c357690a3feb7da9785"
OLD_MANIFEST_SHA = "cb665e519c3f3b8a285035797979033e06330a817d29f6e8eae3600a948fe127"


def build_disposition(
    report_path: Path,
    manifest_path: Path,
    raw_path: Path,
    old_report_path: Path,
    old_manifest_path: Path,
) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    checks = {
        "formal_status_is_restore_fail": report.get("status") == "LIBERO_PRO_REAL_RESTORE_FAIL",
        "core_restore_hash_failure": report.get("reason")
        == "LiberoStateError: restored state closure hash differs from captured snapshot",
        "snapshot_captured": len(report.get("snapshot_inventories", [])) == 1,
        "snapshot_field_count_203": report.get("snapshot_inventories", [{}])[0].get("state_field_count")
        == 203,
        "no_action_comparison_executed": report.get("comparison_count") == 0,
        "base_screen_not_authorized": report.get("base_screen_authorized") is False,
        "worker_returncode_exact": raw.get("returncode") == 2,
        "manifest_status_exact": manifest.get("status") == report.get("status"),
        "old_report_preserved": sha256_file(old_report_path) == OLD_REPORT_SHA,
        "old_manifest_preserved": sha256_file(old_manifest_path) == OLD_MANIFEST_SHA,
    }
    if not all(checks.values()):
        raise ValueError(f"F1-R1 restore disposition evidence mismatch: {checks}")
    value = {
        "schema_version": "c3g_f1_r1_restore_disposition_v1",
        "route": "BENCHMARK_INCOMPATIBLE_CONFIRMED",
        "reason": "official isolated runtime instantiated, but exact state closure was not restored before any action comparison",
        "checks": checks,
        "source": {
            "report_path": str(report_path),
            "report_file_sha256": sha256_file(report_path),
            "report_canonical_sha256": manifest["report_sha256"],
            "manifest_path": str(manifest_path),
            "manifest_file_sha256": sha256_file(manifest_path),
            "manifest_canonical_sha256": manifest["manifest_sha256"],
            "raw_path": str(raw_path),
            "raw_file_sha256": sha256_file(raw_path),
        },
        "preserved_original_f1_t3": {
            "report_file_sha256": OLD_REPORT_SHA,
            "manifest_file_sha256": OLD_MANIFEST_SHA,
        },
        "downstream": {
            "R1-T5_policy_contract_smoke": "NOT_RUN_RESTORE_GATE_FAILED",
            "R1-T6_base_screen": "NOT_RUN_RESTORE_GATE_FAILED",
            "R1-T7_failure_recoverability": "NOT_RUN_RESTORE_GATE_FAILED",
            "R1-T8_candidate_truth_audit": "NOT_RUN_RESTORE_GATE_FAILED",
            "R1-T9_opportunity_pilot": "NOT_RUN_RESTORE_GATE_FAILED",
            "selector_training": "NOT_AUTHORIZED",
            "critic_training": "NOT_AUTHORIZED",
        },
    }
    canonical = dict(value)
    value["disposition_sha256"] = sha256_json(canonical)
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--old-report", type=Path, required=True)
    parser.add_argument("--old-manifest", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--markdown-output", type=Path, required=True)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu", source_paths=())
    value = build_disposition(
        args.report, args.manifest, args.raw, args.old_report, args.old_manifest
    )
    args.json_output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.markdown_output.write_text(
        "# F1-R1 Restore Gate Disposition\n\n"
        f"Route: `{value['route']}`\n\n"
        "The isolated official runtime instantiated and captured a 203-field snapshot, but the first exact restore "
        "changed the state-closure hash before any action comparison. R1-T5 through R1-T9 are not run; selector "
        "and Critic training remain unauthorized. The original F1-T3 missing-gym failure is preserved.\n",
        encoding="utf-8",
    )
    print(value["route"])


if __name__ == "__main__":
    main()
