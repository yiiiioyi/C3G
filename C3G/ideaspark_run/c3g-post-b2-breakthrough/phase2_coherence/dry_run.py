from math import sqrt
from random import Random

A0 = (0.0, 0.0)
e = (0.020, -0.010, 0.005, 0.100)  # failure-to-reference correction: m,m,m,rad
w = (1.0, 1.0, 1.0, 0.10)         # dimensionless gains
eps = (0.010, 0.010, 0.010, 0.0872664626)
B = ((10.0, 0.0, 4.0, 1.0),
     (0.0, 8.0, -2.0, 3.0))

def policy(x):
    return tuple(A0[r] + sum(B[r][j] * x[j] for j in range(4)) for r in range(2))

def clip(v):
    return tuple(max(-1.0, min(1.0, x)) for x in v)

pairs = []
bhat = [[0.0] * 4 for _ in range(2)]
for j in range(4):
    xp = [0.0] * 4
    xm = [0.0] * 4
    xp[j], xm[j] = eps[j], -eps[j]
    ap, am = policy(xp), policy(xm)
    pairs.append((ap, am))
    for r in range(2):
        bhat[r][j] = (ap[r] - am[r]) / (2.0 * eps[j])

z = tuple(e[j] / eps[j] for j in range(4))
D = tuple(tuple(B[r][j] * eps[j] for j in range(4)) for r in range(2))
weighted_z = tuple(w[j] * z[j] for j in range(4))
dominant = max(range(4), key=lambda j: (abs(weighted_z[j]), -j))
masks = {
    "all": (1, 1, 1, 1),
    "translation": (1, 1, 1, 0),
    "dominant": tuple(1 if j == dominant else 0 for j in range(4)),
    "dominant_reversed": tuple(-1 if j == dominant else 1 for j in range(4)),
}

def tangent(mask):
    return tuple(sum(D[r][j] * mask[j] * weighted_z[j] for j in range(4)) for r in range(2))

orbit = []
for alpha in (0.5, 1.0, 2.0):
    for name, mask in masks.items():
        q = tangent(mask)
        action = clip(tuple(A0[r] + alpha * q[r] for r in range(2)))
        orbit.append((alpha, name, q, action, action[0] >= 0.20))

naive = [policy((0.0, 0.0, 0.0, 0.0)) for _seed in range(12)]
wrong_sign_q = tuple(-x for x in tangent(masks["all"]))
print("pairs=", pairs)
print("B_hat=", bhat)
print("z=", z, "D=", D, "weighted_z=", weighted_z, "dominant=", dominant)
print("q_all=", tangent(masks["all"]), "norm=", sqrt(sum(x*x for x in tangent(masks["all"]))))
for row in orbit:
    print("orbit=", row)
print("orbit_distinct=", len({row[3] for row in orbit}), "orbit_any_success=", any(row[4] for row in orbit))
print("naive_distinct=", len(set(naive)), "naive_any_success=", any(a[0] >= 0.20 for a in naive))
print("original_clean_to_failure_sign_q=", wrong_sign_q, "first_action_moves_opposite=", wrong_sign_q[0] < 0)
rng = Random(7)
fd_biases = []
for _ in range(10000):
    cubic = rng.uniform(50.0, 150.0)
    h = eps[0]
    fd = ((10*h + cubic*h**3) - (-10*h - cubic*h**3)) / (2*h)
    fd_biases.append(fd - 10.0)
print("mc_central_fd_reps=", len(fd_biases), "mean_bias=", sum(fd_biases)/len(fd_biases),
      "min_bias=", min(fd_biases), "max_bias=", max(fd_biases))
