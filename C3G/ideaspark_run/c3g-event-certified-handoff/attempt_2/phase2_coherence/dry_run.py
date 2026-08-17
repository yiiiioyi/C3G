from math import pow

blocks = ["A", "B", "C"]
y = {2: [0, 1, 0], 1: [1, 0, 0], 5: [0, 1, 1]}
L = {1: [0.70, 0.15, 0.10], 5: [0.20, 0.10, 0.75]}
U = {1: [0.05, 0.65, 0.05], 5: [0.05, 0.05, 0.04]}
lam, tau, alpha = 1.0, 0.20, 0.80
events = {"A": [1, 1], "B": [1, 1], "C": [0, 1, 1]}
w = 2

R = {k: [int(y[2][i] == 0 and y[k][i] == 1) for i in range(3)] for k in (1, 5)}
H = {k: [int(y[2][i] == 1 and y[k][i] == 0) for i in range(3)] for k in (1, 5)}
M = {k: [L[k][i] - lam * U[k][i] for i in range(3)] for k in (1, 5)}
routes = []
for i in range(3):
    eligible = [k for k in (1, 5) if M[k][i] > tau and U[k][i] <= alpha]
    routes.append(max(eligible, key=lambda k: M[k][i]) if eligible else 2)
full = [y[routes[i]][i] for i in range(3)]
naive_routes = [1, 1, 1]  # all blocks have the same registered phase
naive = [y[1][i] for i in range(3)]

def handoff(frame_values):
    run = 0
    for idx, value in enumerate(frame_values, 1):
        run = run + 1 if value else 0
        if run >= w:
            return idx
    return None

handoffs = [handoff(events[b]) for b in blocks]
accepted = sum(r != 2 for r in routes)
regressions = sum(int(r != 2 and y[2][i] == 1 and full[i] == 0) for i, r in enumerate(routes))
cp_upper_95 = 1.0 if accepted == 0 else 1 - pow(0.05, 1 / accepted) if regressions == 0 else None

print("R=", R, "H=", H)
print("M=", M)
print("routes=", routes, "full_outcomes=", full, "success=", sum(full), "/3")
print("handoff_frames=", handoffs)
print("accepted=", accepted, "regressions=", regressions, "CP95_upper=", round(cp_upper_95, 6))
print("naive_routes=", naive_routes, "naive_outcomes=", naive, "success=", sum(naive), "/3")
print("success_divergence=", sum(full) - sum(naive), "rescue_divergence=", 2 - 1, "regression_divergence=", 0 - 1)
