import random

SEEDS = list(range(8))
base_y = [0, 0, 0, 0, 0, 0, 0, 0]
base_a = [0.40] * 8
candidates = {
    "c1": ([1, 1, 1, 1, 1, 1, 1, 1], [0.40] * 8),
    "c2": ([1, 1, 1, 1, 0, 0, 0, 0], [0.20] * 8),
}

def deltas(y, a):
    return [v - b for v, b in zip(y, base_y)], [v - b for v, b in zip(a, base_a)]

def dominates(y, a):
    dy, da = deltas(y, a)
    return all(v >= 0 for v in dy) and all(v <= 0 for v in da) and any(v > 0 for v in dy + [-v for v in da])

dominators = [name for name, (y, a) in candidates.items() if dominates(y, a)]
full_choice = sorted(dominators, key=lambda n: (-sum(deltas(*candidates[n])[0]), sum(deltas(*candidates[n])[1])))[0]
# Independently obvious finite-scenario MPC: execute all branches, maximize realized
# successes, and use total harm as the tie breaker.
mpc_choice = sorted(candidates, key=lambda n: (-sum(candidates[n][0]), sum(candidates[n][1])))[0]
# Candidate-declared command-integration proxy (chosen numbers illustrate its contact miss).
proxy_progress = {"c1": 0.55, "c2": 0.80}
proxy_choice = max(proxy_progress, key=proxy_progress.get)

print("branches_consumed", (1 + len(candidates)) * len(SEEDS))
for name, (y, a) in candidates.items():
    dy, da = deltas(y, a)
    print(name, "sumY", sum(y), "sumA", round(sum(a), 2), "dY", dy, "dA", [round(x, 2) for x in da], "dominates", dominates(y, a))
print("CR_PBD", full_choice, "naive_scenario_MPC", mpc_choice, "divergence", full_choice != mpc_choice)
print("command_proxy", proxy_choice, "proxy_scores", proxy_progress)

# Same initial seed is not necessarily the same per-decision random variate when
# a contact-dependent path consumes an additional draw.
r0 = random.Random(7)
base_policy_u = r0.random()
r1 = random.Random(7)
candidate_contact_u = r1.random()
candidate_policy_u = r1.random()
print("seed7_base_policy_u", round(base_policy_u, 6), "candidate_contact_u", round(candidate_contact_u, 6), "candidate_policy_u", round(candidate_policy_u, 6), "policy_draws_equal", base_policy_u == candidate_policy_u)

for k in (0, 1, 2, 12):
    episodes = 54 * (k + 1) * 8 + 54
    print("workload_K", k, "episodes", episodes)
