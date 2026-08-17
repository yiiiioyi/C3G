#!/usr/bin/env python3
"""Independent F7-C utility-graph validator; does not import the runner."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "outputs/f7_b_harm_collection_v1"
OLD_C = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"
OUT = ROOT / "outputs/f7_cd_utility_graph_feasibility_v1"
TARGET = OUT / "F7_C_UTILITY_GRAPH_INDEPENDENT_VALIDATION.json"
UTILITY = {"STABLE_RESCUE": 1, "STABLE_SAME_SUCCESS": 1, "STABLE_HARM": 0, "STABLE_SAME_FAILURE": 0}
SIDES = ("BASE_FAILURE", "BASE_SUCCESS")


def canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
def object_hash(value): return hashlib.sha256(canonical(value)).hexdigest()
def file_hash(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text())
def self_hash(document, field): return object_hash({key: value for key, value in document.items() if key != field}) == document[field]


def atomic_json(path, value):
    tmp = path.with_name(f".{path.name}.tmp"); tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n"); os.replace(tmp, path)


def effects(rows, side):
    subset = [row for row in rows if row["base_side"] == side]
    parents = sorted({row["canonical_row"] for row in subset}); coords = sorted({(row["family_id"], row["candidate_index"]) for row in subset})
    lookup = {(row["canonical_row"], row["family_id"], row["candidate_index"]): UTILITY[row["label"]] for row in subset}
    y = np.asarray([[lookup[(parent, family, index)] for family, index in coords] for parent in parents], dtype=float); grand = float(y.mean())
    pm, cm = y.mean(axis=1), y.mean(axis=0); fitted = pm[:, None] + cm[None, :] - grand
    total = float(np.sum((y-grand)**2)); pss = float(len(coords)*np.sum((pm-grand)**2)); css = float(len(parents)*np.sum((cm-grand)**2)); iss = float(np.sum((y-fitted)**2))
    return {"parent": pss/total, "candidate": css/total, "interaction": iss/total}, abs(total-pss-css-iss)


def preferences(rows):
    records, audit = [], {}
    for parent in sorted({row["canonical_row"] for row in rows}):
        subset = sorted([row for row in rows if row["canonical_row"] == parent and row["candidate_index"] > 0], key=lambda row: row["pair_id"]); unequal=tied=0
        for i in range(len(subset)):
            for j in range(i+1,len(subset)):
                left,right=subset[i],subset[j]; lu,ru=UTILITY[left["label"]],UTILITY[right["label"]]
                if lu==ru: tied+=1; continue
                preferred,dispreferred=(left,right) if lu>ru else (right,left)
                records.append({"parent":parent,"base_side":left["base_side"],"preferred_pair_id":preferred["pair_id"],"dispreferred_pair_id":dispreferred["pair_id"],"utility_gap":1}); unequal+=1
        audit[str(parent)]={"intervention_candidates":len(subset),"unequal_preference_pairs":unequal,"tied_pairs_excluded":tied}
    return records,audit


def ndcg(y, score, ids):
    order=sorted(range(len(y)),key=lambda i:(-score[i],ids[i])); ideal=sorted(range(len(y)),key=lambda i:(-y[i],ids[i]))
    dcg=sum(y[i]/np.log2(rank+2) for rank,i in enumerate(order)); idcg=sum(y[i]/np.log2(rank+2) for rank,i in enumerate(ideal)); return float(dcg/idcg if idcg else 1)


def recompute_metrics(predictions, models):
    parents=sorted({row["canonical_row"] for row in predictions}); side="BASE_FAILURE" if predictions[0]["label"] in ("STABLE_RESCUE","STABLE_SAME_FAILURE") else "BASE_SUCCESS"; result={}
    for model in models:
        pp={}
        for parent in parents:
            subset=[row for row in predictions if row["canonical_row"]==parent]; y=[row["terminal_utility"] for row in subset]; score=[row["score"][model] for row in subset]; ids=[row["pair_id"] for row in subset]
            pairs=[(i,j) for i in range(len(y)) for j in range(i+1,len(y)) if y[i]!=y[j]]; vals=[]
            for i,j in pairs:
                preferred,other=(i,j) if y[i]>y[j] else (j,i); vals.append(1 if score[preferred]>score[other] else (.5 if score[preferred]==score[other] else 0))
            top=sorted(range(len(y)),key=lambda i:(-score[i],ids[i]))[0]
            pp[str(parent)]={"pairwise_accuracy":float(np.mean(vals)),"ndcg":ndcg(y,score,ids),"top1_is_rescue":subset[top]["label"]=="STABLE_RESCUE","top1_is_harm":subset[top]["label"]=="STABLE_HARM"}
        result[model]={"parent_macro_pairwise_accuracy":float(np.mean([x["pairwise_accuracy"] for x in pp.values()])),"parent_macro_ndcg":float(np.mean([x["ndcg"] for x in pp.values()])),"top1_rescue_parents":sum(x["top1_is_rescue"] for x in pp.values()) if side=="BASE_FAILURE" else None,"top1_harm_parents":sum(x["top1_is_harm"] for x in pp.values()) if side=="BASE_SUCCESS" else None}
    return result


def metrics_match(calc,published):
    return all(abs(calc[m][k]-published[m][k])<1e-12 if isinstance(calc[m][k],float) else calc[m][k]==published[m][k] for m in calc for k in calc[m])


def main():
    if TARGET.exists(): raise RuntimeError("validation exists")
    t0=load(OUT/"F7_CD_UTILITY_GRAPH_T0.json"); protocol=load(OUT/"F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json"); structure=load(OUT/"F7_C_UTILITY_STRUCTURE_AUDIT.json"); prefs=load(OUT/"F7_C_PAIRWISE_PREFERENCES.json"); pairwise=load(OUT/"F7_C_PAIRWISE_FEASIBILITY.json"); prefix=load(OUT/"F7_C_EXISTING_PREFIX_UTILITY_AUDIT.json"); route=load(OUT/"F7_C_UTILITY_GRAPH_ROUTE.json"); rows=load(B/"counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json")["rows"]
    checks={}
    checks["t0_protocol_self_hash"]=self_hash(t0,"t0_sha256") and self_hash(protocol,"protocol_sha256")
    checks["result_self_hashes"]=self_hash(structure,"structure_sha256") and self_hash(prefs,"preferences_sha256") and self_hash(pairwise,"pairwise_sha256") and self_hash(prefix,"prefix_sha256") and self_hash(route,"route_sha256")
    checks["route_file_hashes"]=route["protocol_sha256"]==file_hash(OUT/"F7_C_UTILITY_GRAPH_OFFLINE_PROTOCOL.json") and route["structure_sha256"]==file_hash(OUT/"F7_C_UTILITY_STRUCTURE_AUDIT.json") and route["preferences_sha256"]==file_hash(OUT/"F7_C_PAIRWISE_PREFERENCES.json") and route["pairwise_sha256"]==file_hash(OUT/"F7_C_PAIRWISE_FEASIBILITY.json") and route["prefix_sha256"]==file_hash(OUT/"F7_C_EXISTING_PREFIX_UTILITY_AUDIT.json")
    checks["dataset_table_exact"]=len(structure["parent_family_candidate_label_table"])==288 and structure["parent_family_candidate_label_table"]==[{key:row[key] for key in ("pair_id","canonical_row","base_side","family_id","candidate_index","label")}|{"terminal_utility":UTILITY[row["label"]]} for row in rows]
    consistency=True
    for side,section in structure["family_index_cross_parent_consistency"].items():
        for coord,item in section["coordinates"].items():
            family,index=coord.rsplit("/candidate-",1); subset=[row for row in rows if row["base_side"]==side and row["family_id"]==family and row["candidate_index"]==int(index)]; counts=Counter(row["label"] for row in subset); consistency &= item["label_counts"]==dict(sorted(counts.items())) and abs(item["consistency"]-max(counts.values())/len(subset))<1e-12
    checks["consistency_recomputed"]=consistency
    effect_ok=True
    for side in SIDES:
        calc,error=effects(rows,side); pub=structure["variance_effects"][side]; effect_ok &= all(abs(calc[k]-pub["effect_fraction"][k])<1e-12 for k in calc) and abs(error-pub["decomposition_closure_error"])<1e-12
    checks["effects_recomputed"]=effect_ok
    calc_prefs,calc_audit=preferences(rows); checks["preferences_recomputed"]=calc_prefs==prefs["preferences"] and calc_audit==prefs["per_parent_audit"] and len(calc_prefs)==prefs["preference_count"]
    models=["candidate_linear","interaction_linear","coordinate_prior","old_static_m4"]; rank_ok=True; split_ok=True; old_scores=True
    lopo=load(B/"label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json"); old={task:{row["pair_id"]:row["probability"]["M4"] for row in lopo[task]["predictions"]} for task in ("rescue","harm")}
    for key,task in (("base_failure","rescue"),("base_success","harm")):
        doc=pairwise[key]; calc=recompute_metrics(doc["predictions"],models); rank_ok &= metrics_match(calc,doc["metrics"]); split_ok &= all(fold["held_out_parent"] not in fold["train_parents"] and len(fold["train_parents"])==5 for fold in doc["folds"])
        for row in doc["predictions"]:
            expected=old[task][row["pair_id"]] if task=="rescue" else 1-old[task][row["pair_id"]]; old_scores &= abs(row["score"]["old_static_m4"]-expected)<1e-12
    checks["pairwise_metrics_recomputed"]=rank_ok; checks["lopo_isolation"]=split_ok; checks["old_m4_reference_exact"]=old_scores
    pg=protocol["pairwise_feasibility_gate"]; fm=pairwise["base_failure"]["metrics"][protocol["pairwise_primary_model"]]; sm=pairwise["base_success"]["metrics"][protocol["pairwise_primary_model"]]
    pair_pass=fm["parent_macro_pairwise_accuracy"]>=pg["pairwise_accuracy_min_each_side"] and sm["parent_macro_pairwise_accuracy"]>=pg["pairwise_accuracy_min_each_side"] and fm["parent_macro_ndcg"]>=pg["ndcg_min_each_side"] and sm["parent_macro_ndcg"]>=pg["ndcg_min_each_side"] and fm["top1_rescue_parents"]>=pg["top1_rescue_parents_min"] and sm["top1_harm_parents"]<=pg["top1_harm_parents_max"]
    checks["pairwise_gate_recomputed"]=pair_pass==pairwise["pairwise_utility_feasible"]
    prefix_ok=True
    for key in ("base_failure","base_success"):
        calc=recompute_metrics(prefix[key]["predictions"],["old_static_m4","prefix_10pct","prefix_25pct"]); prefix_ok &= metrics_match(calc,prefix[key]["metrics"])
    checks["prefix_metrics_recomputed"]=prefix_ok and prefix["new_env_steps"]==0
    eg=protocol["prefix"]["feasibility_gate"]
    def gain(side,metric): return prefix[side]["metrics"]["prefix_25pct"][metric]-prefix[side]["metrics"]["old_static_m4"][metric]
    prefix_pass=gain("base_failure","parent_macro_pairwise_accuracy")>=eg["pairwise_accuracy_gain_min_each_side"] and gain("base_success","parent_macro_pairwise_accuracy")>=eg["pairwise_accuracy_gain_min_each_side"] and gain("base_failure","parent_macro_ndcg")>=eg["ndcg_gain_min_each_side"] and gain("base_success","parent_macro_ndcg")>=eg["ndcg_gain_min_each_side"] and prefix["base_failure"]["metrics"]["prefix_25pct"]["top1_rescue_parents"]>=eg["top1_rescue_parents_min"] and prefix["base_success"]["metrics"]["prefix_25pct"]["top1_harm_parents"]<=eg["top1_harm_parents_max"]
    checks["prefix_gate_recomputed"]=prefix_pass==prefix["prefix_response_feasible"]
    insufficient=load(OLD_C/"F7_C_SUPPORT_DOMAIN_AUDIT.json")["insufficient_parent_diversity"]
    expected="PREFIX_RESPONSE_FEASIBLE" if prefix_pass else ("PAIRWISE_UTILITY_FEASIBLE" if pair_pass else ("INSUFFICIENT_PARENT_DIVERSITY" if insufficient else "COUNTERFACTUAL_STRUCTURE_NOT_TRANSFERABLE"))
    checks["route_recomputed"]=route["status"]==expected and route["route_precedence"]==protocol["route_precedence"] and route["f7_d_authorized"]==(expected in protocol["conditional_f7_d"]["authorized_only_for_routes"])
    checks["fit_inventory"]=pairwise["diagnostic_model_fits"]==route["execution_counters"]["diagnostic_model_fits"]==24 and pairwise["hyperparameter_searches"]==0
    checks["forbidden_zero"]=all(value==0 for key,value in route["execution_counters"].items() if key!="diagnostic_model_fits") and all(value==0 for value in structure["mutation_counts"].values())
    validation={"schema_version":"c3g_f7_c_utility_graph_independent_validation_v1","status":"PASS" if all(checks.values()) else "FAIL","checks_passed":sum(checks.values()),"checks_total":len(checks),"checks":checks,"recomputed_route":expected}; validation["validation_sha256"]=object_hash(validation); atomic_json(TARGET,validation)
    if not all(checks.values()): raise RuntimeError(f"validation failed: {[k for k,v in checks.items() if not v]}")
    print(json.dumps({"status":"PASS","checks":f"{len(checks)}/{len(checks)}","route":expected,"f7_d_authorized":route["f7_d_authorized"]},sort_keys=True))


if __name__=="__main__": main()
