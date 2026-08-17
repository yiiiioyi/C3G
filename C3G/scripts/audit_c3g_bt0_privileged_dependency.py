#!/usr/bin/env python3
"""Outcome-blind BT0-S1 audit of S4/R6 candidate observation dependencies."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt0_evidence_lock"
BRANCH_ROWS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
SOURCE_FILES = (
    ROOT / "c3g/experiments/f4_task5_generator.py",
    ROOT / "c3g/experiments/f5_task5_family_evaluation.py",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_evidence(path: Path) -> dict[str, Any]:
    text = path.read_text()
    patterns = {
        "direct_body_pose_access": r"body_xpos|body_xquat",
        "simulator_object_lookup": r"obj_body_id|\.sim\.data",
        "world_pose_helper": r"def _world_poses",
        "candidate_path_call": r"_world_poses\(adapter\)",
        "explicit_isolation_telemetry": r"object_pose_read|action_path_object_pose_reads",
    }
    matches = {
        name: sorted({int(match.start()) for match in re.finditer(pattern, text)})
        for name, pattern in patterns.items()
    }
    return {
        "path": str(path.relative_to(ROOT)),
        "sha256": sha256_file(path),
        "matches": {name: {"count": len(offsets), "offsets": offsets} for name, offsets in matches.items()},
        "direct_privileged_pattern_present": bool(matches["direct_body_pose_access"] and matches["simulator_object_lookup"]),
        "candidate_path_uses_world_pose_helper": bool(matches["world_pose_helper"] and matches["candidate_path_call"]),
    }


def read_allowed_branch_fields(path: Path) -> tuple[list[dict[str, Any]], str]:
    rows: list[dict[str, Any]] = []
    digest = hashlib.sha256()
    with path.open() as handle:
        for line in handle:
            encoded = line.encode()
            digest.update(encoded)
            if not line.strip():
                continue
            payload = json.loads(line)
            # Deliberately retain only dependency telemetry and identity fields;
            # no terminal success/failure or other scientific outcome fields are
            # copied into the audit artifact.
            rows.append({
                "branch_id": payload.get("branch_id"),
                "candidate_index": payload.get("candidate_index"),
                "candidate_semantic_id": payload.get("candidate_semantic_id"),
                "family_id": payload.get("family_id"),
                "action_path_object_pose_reads": payload.get("action_path_object_pose_reads"),
                "action_path_graph_target_reads": payload.get("action_path_graph_target_reads"),
                "action_path_source_world_target_reads": payload.get("action_path_source_world_target_reads"),
                "simulator_reset_count": payload.get("simulator_reset_count"),
                "schema_version": payload.get("schema_version"),
            })
    return rows, digest.hexdigest()


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_candidate: dict[str, dict[str, Any]] = {}
    candidates = sorted({int(row["candidate_index"]) for row in rows})
    for candidate in candidates:
        subset = [row for row in rows if int(row["candidate_index"]) == candidate]
        object_reads = [int(row["action_path_object_pose_reads"] or 0) for row in subset]
        graph_reads = [int(row["action_path_graph_target_reads"] or 0) for row in subset]
        world_reads = [int(row["action_path_source_world_target_reads"] or 0) for row in subset]
        by_candidate[str(candidate)] = {
            "rows": len(subset),
            "semantic_ids": sorted({row["candidate_semantic_id"] for row in subset}),
            "object_pose_read_rows": sum(value > 0 for value in object_reads),
            "object_pose_reads_min": min(object_reads),
            "object_pose_reads_max": max(object_reads),
            "graph_target_read_rows": sum(value > 0 for value in graph_reads),
            "graph_target_reads_min": min(graph_reads),
            "graph_target_reads_max": max(graph_reads),
            "source_world_target_read_rows": sum(value > 0 for value in world_reads),
            "source_world_target_reads_min": min(world_reads),
            "source_world_target_reads_max": max(world_reads),
        }
    return {
        "rows": len(rows),
        "candidate_counts": dict(Counter(int(row["candidate_index"]) for row in rows)),
        "family_counts": dict(Counter(row["family_id"] for row in rows)),
        "by_candidate": by_candidate,
        "nonbase_candidate_rows": sum(
            int(row["candidate_index"]) != 0
            and int(row["action_path_object_pose_reads"] or 0) > 0
            for row in rows
        ),
        "nonbase_candidate_total": sum(int(row["candidate_index"]) != 0 for row in rows),
        "c2_candidate_index": 2,
        "c2_rows": sum(int(row["candidate_index"]) == 2 for row in rows),
        "c2_object_pose_read_rows": sum(
            int(row["candidate_index"]) == 2 and int(row["action_path_object_pose_reads"] or 0) > 0
            for row in rows
        ),
        "c2_graph_target_read_rows": sum(
            int(row["candidate_index"]) == 2 and int(row["action_path_graph_target_reads"] or 0) > 0
            for row in rows
        ),
    }


def main() -> None:
    if not BRANCH_ROWS.is_file():
        raise SystemExit(f"missing branch evidence: {BRANCH_ROWS}")
    rows, branch_sha = read_allowed_branch_fields(BRANCH_ROWS)
    source = [source_evidence(path) for path in SOURCE_FILES]
    summary = summarize(rows)
    source_direct = any(item["direct_privileged_pattern_present"] for item in source)
    candidate_direct = any(item["candidate_path_uses_world_pose_helper"] for item in source)
    c2_confirmed = summary["c2_rows"] == 162 and summary["c2_object_pose_read_rows"] == 162 and summary["c2_graph_target_read_rows"] == 162
    classification = "PRIVILEGED_DEVELOPMENT_UPPER_BOUND" if (source_direct and candidate_direct and c2_confirmed) else "UNRESOLVED_REQUIRES_FURTHER_AUDIT"
    artifact = {
        "schema_version": "c3g_bt0_privileged_dependency_audit_v1",
        "task_id": "C3G-BT0-S1-PRIVILEGED-DEPENDENCY-AUDIT-20260807-01",
        "status": "PASS_PRIVILEGED_DEPENDENCY_CONFIRMED" if classification.startswith("PRIVILEGED") else "FAIL_CLOSED_UNRESOLVED",
        "classification": classification,
        "outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "automatic_retry": False,
        "source_files": source,
        "branch_rows_path": str(BRANCH_ROWS.relative_to(ROOT)),
        "branch_rows_sha256": branch_sha,
        "allowed_branch_fields_only": [
            "branch_id", "candidate_index", "candidate_semantic_id", "family_id",
            "action_path_object_pose_reads", "action_path_graph_target_reads",
            "action_path_source_world_target_reads", "simulator_reset_count", "schema_version",
        ],
        "telemetry_summary": summary,
        "decision": {
            "main_s4_c2_claim": "DEVELOPMENT_UPPER_BOUND_PENDING_NON_PRIVILEGED_REPLICATION" if classification.startswith("PRIVILEGED") else "NOT_CLASSIFIED",
            "bt1_v3_authorization": "DO_NOT_START_UNTIL_BT0_GATE_REVIEWED" if classification.startswith("PRIVILEGED") else "REQUIRES_REVIEW",
            "scientific_interpretation": "The audited S4 Candidate path directly reads simulator object pose and graph-target state; this is a deployment-interface limitation, not a new rollout outcome.",
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "BT0_PRIVILEGED_DEPENDENCY_AUDIT.json"
    path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    artifact["artifact_sha256"] = sha256_file(path)
    path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(path), "sha256": artifact["artifact_sha256"], "classification": classification, "c2_rows": summary["c2_rows"], "c2_object_pose_read_rows": summary["c2_object_pose_read_rows"]}, indent=2))


if __name__ == "__main__":
    main()
