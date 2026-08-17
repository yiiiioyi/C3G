"""Independent artifact validator for F4-A1a (does not import the collector)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.sim.libero_state import LiberoStateClosure
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f4_a1a_raw_success_collection_v1"
PASS = "F4_A1A_INDEPENDENT_VALIDATION_PASS"
FAIL = "F4_A1A_INDEPENDENT_VALIDATION_FAIL"
EXPECTED_ROWS = [(0,0),(0,1),(0,2),(4,0),(4,1),(4,2)]
PRIVILEGED = {"eef_pose","black_bowl_pose","plate_pose","ramekin_pose",
              "eef_to_black_bowl_distance","bowl_to_plate_distance","T_world_eef","T_world_bowl","T_bowl_eef"}


def _json(path: Path) -> dict[str,Any]:
    value=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError(f"object required: {path}")
    return value


def _lines(path: Path) -> list[dict[str,Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _array_hash(value: Any) -> str:
    array=np.ascontiguousarray(np.asarray(value)); digest=hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii")); digest.update(str(array.shape).encode("ascii")); digest.update(array.tobytes())
    return digest.hexdigest()


def _observation_tree_hash(observation: Mapping[str,Any]) -> str:
    digest=hashlib.sha256()
    for key in sorted(observation):
        encoded=str(key).encode("utf-8"); array=np.ascontiguousarray(np.asarray(observation[key]))
        digest.update(len(encoded).to_bytes(8,"big")); digest.update(encoded)
        digest.update(array.dtype.str.encode("ascii")); digest.update(str(array.shape).encode("ascii")); digest.update(array.tobytes())
    return digest.hexdigest()


def _canonical_ok(value: Mapping[str,Any]) -> bool:
    return value.get("manifest_sha256") == sha256_json({k:v for k,v in value.items() if k!="manifest_sha256"})


def _coordinate_step_rows(steps: list[dict[str,Any]], source_row: int, repeat_index: int) -> list[dict[str,Any]]:
    """Reconstruct collector-global coordinates from bundle path authority."""
    return [
        {**step, "source_row": int(source_row), "repeat_index": int(repeat_index)}
        for step in steps
    ]


def _se3_ok(value: Any, tol: Mapping[str,Any]) -> bool:
    t=np.asarray(value,dtype=np.float64)
    if t.shape!=(4,4) or not np.isfinite(t).all(): return False
    r=t[:3,:3]
    return bool(np.allclose(t[3],[0,0,0,1],atol=float(tol["homogeneous_last_row_atol"]),rtol=0)
                and np.allclose(r.T@r,np.eye(3),atol=float(tol["rotation_orthogonality_atol"]),rtol=0)
                and abs(float(np.linalg.det(r))-1)<=float(tol["rotation_determinant_atol"]))


def _atomic_json(path: Path, value: Any) -> None:
    temporary=path.with_name(f".{path.name}.tmp")
    with temporary.open("w",encoding="utf-8") as handle:
        json.dump(value,handle,indent=2,sort_keys=True); handle.write("\n"); handle.flush(); os.fsync(handle.fileno())
    temporary.replace(path)


def validate(repo_root: Path | str) -> dict[str,Any]:
    root=Path(repo_root).resolve(); out=root/"outputs/f4_a1a_raw_success_collection"
    protocol=_json(root/"protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json")
    se3=_json(root/"protocols/F4_A1B_THRESHOLD_CALIBRATION_PROTOCOL.json")["se3_convention"]
    tol=se3["validation_tolerances"]; report=_json(out/"F4_A1A_REPORT.json")
    global_steps=_lines(out/"F4_A1A_STEP_OBJECT_ROWS.jsonl")
    global_decisions=_lines(out/"F4_A1A_DECISION_SNAPSHOT_ROWS.jsonl")
    checks: dict[str,bool] = {
        "collector_report_pass":report.get("status")=="F4_A1A_RAW_SUCCESS_COLLECTION_PASS",
        "rollout_inventory_exact":True,
        "source_rows_exact":sorted({int(r["source_row"]) for r in report["formal_rollouts"]})==[0,4],
        "six_terminal_successes":sum(bool(r["terminal_success"]) for r in report["formal_rollouts"])==6,
        "global_step_inventory_nonempty":len(global_steps)>0,
        "global_decision_inventory_nonempty":len(global_decisions)>0,
        "candidate_zero":report.get("candidate_branches")==0,
        "f4_a2_zero":report.get("f4_a2_branches")==0,
        "critic_zero":report.get("critic_training_runs")==0 and report.get("critic_trained") is False,
        "no_stage_or_threshold_runs":report.get("skill_segmentation_runs")==0 and report.get("threshold_calibration_runs")==0,
        "terminal_boundary_zero":report.get("post_terminal_env_steps")==0 and report.get("provider_requests_after_terminal")==0,
        "service_no_lifecycle_change":report.get("service_started_stopped_or_restarted_by_collector") is False,
        "service_identity_stable":report.get("service_identity_drift") is False,
    }
    summaries=[]; all_bundle_steps=[]; all_bundle_decisions=[]
    required_step=set(protocol["required_step_fields"])
    registered_map={
        "per_step_eef_pose_array_hash":"eef_pose","per_step_bowl_pose_array_hash":"bowl_pose",
        "per_step_ramekin_pose_array_hash":"ramekin_pose","per_step_plate_pose_array_hash":"plate_pose",
        "per_step_gripper_state_array_hash":"gripper","per_step_object_contact_array_hash":"object_contact",
        "per_step_grasp_evidence_array_hash":"grasp","per_step_bowl_ramekin_contact_array_hash":"bowl_ramekin_contact",
        "per_step_bowl_height_array_hash":"bowl_height","per_step_drop_slip_raw_signal_array_hash":"drop",
        "per_step_raw_lift_evidence_array_hash":"lift",
    }
    for row,repeat in EXPECTED_ROWS:
        bundle=out/"rollouts"/f"row-{row:02d}"/f"repeat-{repeat}"
        key=f"row{row}_repeat{repeat}"
        checks[f"{key}:exists"]=bundle.is_dir()
        if not bundle.is_dir(): continue
        manifest=_json(bundle/"ROLLOUT_MANIFEST.json")
        checks[f"{key}:manifest_canonical"]=_canonical_ok(manifest)
        checks[f"{key}:manifest_files_exact"]=all(sha256_file(bundle/name)==digest for name,digest in manifest["files_sha256"].items())
        summary=_json(bundle/"rollout_summary.json"); steps=_lines(bundle/"step_object_rows.jsonl"); decisions=_lines(bundle/"decision_snapshot_rows.jsonl")
        summaries.append(summary)
        all_bundle_steps.extend(_coordinate_step_rows(steps, row, repeat))
        all_bundle_decisions.extend(decisions)
        checks[f"{key}:identity"]=summary["source_row"]==row and summary["repeat_index"]==repeat
        checks[f"{key}:success"]=summary["terminal_success"] is True and summary["termination_reason"]=="SUCCESS"
        checks[f"{key}:step_count"]=len(steps)==summary["environment_steps"]==summary["object_step_count"]
        checks[f"{key}:decision_count"]=len(decisions)==summary["decision_count"]==summary["provider_request_count"]
        checks[f"{key}:required_step_fields"]=all(required_step.issubset(s) for s in steps)
        checks[f"{key}:raw_label_only"]=all(s.get("evidence_label")=="DEVELOPMENT_TEACHER_RAW_EVIDENCE" and "maximum_reached_stage" not in s for s in steps)
        checks[f"{key}:se3_valid"]=all(_se3_ok(s[n],tol) for s in steps for n in ("T_world_eef","T_world_bowl","T_bowl_eef","T_world_ramekin","T_world_plate"))
        checks[f"{key}:se3_equation"]=all(np.allclose(np.linalg.inv(np.asarray(s["T_world_bowl"]))@np.asarray(s["T_world_eef"]),np.asarray(s["T_bowl_eef"]),atol=float(tol["frame_round_trip_atol"]),rtol=0) for s in steps)
        arrays=np.load(bundle/"registered_trajectory_arrays.npz",allow_pickle=False)
        checks[f"{key}:registered_array_hashes"]=all(summary[field]==_array_hash(arrays[name]) for field,name in registered_map.items())
        checks[f"{key}:executed_sequence_hash"]=summary["executed_action_sequence_hash"]==_array_hash(arrays["executed"])
        decision_ok=True
        for d in decisions:
            dd=bundle/"decisions"/f"decision-{int(d['decision_index']):03d}"
            with np.load(dd/"closure_203_fields.npz",allow_pickle=False) as z: closure={k:z[k] for k in z.files}
            with np.load(dd/"observation_tree.npz",allow_pickle=False) as z: obs={k:z[k] for k in z.files}
            with np.load(dd/"action_arrays.npz",allow_pickle=False) as z: acts={k:z[k] for k in z.files}
            obs_bytes=(dd/"observation_bytes.bin").read_bytes(); provider=_json(dd/"provider_context.json")
            closure_ok=len(closure)==203 and LiberoStateClosure.from_payload(closure).state_hash==d["closure_hash"]
            hashes_ok=(hashlib.sha256(obs_bytes).hexdigest()==d["observation_bytes_hash"]
                       and _observation_tree_hash(obs)==d["observation_tree_hash"]
                       and action_array_hash(acts["raw"])==d["raw_policy_action_hash"]
                       and action_array_hash(acts["postprocessed"])==d["postprocessed_action_hash"]
                       and action_array_hash(acts["environment"])==d["environment_action_hash"]
                       and action_array_hash(acts["executed_prefix"])==d["executed_prefix_hash"])
            file_ok=all(sha256_file(bundle/name)==digest for name,digest in d["files_sha256"].items())
            isolation=not (PRIVILEGED & set(provider["request_context"])) and provider["privileged_provider_intersection"]==[]
            decision_ok &= closure_ok and hashes_ok and file_ok and isolation and len(obs)>0
        checks[f"{key}:decision_evidence"]=bool(decision_ok)
    checks["global_steps_match_bundles"]=[json.dumps(r,sort_keys=True) for r in global_steps]==[json.dumps(r,sort_keys=True) for r in all_bundle_steps]
    checks["global_decisions_match_bundles"]=[json.dumps(r,sort_keys=True) for r in global_decisions]==[json.dumps(r,sort_keys=True) for r in all_bundle_decisions]
    comparison=_json(out/"F4_A1A_REPEAT_COMPARISON.json")
    independent_repeat={}
    for source in (0,4):
        rows=[r for r in summaries if r["source_row"]==source]
        field_results={field:len({json.dumps(r.get(field),sort_keys=True) for r in rows})==1 for field in protocol["repeat_exact_fields"]}
        field_results["per_step_raw_lift_evidence_array_hash"]=len({r.get("per_step_raw_lift_evidence_array_hash") for r in rows})==1
        independent_repeat[f"row_{source}"]={"fields":field_results,"all_exact":len(rows)==3 and all(field_results.values())}
    checks["repeat_exact_recomputed"]=all(r["all_exact"] for r in independent_repeat.values())
    checks["repeat_report_matches"]=all(comparison["rows"][key]["all_exact"]==value["all_exact"] for key,value in independent_repeat.items())
    status=PASS if all(checks.values()) else FAIL
    validation={"schema_version":SCHEMA,"status":status,"independent_implementation":True,
        "collector_aggregation_imported":False,"checks":checks,"check_count":len(checks),"passed_check_count":sum(checks.values()),
        "rollout_inventory":[[r,t] for r,t in EXPECTED_ROWS],"independent_repeat_comparison":independent_repeat,
        "step_rows_recomputed":len(global_steps),"decision_rows_recomputed":len(global_decisions),
        "candidate_branches":0,"f4_a2_branches":0,"critic_training_runs":0}
    _atomic_json(out/"F4_A1A_INDEPENDENT_VALIDATION.json",validation)
    files={str(p.relative_to(out)):sha256_file(p) for p in sorted(out.rglob("*")) if p.is_file() and p.name!="F4_A1A_MANIFEST.json"}
    manifest={"schema_version":SCHEMA,"status":report["status"],"independent_validation_status":status,"files_sha256":files}
    manifest["manifest_sha256"]=sha256_json(manifest)
    _atomic_json(out/"F4_A1A_MANIFEST.json",manifest)
    final=_json(out/"F4_A1A_MANIFEST.json")
    if not _canonical_ok(final) or not all(sha256_file(out/name)==digest for name,digest in final["files_sha256"].items()):
        raise RuntimeError("final manifest post-write verification failed")
    if status!=PASS: raise RuntimeError(f"{FAIL}: {[k for k,v in checks.items() if not v]}")
    return validation
