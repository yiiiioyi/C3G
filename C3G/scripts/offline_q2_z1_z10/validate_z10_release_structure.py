#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[2] / "outputs/c3g_q2_offline_z1_z10_v1"
    template = root / "artifact_release_template"
    sections = ["protocols", "contracts", "parents", "execution", "metrics", "validators", "figures", "docs"]
    manifest = json.loads((root / "Z10_RELEASE_MANIFEST_TEMPLATE.json").read_text())
    access = [json.loads(line) for line in (root / "Z10_EVIDENCE_ACCESS_LOG.jsonl").read_text().splitlines() if line]
    tests = {
        "template_root": (template / "README.md").is_file(),
        "eight_sections": all((template / section / "README.md").is_file() for section in sections),
        "manifest_schema": manifest["schema_version"] == "qcrc_release_manifest_v1",
        "manifest_not_published": manifest["release_status"] == "TEMPLATE_NOT_PUBLISHED",
        "three_evidence_roots": set(manifest["evidence_roots"]) == {"authority", "control", "execution"},
        "failure_locks_registered": "historical_failure_locks" in manifest,
        "license_privacy_required": manifest["license_review"] == manifest["privacy_review"] == "REQUIRED",
        "single_access_record": len(access) == 1,
        "s4_outcome_blind": access[0]["current_s4_outcome_read"] is False and access[0]["current_s4_branch_content_read"] is False,
        "no_runtime_actions": all(access[0][key] == 0 for key in ["simulator_reset", "env_step", "provider_request", "candidate_execution"]),
    }
    report = {"status": "Z10_RELEASE_STRUCTURE_VALIDATION_PASS" if all(tests.values()) else "Z10_RELEASE_STRUCTURE_VALIDATION_FAIL", "checks": tests, "checks_passed": sum(tests.values()), "checks_total": len(tests)}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(tests.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
