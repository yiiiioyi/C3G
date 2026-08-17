#!/usr/bin/env python3
"""Independent validator for BT0-S2; recomputes paired counts without importing runners."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/P1_S5_FROZEN_METRICS.json"
AUDIT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PROSPECTIVE_STATISTICS.json"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_PROSPECTIVE_STATISTICS_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def exact_two_sided(discordant: int, rescue: int) -> float:
    threshold = math.comb(discordant, rescue)
    return sum(math.comb(discordant, k) for k in range(discordant + 1) if math.comb(discordant, k) <= threshold) / (2.0 ** discordant)


def main() -> None:
    audit = json.loads(AUDIT.read_text())
    source = json.loads(SOURCE.read_text())
    rows = source["parent_rows"]
    base = [int(row["base_success"]) for row in rows]
    c2 = [int(row["candidate2_success"]) for row in rows]
    rescue = sum(b == 0 and c == 1 for b, c in zip(base, c2))
    harm = sum(b == 1 and c == 0 for b, c in zip(base, c2))
    checks = {
        "audit_schema": audit.get("schema_version") == "c3g_bt0_prospective_statistics_v1",
        "source_sha_exact": audit.get("source_sha256") == sha256_file(SOURCE),
        "n_parents_exact": len(rows) == 54 and audit.get("n_parents") == 54,
        "base_count_exact": sum(base) == 22 and audit.get("base_success") == 22,
        "c2_count_exact": sum(c2) == 43 and audit.get("candidate2_success") == 43,
        "rescue_exact": rescue == 26 and audit.get("rescue") == 26,
        "harm_exact": harm == 5 and audit.get("harm") == 5,
        "mcnemar_exact": audit.get("exact_mcnemar_two_sided") == exact_two_sided(31, 26),
        "c2_primary_label": audit.get("primary_label") == "C2_PROSPECTIVE_FROZEN_PRIMARY",
        "c1_exploratory_label": audit.get("c1_label") == "C1_POST_S4_EXPLORATORY_NOT_PRIMARY",
        "oracle_upper_bound_label": audit.get("oracle_label") == "ORACLE_AT_K_UPPER_BOUND_ONLY",
        "no_new_execution": audit.get("new_outcome_fields_read") == 0 and audit.get("simulator_started") == 0 and audit.get("provider_requests") == 0 and audit.get("candidate_executions") == 0,
    }
    result = {
        "schema_version": "c3g_bt0_prospective_statistics_independent_validation_v1",
        "task_id": "C3G-BT0-S2-PROSPECTIVE-STATISTICS-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "audit_sha256": sha256_file(AUDIT),
        "source_sha256": sha256_file(SOURCE),
        "runner_imported": False,
        "new_outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
    }
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result["artifact_sha256"] = sha256_file(OUT)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUT), "sha256": result["artifact_sha256"], "status": result["status"], "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
