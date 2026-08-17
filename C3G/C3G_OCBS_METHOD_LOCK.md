# C3G-OCBS Method Lock

Status: `F6_A_METHOD_LOCKED`

## Frozen method

`C3G-OCBS` means **Counterfactual Object-Centric Basin Steering for Frozen VLA Recovery**.
The main Generator family is `OBJECT_CENTRIC_GEOMETRY_K8`. Each intervention uses only sparse
teacher geometry—pregrasp, alignment, contact-region pose, grasp-region pose, and initial-lift
direction/pose—expressed relative to the manipulated object. At every environment step the target is
retargeted by

```text
T_world_eef_target = T_world_object_current @ T_object_eef_landmark
```

A bounded closed-loop SE(3) connector provides a short intervention. Frozen pi0.5 then performs the
remaining task. Development-only simulator object pose is privileged input; it is not a deployable
visual estimate.

## Equal-budget families

```text
BASE_PI05
OLD_TEMPORAL_RESIDUAL_K8
WORLD_FRAME_GEOMETRY_K8
MAGNITUDE_MATCHED_BLIND_K8
OBJECT_CENTRIC_GEOMETRY_K8
```

All formal comparisons require the same parent snapshot, K=8, three repeats, maximum intervention
duration, controller limits, terminal success definition, and frozen pi0.5 continuation. Candidate
mapping and blind directions must be frozen before outcomes. Automatic retry is false.

## Removed from the main method

`EVENT_FACTORIZED_FULL_GRAPH`, source-specific gripper timing, `skill_completed`, and handoff-completion
claims are removed. The completed task5 Full Graph experiment remains a read-only ablation and must not
be rerun on new tasks.

## Claim boundary

The only frozen claim is:

> 短时对象中心几何干预能够改变失败状态，并将部分状态引导回 frozen pi0.5 的可恢复区域。

The sparse intervention is not claimed to complete the whole task. Multi-task generalization remains
unproven until every F6 selection, data, formal-execution, and independent-validation gate passes.

Critic, Selector, visual-student, world-model, outcome-guided Generator tuning, and post-result family
creation counts remain zero.
