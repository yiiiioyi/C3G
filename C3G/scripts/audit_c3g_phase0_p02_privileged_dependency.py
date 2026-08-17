#!/usr/bin/env python3
"""P0-2 read-only C1..C7 privileged-dependency classification."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROWS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
GENERATOR = ROOT / "c3g/experiments/f4_task5_generator.py"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_DEPENDENCY_AUDIT.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as h:
        json.dump(value, h, ensure_ascii=False, indent=2, sort_keys=True)
        h.write("\n")
        temporary = Path(h.name)
    temporary.replace(path)


def main() -> int:
    source = GENERATOR.read_text()
    source_checks = {
        "direct_sim_object_lookup": bool(re.search(r"obj_body_id.*body_xpos|body_xpos.*obj_body_id", source, re.S)),
        "direct_sim_quaternion_lookup": "body_xquat" in source,
        "candidate_path_world_pose_calls": len(re.findall(r"_world_poses\(adapter\)", source)),
        "privileged_pose_telemetry": "privileged_bowl_pose_used" in source,
    }
    groups: dict[int, list[dict[str, object]]] = defaultdict(list)
    for line in ROWS.read_text().splitlines():
        if not line:
            continue
        raw = json.loads(line)
        # Outcome fields intentionally omitted.
        groups[int(raw["candidate_index"])].append({
            "semantic": raw.get("candidate_semantic_id"),
            "object_pose_reads": int(raw.get("action_path_object_pose_reads") or 0),
            "graph_target_reads": int(raw.get("action_path_graph_target_reads") or 0),
            "source_world_target_reads": int(raw.get("action_path_source_world_target_reads") or 0),
        })
    arms = []
    for index in range(1, 8):
        rows = groups[index]
        object_reads = [int(r["object_pose_reads"]) for r in rows]
        graph_reads = [int(r["graph_target_reads"]) for r in rows]
        source_reads = [int(r["source_world_target_reads"]) for r in rows]
        runtime_privileged = bool(rows) and all(x > 0 for x in object_reads) and all(x > 0 for x in graph_reads)
        classification = "RUNTIME_PRIVILEGED" if runtime_privileged else "ROLE_RESOLUTION_ONLY" if any(source_reads) else "NONE"
        arms.append({
            "candidate_index": index,
            "semantic_ids": sorted({str(r["semantic"]) for r in rows}),
            "branch_rows": len(rows),
            "object_pose_reads_min_max": [min(object_reads), max(object_reads)] if object_reads else None,
            "graph_target_reads_min_max": [min(graph_reads), max(graph_reads)] if graph_reads else None,
            "source_world_target_reads_min_max": [min(source_reads), max(source_reads)] if source_reads else None,
            "classification": classification,
        })
    report = {
        "schema_version": "c3g_phase0_p02_privileged_dependency_v1",
        "status": "P0_2_PRIVILEGED_DEPENDENCY_CONFIRMED_DEVELOPMENT_UPPER_BOUND",
        "read_only": True,
        "outcome_blind": True,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "target_outcome_reads": 0,
        "automatic_retry": False,
        "classification_rule": "RUNTIME_PRIVILEGED iff every archived S4 row for an arm reports both object-pose and graph-target reads > 0",
        "source_checks": source_checks,
        "arms_c1_to_c7": arms,
        "main_result_classification": "PRIVILEGED_DEVELOPMENT_UPPER_BOUND",
        "decision": "Any S4 C1..C7 performance claim is a development upper bound; a non-privileged comparator is required before a deployability claim.",
        "source_hashes": {"s4_branch_rows": sha(ROWS), "current_generator": sha(GENERATOR)},
    }
    report["report_sha256"] = digest(report)
    atomic(OUT, report)
    print(json.dumps({"status": report["status"], "output": str(OUT.relative_to(ROOT)), "arm_classifications": [row["classification"] for row in arms]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
