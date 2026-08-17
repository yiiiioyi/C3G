#!/usr/bin/env python3
"""Freeze the zero-execution attempt-3 launcher-guard correction."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"outputs/f7_d_counterfactual_utility_graph_pilot_v1";TARGET=OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_LAUNCHER_GUARD_REVISION.json"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 if TARGET.exists() or (OUT/"recovery_attempt_3").exists():raise RuntimeError("guard revision not fresh")
 r={"schema_version":"c3g_f7_d_attempt_3_launcher_guard_revision_v1","status":"F7_D_ATTEMPT_3_LAUNCHER_GUARD_REVISED_NOT_RUN","failed_launch":{"stage":"T0 source guard before preflight","simulator_resets":0,"env_steps":0,"provider_requests":0,"branches":0,"cause":"attempt-2 wrapper path hard-coded in generic recovery runner"},"fix":{"attempt_specific_wrapper_path":True,"attempt_3_t0_version":"V2","scientific_logic_changed":False,"request_namespace_changed":False},"unchanged":{"formal":180,"selection_sha256":fh(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json"),"mapping_sha256":fh(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl"),"attempt_3_protocol_sha256":fh(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json"),"attempt_3_protocol_validation_sha256":fh(OUT/"F7_D_PILOT_RECOVERY_ATTEMPT_3_INDEPENDENT_VALIDATION.json")},"runner_sha256":fh(ROOT/"c3g/experiments/f7_d_utility_pilot_recovery_execution.py")};r["revision_sha256"]=jh(r);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":r["status"],"counters":r["failed_launch"]},sort_keys=True))
if __name__=="__main__":main()
