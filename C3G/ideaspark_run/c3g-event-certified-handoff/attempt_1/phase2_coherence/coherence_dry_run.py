from math import comb
import random


def binomial_cdf(x, n, p):
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(x + 1))


def cp_upper(failures, trials, alpha=0.05):
    if failures == trials:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if binomial_cdf(failures, trials, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# Eight declared candidates. Candidates 2 and 7 have identical reachable traces/actions.
signatures = {
    1: ("approach", "grasp"), 2: ("lift", "place"), 3: ("push", "hold"),
    4: ("rotate",), 5: ("regrasp",), 6: ("pull",),
    7: ("lift", "place"), 8: ("tap",),
}
actions = {
    1: (0.1, 0.2), 2: (0.4, 0.5), 3: (0.7, 0.8), 4: (0.2,),
    5: (0.3,), 6: (0.6,), 7: (0.4, 0.5), 8: (0.9,),
}
classes = []
for k in range(1, 9):
    for cls in classes:
        representative = cls[0]
        if signatures[k] == signatures[representative] and actions[k] == actions[representative]:
            cls.append(k)
            break
    else:
        classes.append([k])

# Three frames at fixed 0.50 boundary. Residual=(z-tau)/s.
frames = {
    1: [[0.1], [0.2], [0.1]],
    2: [[0.4, 0.3], [0.5, 0.4], [0.4, 0.3]],
    3: [[0.8, None], [0.9, None], [0.8, None]],
    4: [[-0.1], [-0.1], [-0.1]],
    5: [[0.2], [0.2], [-0.1]],
    6: [[0.1], [0.1], [0.1]],
    7: [[0.4, 0.3], [0.5, 0.4], [0.4, 0.3]],
    8: [[0.05], [0.05], [0.05]],
}
W = 3
calibration = {1: (7, 10), 2: (10, 10), 3: (9, 10), 4: (5, 10),
               5: (8, 10), 6: (9, 10), 7: (10, 10), 8: (6, 10)}

# Independent naive mechanism: omit absent readings and treat each label separately.
naive_margin = {}
for k, per_frame in frames.items():
    available = [x for frame in per_frame for x in frame if x is not None]
    naive_margin[k] = min(available)
naive_choice = max((m, k) for k, m in naive_margin.items() if m > 0)[1]

# Full mechanism: a canonical representative defines each quotient graph; any missing
# required producer is unsupported; all predicates must have m>=0 for W frames.
supported = {}
lcb = {}
for cls in classes:
    rep = cls[0]
    complete = all(all(x is not None for x in frame) for frame in frames[rep])
    supported[tuple(cls)] = complete and all(min(frame) >= 0 for frame in frames[rep])
    successes, trials = calibration[rep]
    lcb[tuple(cls)] = 1 - cp_upper(trials - successes, trials)
full_choice = max((lcb[c], c) for c, ok in supported.items() if ok)[1]

print("quotient_classes=", classes)
print("nominal_count=8 effective_count=", len(classes))
print("candidate_2_7_same_signature=", signatures[2] == signatures[7])
print("candidate_2_7_same_actions=", actions[2] == actions[7])
print("candidate_2_margin=", naive_margin[2])
print("candidate_3_available_only_margin=", naive_margin[3])
print("candidate_3_missing_required_producer=", any(x is None for f in frames[3] for x in f))
print("naive_choice=", naive_choice)
print("supported_classes=", {str(k): v for k, v in supported.items()})
print("class_2_7_exact_lcb=", round(lcb[(2, 7)], 6))
print("full_choice=", full_choice)
print("decision_divergence=", naive_choice, "vs", full_choice)

# Statistical arbitration of the exact upper bound on false-acceptance probability.
rng = random.Random(20260802)
reps = 10000
covered = 0
for _ in range(reps):
    failures = sum(rng.random() < 0.2 for _ in range(10))
    covered += cp_upper(failures, 10) >= 0.2
print("cp_upper_empirical_coverage_pfalse0.2_n10_reps10000=", covered / reps)
