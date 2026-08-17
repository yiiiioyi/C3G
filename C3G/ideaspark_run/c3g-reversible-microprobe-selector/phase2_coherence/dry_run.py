#!/usr/bin/env python3
"""Stdlib-only numeric trace for IdeaSpark Phase 2.3."""

from itertools import combinations


def auc(scores, positives):
    pos = set(positives)
    wins = ties = pairs = 0
    for i in pos:
        for j in range(len(scores)):
            if j in pos:
                continue
            pairs += 1
            wins += scores[i] > scores[j]
            ties += scores[i] == scores[j]
    return (wins + 0.5 * ties) / pairs


def exact_abs_auc_test(scores, positives):
    n, r = len(scores), len(positives)
    observed_auc = auc(scores, positives)
    observed_d = abs(observed_auc - 0.5)
    null = []
    for subset in combinations(range(n), r):
        a = auc(scores, subset)
        null.append(abs(a - 0.5))
    extreme = sum(d >= observed_d - 1e-12 for d in null)
    return observed_auc, observed_d, extreme, len(null), extreme / len(null)


# One concrete 10-parent instance. Rescue labels occupy the top three chi ranks.
epsilon = 0.001
x0 = [0.0] * 10
x4 = [0.0002] * 10
chi_target = [-0.20, -0.10, 0.00, 0.10, 0.20, 0.30, 0.40, 0.80, 0.90, 1.00]
x8 = [x4[i] + (x4[i] - x0[i]) + epsilon * chi_target[i] for i in range(10)]
chi = [((x8[i] - x4[i]) - (x4[i] - x0[i])) / epsilon for i in range(10)]
rescues = (7, 8, 9)
# Independent naive baseline: unperturbed pre-pulse drift, chosen here to have no
# rank separation (its three rescue ranks sum to the null expectation).
pre_drift = [0.0, 8.0, 9.0, 1.0, 6.0, 7.0, 2.0, 3.0, 4.0, 5.0]

print("trajectory: epsilon=", epsilon)
print("x0=", x0)
print("x4=", x4)
print("x8=", [round(x, 7) for x in x8])
print("chi=", [round(x, 6) for x in chi])

for name, scores in (("pulse_chi", chi), ("naive_pre_drift", pre_drift)):
    a, d, extreme, total, p = exact_abs_auc_test(scores, rescues)
    print(f"{name}: AUC={a:.6f} D={d:.6f} extreme={extreme}/{total} p={p:.6f}")

# Count semantics: all 54 manifest rows yield records, but registry-invalid rows
# launch no branch, so physical-branch count is not exactly 54.
manifest = 54
registry_invalid = 4
physical_branches = manifest - registry_invalid
print(f"counts: manifest_records={manifest} registry_invalid={registry_invalid} "
      f"physical_branches={physical_branches} mj_steps={8 * physical_branches}")

# Minimal rigid-body topology check. geom_pos is local to its owning support body.
# Editing it changes collision location while body/inertial frame remains fixed.
support_body_world = 0.50
support_inertial_world = 0.50
geom_local_before = 0.00
geom_local_after = 0.001
geom_world_before = support_body_world + geom_local_before
geom_world_after = support_body_world + geom_local_after
print("geom_edit: body_delta=%.3f inertia_delta=%.3f collision_delta=%.3f" %
      (0.0, 0.0, geom_world_after - geom_world_before))

# Firewall event order as written; this is temporally ordered inside the run but
# cannot erase prior knowledge of historical D1 outcomes used in idea formation.
events = ["load_historical_manifest", "seal_chi_and_validity", "join_D1_labels"]
print("firewall_order:", " < ".join(events))
