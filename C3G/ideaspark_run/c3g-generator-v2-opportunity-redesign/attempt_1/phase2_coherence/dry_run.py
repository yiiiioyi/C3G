#!/usr/bin/env python3
"""Phase 2.3 executable coherence probes for the EQCG candidate.

Inputs are intentionally restricted to the Phase 2.1 and Phase 2.2 JSON files.
"""

import json
from pathlib import Path


RUN_DIR = Path(__file__).resolve().parents[1]
GENERATE = RUN_DIR / "phase2_generate" / "phase2_generate_output.json"
SELECT = RUN_DIR / "phase2_select" / "phase2_select_output.json"


def load(path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


candidate = load(GENERATE)
selection = load(SELECT)

# Concrete T2 instance: one registered-looking checkpoint and the candidate's
# maximal five-event graph. The actual consumer exposes Cartesian scripted
# prefixes followed by the frozen policy; it does not accept symbolic events,
# policy subgoals, or policy constraints.
actual_runtime_calls = {"cartesian_scripted_prefix"}
candidate_events = [
    "unload",
    "release",
    "free-space transit",
    "reacquire",
    "reassert-contract",
]
literal_symbolic_calls = [f"policy_subgoal:{event}" for event in candidate_events]
literal_acceptance = [call.split(":", 1)[0] in actual_runtime_calls for call in literal_symbolic_calls]

# The alternative defensible reading is an offline event-to-Cartesian compiler.
# No such compiler, trajectory samples, event pre/postconditions, or guard
# lowering rules are produced by any candidate step, so there is no prefix to
# pass to the current interface.
offline_compiler_defined = "event_to_cartesian_compiler" in candidate
compiled_prefix = None if not offline_compiler_defined else "UNREACHABLE"

# A minimal BDDL-like task has goal and initial predicates, but no field that
# automatically designates which initial predicates are protected invariants.
minimal_bddl = {
    "task_id": "T0",
    "initial": ["On(mug,table)", "Open(drawer)"],
    "goal": ["In(mug,drawer)"],
}
goal_predicates = minimal_bddl["goal"]
protected_predicates = minimal_bddl.get("protected")

# Two collision-free 3-D detours around a box. Endpoint reachability and sampled
# collision checks are executable, but the candidate supplies no obstacle
# decomposition/cuts or homotopy-word algorithm, hence both words remain absent.
obstacle = ((0.4, -0.2, -0.2), (0.6, 0.2, 0.2))
paths = {
    "above": [(0.0, 0.0, 0.0), (0.5, 0.5, 0.0), (1.0, 0.0, 0.0)],
    "below": [(0.0, 0.0, 0.0), (0.5, -0.5, 0.0), (1.0, 0.0, 0.0)],
}


def in_box(point, box):
    lo, hi = box
    return all(lo[i] <= point[i] <= hi[i] for i in range(3))


def sampled_collision_free(path, samples_per_segment=101):
    for start, end in zip(path, path[1:]):
        for index in range(samples_per_segment):
            alpha = index / (samples_per_segment - 1)
            point = tuple((1.0 - alpha) * start[d] + alpha * end[d] for d in range(3))
            if in_box(point, obstacle):
                return False
    return True


collision_free = {name: sampled_collision_free(path) for name, path in paths.items()}
homotopy_words = {name: None for name in paths}  # no producer in Steps 1-6

# tau requires every listed label. BDDL deltas require event semantics, corridor
# words require the missing classifier, and runtime-call types require successful
# lowering. Therefore the prescribed labeled transition system is not executable.
node_label = {
    "contact_set_change": None,
    "bddl_predicate_delta": None,
    "corridor_homotopy_word": homotopy_words["above"],
    "runtime_call_type": None if compiled_prefix is None else "cartesian_scripted_prefix",
}
tau_defined = all(value is not None for value in node_label.values())

# Budget accounting. The declared comparison consumes all 18*(4+4) branches.
# Four collapsed EQCG controls per checkpoint are either extra (216 total) or
# replace the four non-collapsed EQCG executions, leaving no main EQCG sample.
checkpoints = 18
eqcg_per_checkpoint = 4
eqcrg_per_checkpoint = 4
control_per_checkpoint = 4
declared_main_branches = checkpoints * (eqcg_per_checkpoint + eqcrg_per_checkpoint)
with_additional_control = checkpoints * (
    eqcg_per_checkpoint + eqcrg_per_checkpoint + control_per_checkpoint
)
replacement_main_eqcg_branches = 0

# Null-padding readings. If repeated nulls are quotiented as the same realized
# no-op class and counted in the fixed denominator, a portfolio with k<4 valid
# classes receives one extra class solely from padding. If nulls are excluded,
# the candidate does not specify whether the denominator remains four or becomes k.
padding_rows = []
for valid_classes in range(4):
    null_slots = 4 - valid_classes
    included_fraction = (valid_classes + 1) / 4.0
    excluded_fixed_fraction = valid_classes / 4.0
    excluded_valid_denominator = None if valid_classes == 0 else 1.0
    padding_rows.append(
        {
            "valid_classes": valid_classes,
            "null_slots": null_slots,
            "included_quotiented_fraction": included_fraction,
            "excluded_fixed_denominator_fraction": excluded_fixed_fraction,
            "excluded_valid_denominator_fraction": excluded_valid_denominator,
            "padding_inflation": included_fraction - excluded_fixed_fraction,
        }
    )

# Exact task/reset/checkpoint registration cannot be recovered from prose. There
# is no structured registry field, so uniqueness/no-repeat checks have zero rows.
explicit_registry = candidate.get("preregistered_task_reset_checkpoint_triples", [])
unique_registry = {tuple(row) for row in explicit_registry}

# Independent naive mechanism: submit the four existing Cartesian scripted
# prefixes. All four are type-accepted. The literal EQCG reading submits five
# symbolic calls and has zero accepted calls; the offline reading produces no
# prefix because the compiler is undefined.
naive_calls = [
    "cartesian_scripted_prefix:nominal",
    "cartesian_scripted_prefix:depth",
    "cartesian_scripted_prefix:yaw",
    "cartesian_scripted_prefix:lateral",
]
naive_accepted = sum(call.split(":", 1)[0] in actual_runtime_calls for call in naive_calls)

print("T2_INSTANCE checkpoint=T0/reset0/cp0 events=" + ",".join(candidate_events))
print(f"INPUTS generate_title={candidate['title']!r} selected_gaps={len(selection['selected_gaps'])}")
print(f"INTERFACE accepted_types={sorted(actual_runtime_calls)} frozen_suffix=pi0.5")
print(f"LITERAL_SYMBOLIC accepted={sum(literal_acceptance)}/{len(literal_acceptance)} results={literal_acceptance}")
print(f"OFFLINE_PREFIX compiler_defined={offline_compiler_defined} compiled_prefix={compiled_prefix}")
print(f"BDDL goals={goal_predicates} protected={protected_predicates}")
print(f"EVENT_PRECONDITIONS defined=0/{len(candidate_events)}")
print(f"CORRIDORS collision_free={collision_free} homotopy_words={homotopy_words}")
print(f"TAU node_label={node_label} tau_defined={tau_defined}")
print(
    "BRANCHES "
    f"main={declared_main_branches} additional_control={with_additional_control} "
    f"replacement_main_eqcg={replacement_main_eqcg_branches}"
)
for row in padding_rows:
    print("PADDING " + json.dumps(row, sort_keys=True))
print(
    f"REGISTRY explicit={len(explicit_registry)} unique={len(unique_registry)} "
    "required=18 no_repeats_verifiable=False"
)
print(
    f"NAIVE accepted={naive_accepted}/{len(naive_calls)} "
    f"EQCG_literal={sum(literal_acceptance)}/{len(literal_acceptance)} "
    f"EQCG_offline_prefix={compiled_prefix}"
)
