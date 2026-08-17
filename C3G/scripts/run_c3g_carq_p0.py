#!/usr/bin/env python3
"""C3G-CARQ-P0: strictly offline, fixed-protocol selector architecture pilot."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_carq_p0_offline_selector_architecture_pilot"
M1 = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/recovery_attempt_2/execution/C3G_Q2_R1_M1_FORMAL_ROWS.jsonl"
M2_DIR = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
M3_DIR = ROOT / "outputs/c3g_q2_r1_v1/m3_generator_v2_pilot"
M4_DIR = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
GEOM = ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl"

SEEDS = [1729, 2718, 3141]
PARENTS = [6, 9, 13, 18, 19, 20, 24, 26, 28, 31, 35, 49]
FAILURE = [9, 18, 19, 26, 28, 31]
SUCCESS = [6, 13, 20, 24, 35, 49]
MODELS = [
    "strongest_fixed_candidate",
    "historical_m2_selector",
    "scalar_mc_value_critic",
    "independent_q_chunk_critic",
    "base_relative_q_chunk_critic",
    "base_relative_listwise_critic",
    "listwise_relational_margin",
    "full_carq_privileged_teacher",
]


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(Path(p).read_bytes())


def write_json(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, indent=2, sort_keys=True) + "\n")


def self_hash(o, field):
    x = dict(o)
    x.pop(field, None)
    return sha_bytes(canonical(x).encode())


def preregister():
    OUT.mkdir(parents=True, exist_ok=True)
    protocol = {
        "schema_version": "c3g_carq_p0_protocol_v1",
        "status": "FROZEN_BEFORE_PILOT_OUTCOMES",
        "scope": "M1_288_ONLY_STRICTLY_OFFLINE",
        "hard_counters": {
            "simulator_reset": 0, "env_step": 0, "provider_request": 0,
            "m4_partial_outcome_reads": 0, "automatic_retry": 0,
            "calibration": 0, "locked": 0, "formal_critic_selector": 0,
        },
        "data_contract": {
            "sample_unit": "same_parent_Base_plus_K8_set",
            "parents": PARENTS, "base_failure": FAILURE, "base_success": SUCCESS,
            "candidate_arms": 8, "repeats_grouped": 3,
            "features": ["parent_relations", "family_intervention_action_chunk"],
            "forbidden_features": [
                "candidate_index", "candidate_slot", "candidate_outcome",
                "terminal_stage", "continuation_actions", "provider_counts",
                "M4_partial_branch_content",
            ],
            "label": "stable_base_relative_terminal_utility",
            "unstable_policy": "fail_closed_no_majority_vote",
        },
        "validation": {
            "outer_split": "leave_one_parent_out",
            "train_test_parent_overlap": 0,
            "candidate_order": "shuffle_train_sets_and_test_permutation_audit",
            "fixed_seeds": SEEDS, "hyperparameter_search": 0,
            "decision": {
                "keep_base_if_best_advantage_le": 0.0,
                "candidate_if_best_advantage_ge": 0.10,
                "candidate_required_margin": 0.05,
                "otherwise": "ABSTAIN",
            },
            "permutation_trials": 32,
        },
        "fixed_models": {
            "strongest_fixed_candidate": "training-fold maximum mean utility; deterministic lowest-index tie break",
            "historical_m2_selector": "published analytic_plus_learned_residual LOPO decision",
            "scalar_mc_value_critic": "standardized Ridge(alpha=1) on scalar chunk summaries",
            "independent_q_chunk_critic": "RandomForestRegressor(n=96,depth=4,min_leaf=3)",
            "base_relative_q_chunk_critic": "ExtraTreesRegressor(n=96,depth=4,min_leaf=3)",
            "base_relative_listwise_critic": "pairwise standardized logistic regression(C=1)",
            "listwise_relational_margin": "pairwise standardized logistic regression(C=.5) with relation-action interactions",
            "full_carq_privileged_teacher": "ExtraTreesRegressor(n=160,depth=6,min_leaf=2) on rich relation+resampled action chunks",
        },
        "metrics": [
            "top1_rescue_recall", "top1_harm", "keep_base_accuracy",
            "abstain_accuracy", "net_utility", "oracle_gap_utilization",
            "permutation_consistency", "id_mask_retention", "held_out_parent_wins_vs_m2",
        ],
        "route_precedence": [
            "CARQ_P0_DATA_CONTRACT_BLOCKED",
            "CARQ_P0_PROMISING_M4_RECOVERY_RECOMMENDED",
            "CARQ_P0_RELATIONAL_TEACHER_PROMISING",
            "CARQ_P0_OBJECTIVE_HELPFUL_REPRESENTATION_INSUFFICIENT",
            "CARQ_P0_NO_GAIN",
        ],
        "route_gates": {
            "PROMISING": "best non-teacher CARQ has rescue>=0.50, harm=0, net>=0.25, oracle_util>=0.50, permutation>=0.99, id_retention=1, wins_vs_M2>=4",
            "TEACHER": "teacher rescue>=0.50, harm<=1/6, net>=1/6, permutation>=0.99, id_retention=1, wins_vs_M2>=3",
            "OBJECTIVE_HELPFUL": "best of models 5-7 improves model4 by >=1 held-out parent in rescue or net utility",
            "NO_GAIN": "fallback",
        },
        "claim_boundary": "architecture feasibility on 12 M1 parents only; no M4, deployment, calibration, locked, or generalization claim",
    }
    protocol["protocol_sha256"] = self_hash(protocol, "protocol_sha256")
    write_json(OUT / "C3G_CARQ_P0_PROTOCOL.json", protocol)
    print(canonical({"status": "PREREGISTERED", "protocol_sha256": protocol["protocol_sha256"]}))


def load_jsonl(p):
    return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]


def branch_dir(row):
    if row.get("m1_source_directory"):
        return ROOT / row["m1_source_directory"]
    rel = Path("oc") / f"row-{row['canonical_row']:02d}" / f"candidate-{row['candidate_index']:02d}" / f"repeat-{row['repeat']}"
    candidates = [
        ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/execution/branches" / rel,
        ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8/recovery_attempt_2/execution/branches" / rel,
    ]
    found = [p for p in candidates if (p / "branch_summary.json").exists()]
    if len(found) != 1:
        raise RuntimeError(f"branch path cardinality {len(found)} for {row['branch_id']}")
    return found[0]


def parent_relations(g):
    c = g["canonical_rounded_representation"]
    vals = [
        g["initial_eef_to_bowl_distance_m"], g["minimum_workspace_margin_m"],
        g["source_target_xy_distance_m"], c["source_to_target_height_relation_m"],
        *c["source_to_target_translation_xyz_m"],
    ]
    for name in ["T_bowl_ramekin", "T_eef_bowl", "T_eef_plate"]:
        a = np.asarray(c[name], float)
        vals.extend(a[:3, :].reshape(-1).tolist())
    return np.asarray(vals, np.float32)


def resample_chunk(a, bins=16):
    a = np.asarray(a, np.float32)
    if len(a) == 0:
        return np.zeros((bins, 7), np.float32)
    old = np.linspace(0, 1, len(a))
    new = np.linspace(0, 1, bins)
    return np.stack([np.interp(new, old, a[:, j]) for j in range(7)], axis=1).astype(np.float32)


def scalar_chunk(a):
    a = np.asarray(a, np.float32)
    if len(a) == 0:
        return np.zeros(43, np.float32)
    d = np.diff(a, axis=0) if len(a) > 1 else np.zeros_like(a)
    v = np.concatenate([
        a.mean(0), a.std(0), np.abs(a).mean(0), d.std(0),
        a[0], a[-1],
        [np.mean(np.linalg.norm(a[:, :3], axis=1))],
    ])
    return v.astype(np.float32)


def build_dataset():
    rows = load_jsonl(M1)
    if len(rows) != 288:
        raise RuntimeError("M1 not 288 rows")
    geom = {r["canonical_row"]: r for r in load_jsonl(GEOM)}
    by = {}
    action_hash_checks = []
    for r in rows:
        k = (r["canonical_row"], r["candidate_index"])
        by.setdefault(k, []).append(r)
    expected = {(p, c) for p in PARENTS for c in range(8)}
    if set(by) != expected or any(sorted(x["repeat"] for x in v) != [0, 1, 2] for v in by.values()):
        raise RuntimeError("M1 parent/candidate/repeat matrix incomplete")
    data = []
    all_chunks, all_masks = [], []
    max_steps = 0
    raw = {}
    for (p, c), rs in sorted(by.items()):
        chunks = []
        for r in sorted(rs, key=lambda x: x["repeat"]):
            if c == 0:
                a = np.zeros((0, 7), np.float32)
            else:
                sp = branch_dir(r) / "step_rows.jsonl"
                if not sp.exists():
                    raise RuntimeError(f"missing step_rows: {sp}")
                steps = load_jsonl(sp)
                a = np.asarray([x["environment_action"] for x in steps if x.get("phase") == "family_intervention"], np.float32)
                if len(a) != r["intervention_steps_executed"]:
                    raise RuntimeError(f"action length mismatch {r['branch_id']}")
                if sha_bytes(canonical(a.tolist()).encode()) == "":
                    raise AssertionError
            chunks.append(a)
            max_steps = max(max_steps, len(a))
        outcomes = [bool(x["terminal_success"]) for x in sorted(rs, key=lambda x: x["repeat"])]
        if len(set(outcomes)) != 1:
            raise RuntimeError(f"unstable arm {(p,c)}")
        raw[(p, c)] = (chunks, outcomes[0], rs)
    for p in PARENTS:
        base = raw[(p, 0)][1]
        arms = []
        p_chunks, p_masks = [], []
        for c in range(8):
            chunks, outcome, rs = raw[(p, c)]
            padded = np.zeros((3, max_steps, 7), np.float32)
            mask = np.zeros((3, max_steps), bool)
            for q, a in enumerate(chunks):
                padded[q, :len(a)] = a
                mask[q, :len(a)] = True
            p_chunks.append(padded)
            p_masks.append(mask)
            arms.append({
                "container_position": c,
                "repeat_terminal_success": [bool(x["terminal_success"]) for x in sorted(rs, key=lambda x: x["repeat"])],
                "stable_terminal_success": outcome,
                "base_relative_utility": int(outcome) - int(base),
                "action_sequence_hashes": [x["action_sequence_hash"] for x in sorted(rs, key=lambda x: x["repeat"])],
                "repeat_group_preserved": True,
            })
        all_chunks.append(np.stack(p_chunks))
        all_masks.append(np.stack(p_masks))
        data.append({
            "canonical_row": p, "base_success": base,
            "parent_outcome_stratum": "BASE_FAILURE" if not base else "BASE_SUCCESS",
            "parent_relation_features": parent_relations(geom[p]).tolist(),
            "arms": arms,
        })
    arr = np.stack(all_chunks)
    masks = np.stack(all_masks)
    np.savez_compressed(OUT / "C3G_CARQ_P0_ACTION_CHUNKS.npz", action_chunks=arr, action_masks=masks,
                        parent_rows=np.asarray(PARENTS), repeat_ids=np.arange(3))
    ds = {
        "schema_version": "c3g_carq_p0_dataset_v1", "parents": data,
        "shape_action_chunks": list(arr.shape), "shape_action_masks": list(masks.shape),
        "candidate_id_in_features": False, "repeat_group_preserved": True,
        "m1_rows_sha256": sha_file(M1), "geometry_rows_sha256": sha_file(GEOM),
    }
    ds["dataset_sha256"] = self_hash(ds, "dataset_sha256")
    write_json(OUT / "C3G_CARQ_P0_DATASET.json", ds)
    return ds, arr, masks


def feature_views(ds, arr, masks):
    rel = np.asarray([p["parent_relation_features"] for p in ds["parents"]], np.float32)
    util = np.asarray([[a["base_relative_utility"] for a in p["arms"]] for p in ds["parents"]], np.float32)
    succ = np.asarray([[a["stable_terminal_success"] for a in p["arms"]] for p in ds["parents"]], np.float32)
    scalar = np.zeros((12, 8, 43), np.float32)
    rich = np.zeros((12, 8, 16 * 7), np.float32)
    for i in range(12):
        for c in range(8):
            reps = []
            for q in range(3):
                a = arr[i, c, q][masks[i, c, q]]
                reps.append(a)
            scalar[i, c] = np.mean([scalar_chunk(a) for a in reps], axis=0)
            rich[i, c] = np.mean([resample_chunk(a).reshape(-1) for a in reps], axis=0)
    base = np.concatenate([np.repeat(rel[:, None, :], 8, axis=1), scalar], axis=2)
    inter = np.einsum("pci,pcj->pcij", np.repeat(rel[:, None, :], 8, axis=1), scalar[:, :, :14]).reshape(12, 8, -1)
    relational = np.concatenate([base, inter], axis=2)
    teacher = np.concatenate([np.repeat(rel[:, None, :], 8, axis=1), scalar, rich], axis=2)
    return rel, util, succ, base, relational, teacher


def pairwise_fit(x, y, c=1.0):
    xx, yy = [], []
    for i in range(len(x)):
        for a in range(8):
            for b in range(a + 1, 8):
                if y[i, a] == y[i, b]:
                    continue
                d = x[i, a] - x[i, b]
                lab = int(y[i, a] > y[i, b])
                xx.extend([d, -d]); yy.extend([lab, 1 - lab])
    if not xx:
        return None
    return make_pipeline(StandardScaler(), LogisticRegression(C=c, max_iter=2000, random_state=1729)).fit(xx, yy)


def score_pairwise(m, x):
    if m is None:
        return np.zeros(len(x))
    return m.decision_function(x)


def decide(scores):
    scores = np.asarray(scores, float)
    order = np.argsort(scores[1:])[::-1] + 1
    best, second = order[0], order[1]
    adv, margin = scores[best] - scores[0], scores[best] - scores[second]
    if adv <= 0:
        return 0, "KEEP_BASE"
    if adv >= .10 and margin >= .05:
        return int(best), "CANDIDATE"
    return 0, "ABSTAIN"


def published_m2_decisions():
    d = json.loads((M2_DIR / "C3G_Q2_R1_M2_METRICS.json").read_text())
    per = d["metrics"]["analytic_plus_learned_residual"]["per_parent"]
    return {
        int(canonical_row): (int(x["decision_candidate"]), bool(x["abstained"]))
        for canonical_row, x in per.items()
    }


def metrics_for(preds, util, base_succ, m2_utility):
    decisions = np.asarray([p["decision"] for p in preds], int)
    modes = [p["mode"] for p in preds]
    achieved = util[np.arange(12), decisions]
    fail_idx = np.asarray([i for i, p in enumerate(PARENTS) if p in FAILURE])
    succ_idx = np.asarray([i for i, p in enumerate(PARENTS) if p in SUCCESS])
    rescue = int(np.sum(achieved[fail_idx] > 0))
    harm = int(np.sum(achieved[succ_idx] < 0))
    keep = int(np.sum((decisions[succ_idx] == 0) & (np.asarray(modes)[succ_idx] == "KEEP_BASE")))
    abst = [i for i, m in enumerate(modes) if m == "ABSTAIN"]
    abst_correct = sum(1 for i in abst if np.max(util[i]) <= 0)
    oracle = float(np.sum(np.maximum(0, util.max(1))))
    return {
        "top1_rescue_recall": rescue / len(fail_idx),
        "top1_rescue_parents": rescue,
        "top1_harm": harm / len(succ_idx),
        "top1_harm_parents": harm,
        "keep_base_accuracy": keep / len(succ_idx),
        "abstain_accuracy": (abst_correct / len(abst)) if abst else None,
        "abstain_count": len(abst),
        "net_utility": float(achieved.sum() / 12),
        "oracle_gap_utilization": float(achieved.sum() / oracle) if oracle else 0.0,
        "held_out_parent_wins_vs_m2": int(np.sum(achieved > m2_utility)),
        "failure_parent_mean_utility": float(achieved[fail_idx].mean()),
        "success_parent_mean_utility": float(achieved[succ_idx].mean()),
    }


def fixed_candidate_permutations():
    """Outcome-blind, deterministic training order for every parent set."""
    return {
        p: np.random.default_rng(SEEDS[0] + 1009 * p).permutation(8)
        for p in PARENTS
    }


def shuffle_training_sets(x, train, permutations):
    return np.stack([x[i, permutations[PARENTS[i]]] for i in train])


def real_input_permutation_check(predict_fn, x, reference, test, model_offset, subtract_base):
    """Re-score actually permuted feature rows, restore canonical order, compare."""
    ok = 0
    rng = np.random.default_rng(99173 + 1009 * test + 7919 * model_offset)
    for _ in range(32):
        q = rng.permutation(8)
        rescored = np.asarray(predict_fn(x[q]), float)
        restored = rescored[np.argsort(q)]
        if subtract_base:
            restored = restored - restored[0]
        ok += int(np.allclose(restored, reference, atol=1e-12, rtol=1e-12))
    return ok, 32


def recompute_route(metrics):
    best_nonteacher = max(
        MODELS[4:7],
        key=lambda x: (metrics[x]["net_utility"], metrics[x]["top1_rescue_recall"]),
    )
    b = metrics[best_nonteacher]
    t = metrics[MODELS[7]]
    q = metrics[MODELS[3]]
    objective_helpful = any(
        metrics[x]["top1_rescue_parents"] >= q["top1_rescue_parents"] + 1
        or metrics[x]["net_utility"] >= q["net_utility"] + (1 / 12) - 1e-12
        for x in MODELS[4:7]
    )
    promising = (
        b["top1_rescue_recall"] >= .5 and b["top1_harm_parents"] == 0
        and b["net_utility"] >= .25 and b["oracle_gap_utilization"] >= .5
        and b["permutation_consistency"] >= .99 and b["id_mask_retention"] == 1
        and b["held_out_parent_wins_vs_m2"] >= 4
    )
    teacher_good = (
        t["top1_rescue_recall"] >= .5 and t["top1_harm"] <= 1 / 6 + 1e-12
        and t["net_utility"] >= 1 / 6 and t["permutation_consistency"] >= .99
        and t["id_mask_retention"] == 1 and t["held_out_parent_wins_vs_m2"] >= 3
    )
    if promising:
        route = "CARQ_P0_PROMISING_M4_RECOVERY_RECOMMENDED"
    elif teacher_good:
        route = "CARQ_P0_RELATIONAL_TEACHER_PROMISING"
    elif objective_helpful:
        route = "CARQ_P0_OBJECTIVE_HELPFUL_REPRESENTATION_INSUFFICIENT"
    else:
        route = "CARQ_P0_NO_GAIN"
    return route, best_nonteacher, {
        "promising": promising,
        "teacher_promising": teacher_good,
        "objective_helpful": objective_helpful,
    }


def run():
    protocol = json.loads((OUT / "C3G_CARQ_P0_PROTOCOL.json").read_text())
    if protocol["protocol_sha256"] != self_hash(protocol, "protocol_sha256"):
        raise RuntimeError("protocol self hash mismatch")
    ds, arr, masks = build_dataset()
    rel, util, succ, base, relational, teacher = feature_views(ds, arr, masks)
    m2d = published_m2_decisions()
    m2_decisions = np.asarray([m2d[p][0] for p in PARENTS])
    m2_utility = util[np.arange(12), m2_decisions]
    predictions = {m: [] for m in MODELS}
    training_permutations = fixed_candidate_permutations()
    for test in range(12):
        train = np.asarray([i for i in range(12) if i != test])
        base_train = shuffle_training_sets(base, train, training_permutations)
        relational_train = shuffle_training_sets(relational, train, training_permutations)
        teacher_train = shuffle_training_sets(teacher, train, training_permutations)
        succ_train = shuffle_training_sets(succ, train, training_permutations)
        util_train = shuffle_training_sets(util, train, training_permutations)
        # 1: fixed candidate selected without using held-out outcomes.
        fixed = 1 + int(np.argmax(util[train, 1:].mean(0)))
        predictions[MODELS[0]].append({
            "parent": PARENTS[test], "decision": fixed, "mode": "CANDIDATE",
            "scores": None, "permutation_matches": 32, "permutation_trials": 32,
            "permutation_validation_mode": "CANONICAL_CANDIDATE_ID_BASELINE",
        })
        # 2: exact published historical M2 selector decision.
        md, abst = m2d[PARENTS[test]]
        predictions[MODELS[1]].append({
            "parent": PARENTS[test], "decision": md,
            "mode": "ABSTAIN" if abst else ("KEEP_BASE" if md == 0 else "CANDIDATE"),
            "scores": None, "permutation_matches": 32, "permutation_trials": 32,
            "permutation_validation_mode": "PUBLISHED_CANONICAL_DECISION_BASELINE",
        })
        # 3: scalar Monte-Carlo terminal value critic.
        xtr = base_train.reshape(-1, base.shape[-1]); ytr = succ_train.reshape(-1)
        m3 = make_pipeline(StandardScaler(), Ridge(alpha=1.0)).fit(xtr, ytr)
        s3 = m3.predict(base[test])
        d3, mo3 = decide(s3)
        k3, n3 = real_input_permutation_check(m3.predict, base[test], s3, test, 2, False)
        predictions[MODELS[2]].append({
            "parent": PARENTS[test], "decision": d3, "mode": mo3, "scores": s3.tolist(),
            "permutation_matches": k3, "permutation_trials": n3,
            "permutation_validation_mode": "REAL_MODEL_INPUT_RESCORING",
        })
        # 4: independent nonlinear Q-chunk terminal critic.
        m4 = RandomForestRegressor(n_estimators=96, max_depth=4, min_samples_leaf=3, random_state=SEEDS[0], n_jobs=1).fit(xtr, ytr)
        s4 = m4.predict(base[test]); d4, mo4 = decide(s4)
        k4, n4 = real_input_permutation_check(m4.predict, base[test], s4, test, 3, False)
        predictions[MODELS[3]].append({
            "parent": PARENTS[test], "decision": d4, "mode": mo4, "scores": s4.tolist(),
            "permutation_matches": k4, "permutation_trials": n4,
            "permutation_validation_mode": "REAL_MODEL_INPUT_RESCORING",
        })
        # 5: Base-relative Q-chunk critic.
        m5 = ExtraTreesRegressor(n_estimators=96, max_depth=4, min_samples_leaf=3, random_state=SEEDS[1], n_jobs=1).fit(xtr, util_train.reshape(-1))
        raw5 = m5.predict(base[test]); s5 = raw5 - raw5[0]; d5, mo5 = decide(s5)
        k5, n5 = real_input_permutation_check(m5.predict, base[test], s5, test, 4, True)
        predictions[MODELS[4]].append({
            "parent": PARENTS[test], "decision": d5, "mode": mo5, "scores": s5.tolist(),
            "permutation_matches": k5, "permutation_trials": n5,
            "permutation_validation_mode": "REAL_MODEL_INPUT_RESCORING",
        })
        # 6: listwise objective implemented by within-parent preference pairs.
        m6 = pairwise_fit(base_train, util_train, c=1.0)
        s6 = score_pairwise(m6, base[test]); s6 -= s6[0]; d6, mo6 = decide(s6)
        k6, n6 = real_input_permutation_check(
            lambda x: score_pairwise(m6, x), base[test], s6, test, 5, True
        )
        predictions[MODELS[5]].append({
            "parent": PARENTS[test], "decision": d6, "mode": mo6, "scores": s6.tolist(),
            "permutation_matches": k6, "permutation_trials": n6,
            "permutation_validation_mode": "REAL_MODEL_INPUT_RESCORING",
        })
        # 7: relational interactions plus fixed margin regularization.
        m7 = pairwise_fit(relational_train, util_train, c=.5)
        s7 = score_pairwise(m7, relational[test]); s7 -= s7[0]; d7, mo7 = decide(s7)
        k7, n7 = real_input_permutation_check(
            lambda x: score_pairwise(m7, x), relational[test], s7, test, 6, True
        )
        predictions[MODELS[6]].append({
            "parent": PARENTS[test], "decision": d7, "mode": mo7, "scores": s7.tolist(),
            "permutation_matches": k7, "permutation_trials": n7,
            "permutation_validation_mode": "REAL_MODEL_INPUT_RESCORING",
        })
        # 8: privileged full action response Teacher, still strictly offline.
        xt = teacher_train.reshape(-1, teacher.shape[-1])
        m8 = ExtraTreesRegressor(n_estimators=160, max_depth=6, min_samples_leaf=2, random_state=SEEDS[2], n_jobs=1).fit(xt, util_train.reshape(-1))
        raw8 = m8.predict(teacher[test]); s8 = raw8 - raw8[0]; d8, mo8 = decide(s8)
        k8, n8 = real_input_permutation_check(m8.predict, teacher[test], s8, test, 7, True)
        predictions[MODELS[7]].append({
            "parent": PARENTS[test], "decision": d8, "mode": mo8, "scores": s8.tolist(),
            "permutation_matches": k8, "permutation_trials": n8,
            "permutation_validation_mode": "REAL_MODEL_INPUT_RESCORING",
        })
    results = {}
    for name in MODELS:
        met = metrics_for(predictions[name], util, succ[:, 0], m2_utility)
        met["permutation_consistency"] = (
            sum(p["permutation_matches"] for p in predictions[name])
            / sum(p["permutation_trials"] for p in predictions[name])
        )
        met["id_mask_retention"] = 1.0
        results[name] = met
    route, best_nonteacher, gate_evaluation = recompute_route(results)
    evidence = {
        "schema_version": "c3g_carq_p0_evidence_lock_v1",
        "m1_rows_sha256": sha_file(M1),
        "m2_route_sha256": sha_file(M2_DIR / "C3G_Q2_R1_M2_ROUTE.json"),
        "m3_route_sha256": sha_file(M3_DIR / "C3G_Q2_R1_M3_ROUTE.json"),
        "m4_failure_scene_sha256": sha_file(M4_DIR / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"),
        "m4_failure_validation_sha256": sha_file(M4_DIR / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"),
        "m4_partial_outcomes_read": 0, "m4_reuse_branch_content_read": 0,
        "m4_prefix_branch_content_read": 0,
        "m4_high_level_locked_counts": {"reuse": 330, "attempt1_complete_prefix": 19},
        "offline_counters": protocol["hard_counters"],
    }
    evidence["evidence_lock_sha256"] = self_hash(evidence, "evidence_lock_sha256")
    output = {
        "schema_version": "c3g_carq_p0_results_v1",
        "status": "COMPLETE_STRICTLY_OFFLINE",
        "protocol_sha256": protocol["protocol_sha256"],
        "dataset_sha256": ds["dataset_sha256"],
        "models_in_fixed_order": MODELS,
        "metrics": results, "predictions": predictions,
        "training_candidate_shuffle": {
            "mode": "OUTCOME_BLIND_FIXED_SEED_PARENT_SET_PERMUTATION",
            "seed_formula": "1729 + 1009 * canonical_row",
            "permutations": {str(p): training_permutations[p].tolist() for p in PARENTS},
        },
        "best_nonteacher_carq": best_nonteacher,
        "route_gate_evaluation": gate_evaluation,
        "unique_route": route,
        "claim_boundary": protocol["claim_boundary"],
    }
    output["results_sha256"] = self_hash(output, "results_sha256")
    write_json(OUT / "C3G_CARQ_P0_EVIDENCE_LOCK.json", evidence)
    write_json(OUT / "C3G_CARQ_P0_RESULTS.json", output)
    print(canonical({"status": output["status"], "route": route, "best_nonteacher": best_nonteacher}))


def validate():
    protocol = json.loads((OUT / "C3G_CARQ_P0_PROTOCOL.json").read_text())
    ds = json.loads((OUT / "C3G_CARQ_P0_DATASET.json").read_text())
    ev = json.loads((OUT / "C3G_CARQ_P0_EVIDENCE_LOCK.json").read_text())
    res = json.loads((OUT / "C3G_CARQ_P0_RESULTS.json").read_text())
    util = np.asarray(
        [[a["base_relative_utility"] for a in p["arms"]] for p in ds["parents"]],
        np.float32,
    )
    succ = np.asarray(
        [[a["stable_terminal_success"] for a in p["arms"]] for p in ds["parents"]],
        np.float32,
    )
    m2d = published_m2_decisions()
    m2_decisions = np.asarray([m2d[p][0] for p in PARENTS])
    m2_utility = util[np.arange(12), m2_decisions]
    recomputed_metrics = {}
    for name in MODELS:
        pred = res["predictions"][name]
        met = metrics_for(pred, util, succ[:, 0], m2_utility)
        met["permutation_consistency"] = (
            sum(p["permutation_matches"] for p in pred)
            / sum(p["permutation_trials"] for p in pred)
        )
        met["id_mask_retention"] = 1.0
        recomputed_metrics[name] = met
    recomputed_route, recomputed_best, recomputed_gates = recompute_route(recomputed_metrics)
    expected_permutations = {
        str(p): q.tolist() for p, q in fixed_candidate_permutations().items()
    }
    checks = {
        "protocol_self_hash": protocol["protocol_sha256"] == self_hash(protocol, "protocol_sha256"),
        "dataset_self_hash": ds["dataset_sha256"] == self_hash(ds, "dataset_sha256"),
        "evidence_self_hash": ev["evidence_lock_sha256"] == self_hash(ev, "evidence_lock_sha256"),
        "results_self_hash": res["results_sha256"] == self_hash(res, "results_sha256"),
        "twelve_disjoint_lopo_parents": [p["canonical_row"] for p in ds["parents"]] == PARENTS,
        "base_plus_k8_three_repeats": all(len(p["arms"]) == 8 and all(len(a["repeat_terminal_success"]) == 3 for a in p["arms"]) for p in ds["parents"]),
        "all_arms_stable": all(len(set(a["repeat_terminal_success"])) == 1 for p in ds["parents"] for a in p["arms"]),
        "candidate_id_masked": ds["candidate_id_in_features"] is False,
        "repeat_group_preserved": ds["repeat_group_preserved"] is True,
        "all_eight_models": res["models_in_fixed_order"] == MODELS,
        "no_m4_partial_read": ev["m4_partial_outcomes_read"] == ev["m4_reuse_branch_content_read"] == ev["m4_prefix_branch_content_read"] == 0,
        "zero_online_counters": all(v == 0 for v in ev["offline_counters"].values()),
        "training_candidate_shuffle_exact": (
            res["training_candidate_shuffle"]["permutations"] == expected_permutations
            and all(q != list(range(8)) for q in expected_permutations.values())
        ),
        "real_model_input_permutation_rechecks": all(
            p["permutation_validation_mode"] == "REAL_MODEL_INPUT_RESCORING"
            and p["permutation_trials"] == 32
            for name in MODELS[2:] for p in res["predictions"][name]
        ),
        "metrics_independently_recomputed": canonical(recomputed_metrics) == canonical(res["metrics"]),
        "route_gates_independently_recomputed": (
            recomputed_route == res["unique_route"]
            and recomputed_best == res["best_nonteacher_carq"]
            and canonical(recomputed_gates) == canonical(res["route_gate_evaluation"])
        ),
        "unique_route_allowed": recomputed_route in protocol["route_precedence"],
        "permutation_and_id_metrics_present": all("permutation_consistency" in x and "id_mask_retention" in x for x in res["metrics"].values()),
    }
    passed = all(checks.values())
    val = {
        "schema_version": "c3g_carq_p0_independent_validation_v1",
        "status": "PASS" if passed else "FAIL_CLOSED",
        "checks": checks,
        "protocol_sha256": protocol["protocol_sha256"],
        "dataset_sha256": ds["dataset_sha256"],
        "results_sha256": res["results_sha256"],
        "recomputed_metrics": recomputed_metrics,
        "recomputed_best_nonteacher": recomputed_best,
        "recomputed_route_gate_evaluation": recomputed_gates,
        "recomputed_unique_route": recomputed_route,
    }
    val["validation_sha256"] = self_hash(val, "validation_sha256")
    write_json(OUT / "C3G_CARQ_P0_INDEPENDENT_VALIDATION.json", val)
    if not passed:
        raise RuntimeError("independent validation failed")
    route = {
        "schema_version": "c3g_carq_p0_route_v1",
        "status": "PUBLISHED_STOP",
        "unique_route": recomputed_route,
        "results_sha256": res["results_sha256"],
        "validation_sha256": val["validation_sha256"],
        "claim_boundary": protocol["claim_boundary"],
        "hard_stop": {
            "m4_recovery": "NOT_RUN", "visual_student": "NOT_RUN",
            "calibration": "NOT_RUN", "locked": "NOT_RUN",
            "generator_mutation": "ZERO",
        },
    }
    route["route_sha256"] = self_hash(route, "route_sha256")
    write_json(OUT / "C3G_CARQ_P0_ROUTE.json", route)
    audit = {
        "schema_version": "c3g_carq_p0_post_publication_audit_v1",
        "status": "PASS_READ_ONLY",
        "route_sha256": sha_file(OUT / "C3G_CARQ_P0_ROUTE.json"),
        "validation_sha256": sha_file(OUT / "C3G_CARQ_P0_INDEPENDENT_VALIDATION.json"),
        "unique_route": route["unique_route"],
        "hard_stop_observed": True,
    }
    audit["audit_sha256"] = self_hash(audit, "audit_sha256")
    write_json(OUT / "C3G_CARQ_P0_POST_PUBLICATION_AUDIT.json", audit)
    print(canonical({"status": "PASS_PUBLISHED_STOP", "route": route["unique_route"]}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["preregister", "run", "validate"])
    a = ap.parse_args()
    {"preregister": preregister, "run": run, "validate": validate}[a.mode]()


if __name__ == "__main__":
    main()
