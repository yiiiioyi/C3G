#!/usr/bin/env python3
"""Stdlib-only Phase 2.3 numeric dry-run for the proposed contact probe."""

from math import comb


def binom_pmf(n, p, k):
    return comb(n, k) * p**k * (1.0 - p) ** (n - k)


# Minimal 2-D scene: tool at origin, target surface at x=2, intervening wall at x=1.
tool_x = 0.0
target_surface_x = 2.0
wall_x = 1.0
max_approach = 3.0
first_collision_x = min(target_surface_x, wall_x)
first_collision_identity = "wall" if wall_x < target_surface_x else "task_object"
print(f"ray_target_x={target_surface_x:.1f}")
print(f"first_collision_x={first_collision_x:.1f}")
print(f"first_collision_identity={first_collision_identity}")
print(f"task_object_contact={first_collision_identity == 'task_object'}")

# A concrete loop if a task-object contact were available. Projected-force convention
# is supplied only for arithmetic; the candidate writes vector q dot scalar ds.
epsilon = 0.001
out_force = 3.0
in_force = 1.0
out_work = out_force * epsilon
in_work = in_force * epsilon
hysteresis = out_work - in_work
print(f"out_work_J={out_work:.6f}")
print(f"in_work_J={in_work:.6f}")
print(f"H_J={hysteresis:.6f}")

# Candidate V can equal one although unmeasured object velocity is nonzero.
tol_joint_pos = 0.001
tol_joint_vel = 0.001
tol_object_pose = 0.001
joint_pos_error = 0.0005
joint_vel_error = 0.0000
object_pose_error = 0.0005
gripper_error = 0.0
contact_match = True
object_velocity_unmeasured = 0.2
V = int(
    joint_pos_error <= tol_joint_pos
    and joint_vel_error <= tol_joint_vel
    and object_pose_error <= tol_object_pose
    and gripper_error == 0.0
    and contact_match
)
print(f"V={V}")
print(f"unmeasured_object_velocity_mps={object_velocity_unmeasured:.3f}")
print(f"full_parent_return={(V == 1 and object_velocity_unmeasured == 0.0)}")

# Exact branch accounting. A separate free-space-wiggle control is a physical action.
parents = 48
declared_branches = parents * 3
branches_with_independent_wiggle = parents * 4
print(f"declared_branches={declared_branches}")
print(f"branches_with_independent_free_space_wiggle={branches_with_independent_wiggle}")
print(f"branch_shortfall={branches_with_independent_wiggle - declared_branches}")

# Rare-event power, using the motivating rescue/harm rates as the only declared rates.
p_rescue = 3 / 54
p_harm = 7 / 54
expected_rescues = parents * p_rescue
expected_harms = parents * p_harm
p_zero_rescues = binom_pmf(parents, p_rescue, 0)
p_at_most_one_rescue = sum(binom_pmf(parents, p_rescue, k) for k in range(2))
p_at_most_two_rescues = sum(binom_pmf(parents, p_rescue, k) for k in range(3))
print(f"expected_rescues={expected_rescues:.6f}")
print(f"expected_harms={expected_harms:.6f}")
print(f"P_zero_rescues={p_zero_rescues:.6f}")
print(f"P_at_most_one_rescue={p_at_most_one_rescue:.6f}")
print(f"P_at_most_two_rescues={p_at_most_two_rescues:.6f}")
print("AUPRC_defined_if_zero_rescues=False")

# Same records cannot both be the completed prospective test and independent deployment evidence.
gate_parents = set(range(parents))
fit_parents = set(range(parents))
independent_postfit_parents = gate_parents - fit_parents
print(f"gate_fit_overlap={len(gate_parents & fit_parents)}")
print(f"independent_postfit_parents={len(independent_postfit_parents)}")
