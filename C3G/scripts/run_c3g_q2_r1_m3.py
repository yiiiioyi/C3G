#!/usr/bin/env python3
"""Execute the preregistered M3 V2 pilot; no retry or prefix resume."""
from __future__ import annotations

import json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.experiments.f6_r2_execution import _atomic_json, _atomic_jsonl, _json, _jsonl, _preflight, _run_branch
from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m3_generator_v2_pilot"
EXEC = OUT / "execution"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
V2 = "STAGE_CONDITIONED_RELATIONAL_GRAMMAR_K8"


def main() -> None:
    protocol = _json(OUT / "C3G_Q2_R1_M3_PROTOCOL.json")
    validation = _json(OUT / "C3G_Q2_R1_M3_PROTOCOL_INDEPENDENT_VALIDATION.json")
    if protocol["status"] != "C3G_Q2_R1_M3_PREREGISTERED_NOT_RUN" or validation["status"] != "PASS":
        raise RuntimeError("M3 protocol authority invalid")
    if EXEC.exists():
        raise RuntimeError("M3 execution is not fresh; automatic retry forbidden")
    for name, expected in protocol["implementation_sha256"].items():
        if sha256_file(ROOT / name) != expected:
            raise RuntimeError(f"M3 implementation drift: {name}")

    service = _preflight(ROOT, "c1_oc")
    failures = {int(x["canonical_row"]): x for x in service["parents"] if x["split"] == "discovery"}
    successes = {int(x["canonical_row"]): x for x in _json(ROOT / "outputs/f7_b_harm_collection_v1/F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]}
    parents = {**failures, **successes}
    mapping = _jsonl(OUT / "C3G_Q2_R1_M3_V2_MAPPING.jsonl")
    workload = _jsonl(OUT / "C3G_Q2_R1_M3_NEW_WORKLOAD.jsonl")
    mapping_by = {(int(x["canonical_row"]), int(x["candidate_index"])): x for x in mapping}
    controller = _json(ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json")["closed_loop_controller"]
    graphs = {
        "source_template_row0": _json(ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"),
        "source_template_row4": _json(ROOT / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"),
    }
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    started = datetime.now(timezone.utc).isoformat()
    rows = []
    try:
        for item in workload:
            parent, candidate, repeat = int(item["canonical_row"]), int(item["candidate_index"]), int(item["repeat"])
            coordinate = dict(mapping_by[(parent, candidate)])
            coordinate["coordinate_sha256"] = coordinate["m3_coordinate_sha256"]
            summary = _run_branch(
                root=ROOT, output=EXEC, family=OC, parent=parents[parent], coordinate=coordinate, repeat=repeat,
                base_protocol=service["base_protocol"], schema=service["schema"], client=service["client"],
                identity=service["identity"], identity_sha=service["identity_sha"], graphs=graphs,
                controller=controller, collector_commit=commit, temporary_namespace="c3g-q2-r1-m3",
                summary_extras={
                    "schema_version": "c3g_q2_r1_m3_v2_branch_v1", "family_id": V2,
                    "execution_kernel_family_id": OC, "formal_fraction": 0.5,
                    "full_duration_steps": coordinate["full_duration_steps"], "evidence_mode": "NEW_SIMULATOR",
                    "m3_mapping_coordinate_sha256": coordinate["m3_coordinate_sha256"],
                    "grammar_phase": coordinate["grammar_phase"], "relation_type": coordinate["relation_type"],
                    "infrastructure_failure": False, "action_rejection": False,
                },
                write_branch_launcher_artifacts=True, capture_handoff_snapshot=True,
                request_namespace=f"c3g-q2-r1-m3-v2-fixed050-candidate-{candidate:02d}",
            )
            rows.append(summary)
            print(json.dumps({"complete": len(rows), "of": 126, "row": parent, "candidate": candidate, "repeat": repeat, "success": summary["terminal_success"]}), flush=True)
    except Exception as exc:
        failure = {"schema_version":"c3g_q2_r1_m3_failure_v1","status":"M3_INFRASTRUCTURE_FAIL_CLOSED","completed":len(rows),"error_type":type(exc).__name__,"error":str(exc),"automatic_retry":False,"scientific_route_published":False}
        failure["failure_sha256"] = sha256_json(failure)
        _atomic_json(EXEC / "C3G_Q2_R1_M3_FAILURE_LOCK.json", failure)
        raise

    base_formal = _jsonl(ROOT / protocol["sources"]["m1_formal_rows"])
    selected = set(protocol["parent_inventory"]["parents"])
    baseline = [x for x in base_formal if int(x["canonical_row"]) in selected]
    base_rows = [dict(x, m3_evidence_mode="READ_ONLY_REUSE", m3_family_id=V2) for x in baseline if int(x["candidate_index"]) == 0]
    formal = base_rows + rows
    formal.sort(key=lambda x: (int(x["canonical_row"]), int(x["candidate_index"]), int(x["repeat"])))
    baseline.sort(key=lambda x: (int(x["canonical_row"]), int(x["candidate_index"]), int(x["repeat"])))
    if len(rows) != 126 or len(formal) != 144 or len(baseline) != 144:
        raise RuntimeError("M3 inventory mismatch")
    _atomic_jsonl(EXEC / "C3G_Q2_R1_M3_V2_FORMAL_ROWS.jsonl", formal)
    _atomic_jsonl(EXEC / "C3G_Q2_R1_M3_OC_BASELINE_ROWS.jsonl", baseline)
    completion = {
        "schema_version":"c3g_q2_r1_m3_completion_v1","status":"C3G_Q2_R1_M3_EXECUTION_COMPLETE_PENDING_VALIDATION",
        "v2_formal":144,"v2_reuse":18,"v2_new":126,"oc_baseline_read_only":144,
        "simulator_resets":sum(x["simulator_reset_count"] for x in rows),
        "simulator_steps":sum(x["simulator_step_count"] for x in rows),
        "provider_requests":sum(x["provider_request_count"] for x in rows),
        "infrastructure_failures":sum(bool(x["infrastructure_failure"]) for x in rows),
        "action_rejections":sum(bool(x["action_rejection"]) for x in rows),
        "post_terminal_env_steps":sum(x["post_terminal_env_step_count"] for x in rows),
        "service_identity_sha256":service["identity_sha"],"automatic_retry":False,"started_at_utc":started,
        "completed_at_utc":datetime.now(timezone.utc).isoformat(),
        "v2_rows_sha256":sha256_file(EXEC / "C3G_Q2_R1_M3_V2_FORMAL_ROWS.jsonl"),
        "baseline_rows_sha256":sha256_file(EXEC / "C3G_Q2_R1_M3_OC_BASELINE_ROWS.jsonl"),
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(EXEC / "C3G_Q2_R1_M3_COMPLETION.json", completion)
    print(json.dumps(completion, sort_keys=True))


if __name__ == "__main__": main()
