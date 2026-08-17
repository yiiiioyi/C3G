# F4 task5 Generator Go/No-Go

The candidate matrix is frozen before any new outcome: Base; row0 and row4 nominal graphs; two pregrasp/deeper-contact variants; positive and negative wrist variants; and one robust row4 contact/hold/lift variant. Every parent receives the same descriptors in the same K=8 order.

Non-Base candidates restore the exact parent, retarget each sparse `T_bowl_eef` node through the current privileged bowl pose, and recompute bounded SE(3) error every environment step. Contact, stable grasp, lift and handoff are event-terminated. Lift uses only the graph's frozen minimum lift progress, never a dense source trajectory. After skill completion or a fail-closed stage abort, the frozen π0.5 continues to the terminal horizon.

The workload is exactly 4×8×3=96 branches. The development gate requires at least one stable rescue parent, Opportunity@8 at least 25%, and mean effective K at least 5. Zero rescue immediately produces `STOP_C3G_LOCAL_RECOVERY_ROUTE`; Critic training remains forbidden.
