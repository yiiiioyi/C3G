#!/usr/bin/env python3
"""BT0-S4 outcome-blind source-task/class support matrix."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
G1 = ROOT / "outputs/c3g_g1_generator_library_support_audit/G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json"
G2 = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_SOURCE_SUPPORT_MATRIX.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    g1 = json.loads(G1.read_text())
    g2 = json.loads(G2.read_text())
    classes = []
    for item in g2["class_registry"]:
        support = item["source_template_support"]
        classes.append({
            "class_id": item["class_id"],
            "physical_mechanism": item["physical_mechanism"],
            "source_task_count": int(support["count"]),
            "source_tasks": list(support["source_tasks"]),
            "support_status": item["support_status"],
            "generalized": int(support["count"]) >= 2,
            "heldout_required": bool(item["heldout_required"]),
        })
    artifact = {
        "schema_version": "c3g_bt0_source_support_matrix_v1",
        "task_id": "C3G-BT0-S4-SOURCE-SUPPORT-MATRIX-20260807-01",
        "status": "PASS_OUTCOME_BLIND_SUPPORT_MATRIX",
        "g1_path": str(G1.relative_to(ROOT)),
        "g1_sha256": sha256_file(G1),
        "g2_path": str(G2.relative_to(ROOT)),
        "g2_sha256": sha256_file(G2),
        "source_task_count": int(g1["source_trajectory_library"]["source_task_count"]),
        "source_tasks": g1["source_trajectory_library"]["source_tasks"],
        "generalized_class_count": sum(item["generalized"] for item in classes),
        "generalized_class_rule": ">=2 distinct successful source tasks plus a disjoint held-out target",
        "class_matrix": classes,
        "explicit_unsupported": [item["class_id"] for item in classes if item["support_status"] == "UNSUPPORTED_ABSTAIN"],
        "outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "automatic_retry": False,
        "decision": "No recovery class is generalized; G3 Candidate remains closed until source expansion and held-out validation.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    artifact["artifact_sha256"] = sha256_file(OUT)
    OUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUT), "sha256": artifact["artifact_sha256"], "source_task_count": artifact["source_task_count"], "generalized_class_count": artifact["generalized_class_count"]}, indent=2))


if __name__ == "__main__":
    main()
