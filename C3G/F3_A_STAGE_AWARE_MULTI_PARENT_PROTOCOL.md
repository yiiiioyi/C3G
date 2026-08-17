# F3-A Stage-aware Multi-parent Failure Replay

Status: `F3_A_PROTOCOL_LOCKED_AUTHORIZED_NOT_EXECUTED`.

The authorized collection is exactly eight frozen Base rollouts of
`libero_spatial_swap/task5`: init rows `[1,2,3,5]`, two deterministic repeats each.
Every pre-action policy decision boundary is published as an atomic parent bundle
containing a complete 203-field simulator closure, observation bytes, privileged
object/contact/grasp/stage/event evidence, all three Base action representations,
remaining horizon, and terminal metadata.

Policy, task, success definition, execution prefix, and horizon remain frozen by
the accepted F2-R2 protocol. Candidate generation, Opportunity, and Critic are
outside this task and are disabled. A separate process must restore every saved
snapshot and verify state-closure plus observation equality without `env.step` or
policy inference.
