import math
import random


def add(a, b):
    return [x + y for x, y in zip(a, b)]


def scale(c, v):
    return [c * x for x in v]


def clip(v):
    return [max(-1.0, min(1.0, x)) for x in v]


e = [0.02, -0.01, 0.0, math.radians(10.0)]
eps = [0.01, 0.01, 0.01, math.radians(5.0)]
w = [1.0, 1.0, 1.0, 0.10]
a0 = [0.10, -0.05, 0.20]
b_cols = [
    [2.0, -1.0, 0.5],
    [-1.0, 0.5, 0.2],
    [0.5, 0.25, -0.1],
    [0.3, -0.4, 0.2],
]

paired = []
recovered_cols = []
for j, column in enumerate(b_cols):
    a_plus = add(a0, scale(eps[j], column))
    a_minus = add(a0, scale(-eps[j], column))
    recovered = scale(1.0 / (2.0 * eps[j]), [x - y for x, y in zip(a_plus, a_minus)])
    paired.append((a_plus, a_minus))
    recovered_cols.append(recovered)

weighted_residual = [w_j * e_j for w_j, e_j in zip(w, e)]
dominant = max(range(4), key=lambda j: (abs(weighted_residual[j]), -j))
raw_dominant = max(range(4), key=lambda j: (abs(e[j]), -j))
masks = {
    "all": [1.0, 1.0, 1.0, 1.0],
    "translation": [1.0, 1.0, 1.0, 0.0],
    "dominant": [1.0 if j == dominant else 0.0 for j in range(4)],
    "reverse_dominant": [-1.0 if j == dominant else 1.0 for j in range(4)],
}


def tangent(mask):
    q = [0.0] * len(a0)
    for j, column in enumerate(recovered_cols):
        q = add(q, scale(mask[j] * w[j] * e[j], column))
    return q


chunks = []
for alpha in (0.5, 1.0, 2.0):
    for name, mask in masks.items():
        q_masked = tangent(mask)
        chunks.append((alpha, name, clip(add(a0, scale(alpha, q_masked)))))

rounded_chunks = {tuple(round(x, 8) for x in chunk) for _, _, chunk in chunks}
q_all = tangent(masks["all"])

# Statistical arbitration for the claim that central finite differences are
# "unbiased": for f(x)=x^3, the exact derivative is 3x^2 and the centered
# difference has deterministic bias eps^2. Monte Carlo measures that bias.
rng = random.Random(7)
n_mc = 10000
fd_errors_translation = []
fd_errors_yaw = []
for _ in range(n_mc):
    x = rng.uniform(-1.0, 1.0)
    exact = 3.0 * x * x
    fd_t = ((x + eps[0]) ** 3 - (x - eps[0]) ** 3) / (2.0 * eps[0])
    fd_y = ((x + eps[3]) ** 3 - (x - eps[3]) ** 3) / (2.0 * eps[3])
    fd_errors_translation.append(fd_t - exact)
    fd_errors_yaw.append(fd_y - exact)

print("recovered_B_columns=", [[round(x, 8) for x in c] for c in recovered_cols])
print("weighted_residual_numeric=", [round(x, 8) for x in weighted_residual])
print("dominant_axis=", dominant, "(0=x,1=y,2=z,3=yaw)")
print("raw_magnitude_dominant_axis=", raw_dominant, "(defensible alternate reading)")
for alpha in (0.5, 1.0, 2.0):
    raw_mask = [1.0 if j == raw_dominant else 0.0 for j in range(4)]
    print("raw_reading_dominant_chunk=", alpha, [round(x, 8) for x in clip(add(a0, scale(alpha, tangent(raw_mask))))])
print("q_all=", [round(x, 8) for x in q_all])
print("orbit_chunks=")
for alpha, name, chunk in chunks:
    print(alpha, name, [round(x, 8) for x in chunk])
print("naive_distinct_chunks=", 1)
print("mechanism_distinct_chunks=", len(rounded_chunks))
print("candidate_weight_units= action*m/rad for yaw if w_yaw is read literally as 0.10 m/rad")
print("dimensionally_valid_weight_units= dimensionless")
print("mc_n=", n_mc)
print("mc_translation_fd_bias=", sum(fd_errors_translation) / n_mc)
print("mc_yaw_fd_bias=", sum(fd_errors_yaw) / n_mc)
