#!/usr/bin/env python3
"""Outcome-blind fixed preregistration for the privileged feasibility audit."""
import hashlib,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; DEST=ROOT/"outputs/f7_b_harm_collection_v1/label_feasibility_v1"; TARGET=DEST/"F7_B_LABEL_FEASIBILITY_PROTOCOL.json"
def jh(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def main():
 if TARGET.exists():raise RuntimeError("protocol already frozen")
 protocol={
  "schema_version":"c3g_f7_b_label_feasibility_protocol_v1","status":"FROZEN_BEFORE_HARM_OUTCOMES_AVAILABLE",
  "purpose":"CPU-only privileged feasibility audit; not a final visual or online model",
  "sample_unit":"parent-family-candidate pair; repeats are label provenance only",
  "splitting":{"method":"LEAVE_ONE_PARENT_OUT","group":"canonical_row","random_branch_split":False,"folds_per_binary_task":6},
  "tasks":{"rescue":{"population":"BASE_FAILURE stable pairs","positive":"STABLE_RESCUE","negative":"STABLE_SAME_FAILURE"},"harm":{"population":"BASE_SUCCESS stable pairs","positive":"STABLE_HARM","negative":"STABLE_SAME_SUCCESS"},"four_class":{"population":"all stable pairs","classes":["STABLE_RESCUE","STABLE_HARM","STABLE_SAME_SUCCESS","STABLE_SAME_FAILURE"],"role":"AUXILIARY"}},
  "feature_groups":{
   "state":["source_target_xy_distance_m","initial_eef_to_bowl_distance_m","minimum_workspace_margin_m","geometry_bin_one_hot","base_side_one_hot","relative_translation_xyz","source_target_height_relation_m"],
   "family_slot":["family_one_hot","slot_one_hot"],
   "candidate":["family_one_hot","slot_one_hot","duration_normalized","target_count_normalized","source_template_one_hot","gripper_mode_one_hot","variant_contact_z","variant_pregrasp_z","variant_wrist_yaw","variant_lift_scale","variant_extra_hold","residual_amplitude","blind_direction_summary","executed_intervention_translation_norm_mean","executed_intervention_rotation_norm_mean","executed_intervention_endpoint_norm","candidate_base_action_divergence_mean"],
   "forbidden":["canonical_row_id","geometry_fingerprint","random_seed","candidate_outcome","terminal_evidence","label"],
  },
  "models":{
   "M0":"training-fold majority/prevalence baseline","M1":"family/slot-only fixed logistic regression","M2":"state-only fixed logistic regression","M3":"candidate-only fixed logistic regression","M4":"state+candidate fixed logistic regression"
  },
  "fixed_estimator":{"library":"scikit-learn","estimator":"LogisticRegression","C":1.0,"penalty":"l2","solver":"liblinear","class_weight":"balanced","max_iter":1000,"random_state":20260721,"continuous_preprocessing":"StandardScaler fit on training parent folds only","categorical_encoding":"fixed declared one-hot vocabulary"},
  "metrics":["parent_macro_auprc","parent_macro_auroc","precision_at_25pct_coverage","recall_at_precision_0.80","ece_10_equal_width","per_parent_confusion","per_family_performance","parent_bootstrap_difference_2000","prediction_coverage","id_only_memory_risk"],
  "bootstrap":{"unit":"parent","replicates":2000,"seed":20260722,"interval":[0.025,0.975]},
  "pass_gate":{"rescue_parent_coverage_min":4,"harm_parent_coverage_min":3,"stable_harm_pairs_min":12,"m4_parent_macro_auprc_gain_over_best_m1_m2_m3_min":0.05,"m4_better_than_state_only_heldout_parents_min":4,"m4_better_than_family_slot":True,"gain_positive_families_min":2,"repeat_instability_max":0.25,"m4_ece_max":0.20,"requirements_apply_to_each_primary_binary_task":True},
  "route_precedence":["F7_B_LABEL_REPEAT_INSTABILITY","F7_B_RESCUE_FEASIBLE_HARM_DATA_INSUFFICIENT","F7_B_COUNTERFACTUAL_LABEL_NOT_LEARNABLE","F7_B_FULL_COUNTERFACTUAL_LABEL_FEASIBILITY_PASS"],
  "execution_boundary":{"harm_outcome_fields_read":0,"model_fits":0,"visual_training":0,"critic_training":0,"selector_training":0,"calibration":0,"locked":0}
 }
 protocol["protocol_sha256"]=jh(protocol);DEST.mkdir(parents=True,exist_ok=True);tmp=TARGET.with_name("."+TARGET.name+".tmp");tmp.write_text(json.dumps(protocol,indent=2,sort_keys=True)+"\n");os.replace(tmp,TARGET);print(json.dumps({"status":protocol["status"],"hash":protocol["protocol_sha256"]}))
if __name__=="__main__":main()
