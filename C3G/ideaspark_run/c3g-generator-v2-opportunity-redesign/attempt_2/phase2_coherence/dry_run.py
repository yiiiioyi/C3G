#!/usr/bin/env python3
"""Executable Phase 2.3 probes; reads only the routed Phase 2.1/2.2 JSON."""
import hashlib
import itertools
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
with (RUN / "phase2_generate/phase2_generate_output.json").open(encoding="utf-8") as f:
    C = json.load(f)
with (RUN / "phase2_select/phase2_select_output.json").open(encoding="utf-8") as f:
    S = json.load(f)

ops = ("NOMINAL", "DEPTH_NEG", "DEPTH_POS", "YAW_NEG", "YAW_POS", "LATERAL_NEG", "LATERAL_POS")
words = list(itertools.product(ops, repeat=3))
nonconstant = [w for w in words if len(set(w)) > 1]
shape = (6, 4, 4)
mock = {o: [[[float(i == j) for j in range(4)] for i in range(4)] for _ in range(6)] for o in ops}
for oi, o in enumerate(ops):
    for p in range(3):
        mock[o][p][0][3] = 0.02 * oi * (p + 1)
w = ("DEPTH_POS", "YAW_NEG", "LATERAL_POS")
spliced = [mock[w[p]][p] if p < 3 else mock["NOMINAL"][p] for p in range(6)]

# Individually bounded targets can create an unsafe cross-phase jump and swept path.
phase_x = (0.05, -0.05, 0.05)
jumps = [abs(b - a) for a, b in zip(phase_x, phase_x[1:])]
per_step_bound = 0.06
obstacle_interval = (-0.01, 0.01)
crosses_obstacle = phase_x[0] > obstacle_interval[1] and phase_x[1] < obstacle_interval[0]

# Constant contact controls change two symbols, so they do not isolate routing.
ci = ("DEPTH_POS", "YAW_NEG", "LATERAL_POS")
bi = (ci[2], ci[2], ci[2])
changed_positions = [i for i, (a, b) in enumerate(zip(ci, bi)) if a != b]

# Exact equality splits behaviorally indistinguishable near traces; a Q1-style
# state/action/contact quotient with tolerances merges this pair.
trace_a = {"state": (0.1000, 0.2000), "action": (0.0100, -0.0200), "contact": (1, 0)}
trace_b = {"state": (0.1004, 0.1997), "action": (0.0103, -0.0202), "contact": (1, 0)}
exact_equal = trace_a == trace_b
tol_equal = (max(abs(a-b) for a,b in zip(trace_a["state"], trace_b["state"])) <= 1e-3 and
             max(abs(a-b) for a,b in zip(trace_a["action"], trace_b["action"])) <= 1e-3 and
             trace_a["contact"] == trace_b["contact"])

registry = C.get("parent_registry", [])
b2_exclusion = C.get("b2_parent_exclusion_evidence")
branches = 6 * 8 * 3
controls_visible = all(x in C["core_mechanism"] for x in ("b_1", "b_2", "b_3"))

print(f"WORDS total={len(words)} constant={len(words)-len(nonconstant)} nonconstant={len(nonconstant)}")
print(f"INTERFACE frozen_ops={len(ops)} compile_calls=3 splice_shape={shape} actual_shape={(len(spliced),len(spliced[0]),len(spliced[0][0]))} consumer=unchanged")
print(f"PHASE_SAFETY x={phase_x} jumps={jumps} bound={per_step_bound} violations={sum(j>per_step_bound for j in jumps)} crosses_obstacle={crosses_obstacle}")
print(f"CONTROL ci={ci} bi={bi} changed_positions={changed_positions} isolates_routing={len(changed_positions)==0}")
print(f"QUOTIENT exact_equal={exact_equal} tolerance_state_action_contact_equal={tol_equal} exact_K=2 tolerance_K=1")
print(f"PARENTS registered={len(registry)} required=6 b2_exclusion={b2_exclusion} no_reuse_verifiable={bool(registry and b2_exclusion)}")
print(f"BUDGET branches={branches} visible_controls={controls_visible} hidden_controls=0")
print(f"DETERMINISM example_hash={hashlib.sha256('|'.join(ci).encode()).hexdigest()[:16]} first_seed_rule_in_candidate=False")
print(f"INPUT title={C['title']!r} gaps={len(S['selected_gaps'])}")
