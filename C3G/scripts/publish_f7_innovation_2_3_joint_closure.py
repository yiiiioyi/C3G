#!/usr/bin/env python3
"""Publish the joint Innovation-2/3 conclusion without implementing Generator V2."""
import hashlib,json,os,tempfile
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];B=ROOT/"outputs/f7_b_harm_collection_v1";C=ROOT/"outputs/f7_c_timing_handoff_v1";OUT=ROOT/"outputs/f7_innovation_2_3_closure_v1"
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def jh(v):return hashlib.sha256(canon(v)).hexdigest()
def fh(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def main():
 if OUT.exists():raise RuntimeError("joint closure exists")
 br=load(B/"label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json");bm=load(B/"label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json");cr=load(C/"F7_C_TIMING_ROUTE.json");cm=load(C/"F7_C_TIMING_METRICS.json");data=load(B/"counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")
 if br["status"]!="F7_B_FULL_COUNTERFACTUAL_LABEL_FEASIBILITY_PASS" or cr["status"] not in ("F7_C_DYNAMIC_HANDOFF_SIGNAL_PRESENT","F7_C_FIXED_SHORT_HANDOFF_SUFFICIENT","F7_C_FULL_DURATION_REQUIRED"):raise RuntimeError("child routes do not authorize joint closure")
 rescue=[r for r in data["rows"] if r["label"]=="STABLE_RESCUE"];harm=[r for r in data["rows"] if r["label"]=="STABLE_HARM"]
 readiness={r["canonical_row"]:r["failure_mechanism"] for r in load(ROOT/"outputs/f6_r2_task5_geometry_generalization/selected_parent_inventory.json")["rows"] if r["split"]=="discovery"};phase=Counter(readiness[r["canonical_row"]] for r in rescue);harmfam=Counter(r["family_id"] for r in harm);harmslot=Counter(str(r["candidate_index"]) for r in harm)
 answers={
  "01_rescue_cross_parent_learnable":{"answer":True,"coverage":bm["coverage"]["rescue_parents"],"m4_parent_macro_auprc":bm["rescue"]["metrics"]["M4"]["parent_macro_auprc"]},
  "02_harm_exists_and_learnable":{"answer":True,"stable_harm_pairs":bm["coverage"]["stable_harm_pairs"],"parent_coverage":bm["coverage"]["harm_parents"],"m4_parent_macro_auprc":bm["harm"]["metrics"]["M4"]["parent_macro_auprc"]},
  "03_state_candidate_vs_state_only":{"rescue_m4_gain_over_best":bm["rescue"]["comparison"]["m4_auprc_gain"],"harm_m4_gain_over_best":bm["harm"]["comparison"]["m4_auprc_gain"],"rescue_better_state_parents":bm["rescue"]["comparison"]["m4_better_state_only_parents"],"harm_better_state_parents":bm["harm"]["comparison"]["m4_better_state_only_parents"]},
  "04_family_slot_memory":{"rescue":bm["rescue"]["comparison"]["id_only_memory_risk"],"harm":bm["harm"]["comparison"]["id_only_memory_risk"],"conclusion":"PASS gate requires M4 to exceed family/slot-only under LOPO"},
  "05_dynamic_handoff_necessary":{"route":cr["status"],"answer":cr["status"]=="F7_C_DYNAMIC_HANDOFF_SIGNAL_PRESENT"},
  "06_resume_verifier":{"decision":cr["design_implication"]},
  "07_fixed_intervention_horizon":{"sufficient":cr["status"]=="F7_C_FIXED_SHORT_HANDOFF_SUFFICIENT","success_preservation":cr["success_preservation"]},
  "08_easy_rescue_failure_phases":{"stable_rescue_pair_counts":dict(phase)},
  "09_harm_families_candidate_types":{"per_family":dict(harmfam),"per_slot":dict(harmslot)},
  "10_v2_object_relations":["EEF-to-source bowl SE(3)","source bowl-to-ramekin support/contact relation","source bowl-to-target plate SE(3)","target plate support/stability relation","source-target displacement/height relation","workspace and obstacle clearance margins"],
  "11_v2_phase_candidate_priorities":{"failure_mechanism_rescue_counts":dict(phase),"harm_family_counts":dict(harmfam),"harm_slot_counts":dict(harmslot),"requirement":"increase diversity where Harm concentrates while preserving high-Rescue contact/grasp/lift modes"},
  "12_missing_data":{"failure_parents":6,"success_parents":6,"limitations":["single task","12 independent parent geometries total","no Calibration or Locked evidence","no multi-object V2 execution"]},
 }
 requirements={"schema_version":"c3g_f7_v2_design_requirements_v1","status":"REQUIREMENTS_ONLY_IMPLEMENTATION_NOT_AUTHORIZED","required_relations":answers["10_v2_object_relations"],"timing_design":cr["design_implication"],"candidate_diversity_requirements":answers["11_v2_phase_candidate_priorities"],"data_requirements":answers["12_missing_data"],"implementation_counts":{"generator_v2":0,"multi_object_relation_generator":0,"bank_mutation":0,"tuning":0}}
 route={"schema_version":"c3g_f7_innovation_2_3_feasibility_route_v1","status":"F7_INNOVATION_2_3_FEASIBILITY_CLOSED","innovation_2_route":br["status"],"innovation_3_route":cr["status"],"innovation_2_route_sha256":fh(B/"label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json"),"innovation_3_route_sha256":fh(C/"F7_C_TIMING_ROUTE.json"),"answers":answers,"stopped_before_generator_v2":True,"forbidden_counts":{"calibration":0,"locked":0,"generator_v2":0,"multi_object_relation_generator":0,"bank_mutation":0,"generator_v1_tuning":0,"discovery_rerun":0,"visual_model_training":0,"critic_deployment":0,"selector_deployment":0}}
 route["route_sha256"]=jh(route);OUT.parent.mkdir(parents=True,exist_ok=True);stage=Path(tempfile.mkdtemp(prefix=".f7_innovation_2_3_closure_v1.",dir=OUT.parent));(stage/"F7_INNOVATION_2_3_FEASIBILITY_ROUTE.json").write_text(json.dumps(route,indent=2,sort_keys=True)+"\n");(stage/"F7_V2_DESIGN_REQUIREMENTS.md").write_text("# F7 V2 Design Requirements\n\nStatus: requirements only; implementation is not authorized.\n\n"+"\n".join(f"- {x}" for x in requirements["required_relations"])+f"\n\nTiming design: `{requirements['timing_design']}`\n");(stage/"F7_V2_DESIGN_REQUIREMENTS.json").write_bytes(canon(requirements)+b"\n");(stage/"F7_COUNTERFACTUAL_LABEL_FEASIBILITY_REPORT.md").write_text((B/"label_feasibility_v1/F7_COUNTERFACTUAL_LABEL_FEASIBILITY_REPORT.md").read_text());(stage/"F7_HANDOFF_TIMING_FEASIBILITY_REPORT.md").write_text((C/"F7_HANDOFF_TIMING_FEASIBILITY_REPORT.md").read_text());(stage/"F7_INNOVATION_2_3_SUMMARY.md").write_text(f"# F7 Innovation 2/3 Summary\n\n- Innovation 2: `{br['status']}`\n- Innovation 3: `{cr['status']}`\n- Joint route: `F7_INNOVATION_2_3_FEASIBILITY_CLOSED`\n- Generator V2 implementation: 0\n\nDetailed answers are frozen in the joint route.\n");os.replace(stage,OUT);print(json.dumps({"status":route["status"],"innovation_2":br["status"],"innovation_3":cr["status"]},sort_keys=True))
if __name__=="__main__":main()
