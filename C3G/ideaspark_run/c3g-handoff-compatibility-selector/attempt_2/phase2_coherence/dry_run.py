from itertools import product


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def matvec(a, x):
    return [sum(a[i][j] * x[j] for j in range(len(x))) for i in range(len(a))]


def margin(z_c1, z_c6):
    # e is identity; U=(1,0)^T, V=(0,1)^T, hence K=UV^T-VU^T.
    k = [[0.0, 1.0], [-1.0, 0.0]]
    return dot(z_c6, matvec(k, z_c1))


parents = [
    # name, p, z_C1, z_C6, label (R=rescue, H=harm, N=concordant)
    ("P1", 1.0, [1.0, 0.0], [0.0, -1.0], "R"),
    ("P2", 1.0, [1.0, 0.0], [0.0, 1.0], "H"),
    ("P3", -1.0, [1.0, 0.0], [1.0, 0.0], "N"),
    ("P4", -1.0, [-1.0, 0.0], [-1.0, 0.0], "N"),
]

print("T2 margins and decisions")
candidate_decisions = []
naive_decisions = []
for name, p, z1, z6, label in parents:
    m = margin(z1, z6)
    # Independently constructed naive fixed-order affine concatenation rule:
    # score=p (a permitted parent-only submodel); switch iff score>0.
    naive_score = p
    cand = int(m > 0)
    naive = int(naive_score > 0)
    candidate_decisions.append(cand)
    naive_decisions.append(naive)
    print(name, "m=", m, "candidate_switch=", cand,
          "naive_score=", naive_score, "naive_switch=", naive, "label=", label)


def rh_loss(decisions):
    r = sum(d for d, row in zip(decisions, parents) if row[4] == "R")
    h = sum(d for d, row in zip(decisions, parents) if row[4] == "H")
    return r, h, 3 * h - r


print("candidate_R_H_3HminusR=", rh_loss(candidate_decisions))
print("naive_R_H_3HminusR=", rh_loss(naive_decisions))
z = [0.0, 0.0]
a = [1.0, 0.0]
b = [0.0, -1.0]
print("identities original swapped zero_left zero_right duplicate=",
      margin(a, b), margin(b, a), margin(z, b), margin(a, z), margin(a, a))
print("class_witness_zero_records_parent_positive: candidate_margin=",
      margin(z, z), "affine_MLP_parent_only_score=", 1.0)


def optimize_discrete(groups, labels):
    names = sorted(set(groups))
    best = None
    best_masks = []
    for mask in product((0, 1), repeat=len(labels)):
        losses = []
        for group in names:
            r = sum(mask[i] for i, lab in enumerate(labels)
                    if groups[i] == group and lab == "R")
            h = sum(mask[i] for i, lab in enumerate(labels)
                    if groups[i] == group and lab == "H")
            losses.append(3 * h - r)
        key = (max(losses), sum(mask))  # stated first two lexicographic criteria
        if best is None or key < best:
            best = key
            best_masks = [mask]
        elif key == best:
            best_masks.append(mask)
    return names, best, best_masks[0], len(best_masks)


labels = ["R", "R", "R"] + ["H"] * 7
scenarios = {
    "one_group": ["A"] * 10,
    "three_groups_each_has_rescue": ["A", "B", "C", "A", "B", "C", "A", "B", "C", "A"],
    "four_groups_one_has_no_rescue": ["A", "B", "C", "D", "D", "D", "A", "B", "C", "D"],
}
print("discrete objective exhaustive enumeration over all 2^10 switch masks")
for scenario, groups in scenarios.items():
    names, best, mask, multiplicity = optimize_discrete(groups, labels)
    print(scenario, "groups=", names, "best(max_loss,switches)=", best,
          "chosen_mask=", "".join(map(str, mask)), "num_equal_keys=", multiplicity)

# Hard-decision loss is piecewise constant in continuous parameters.  This does
# not make the argmin undefined, but it shows why "fit" needs a stated discrete
# search, surrogate, or gradient estimator.
print("hard_loss_parameter_sweep")
for theta in [-1.0, -0.1, -1e-9, 0.0, 1e-9, 0.1, 1.0]:
    # One rescue has feature +1; one harm has feature -1.
    decisions = [int(theta > 0), int(-theta > 0)]
    r = decisions[0]
    h = decisions[1]
    print("theta=", theta, "decisions=", decisions, "3HminusR=", 3 * h - r)

# Algebraic check of the baseline-relative mixture implication, when losses are
# conditional rates (not raw sample counts) on an exhaustive named-group mixture.
pi = [0.2, 0.3, 0.5]
r_g = [0.4, 0.5, 0.0]
h_g = [0.1, 0.1, 0.0]
q_g = [3 * h - r for h, r in zip(h_g, r_g)]
r_mix = sum(w * r for w, r in zip(pi, r_g))
h_mix = sum(w * h for w, h in zip(pi, h_g))
print("rate_theorem q_g=", q_g, "mixture_R=", r_mix,
      "mixture_H=", h_mix, "3HminusR=", 3 * h_mix - r_mix,
      "H_le_R_over_3=", h_mix <= r_mix / 3)
