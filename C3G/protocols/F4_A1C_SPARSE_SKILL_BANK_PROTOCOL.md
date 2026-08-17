# F4-A1c Sparse Object-Centric Skill Bank Protocol

This protocol supersedes only the dense-storage fields of the preserved legacy A1c protocol. Each of the two canonical source graphs contains exactly six geometry nodes—pregrasp, alignment, contact, stable grasp, initial lift and handoff—and four independent gripper nodes—close onset, closing, hold and release.

A geometry node stores one event-locked `T_bowl_eef` target, not a pose trajectory. Edges store symbolic closed-loop SE(3) intent, event termination and a sparse timeout. Gripper nodes and edges store symbolic event phases, not numeric action arrays. Cross-channel dependency edges preserve the source-specific contact/close ordering while the combined graph remains acyclic.

No simulator, provider, failure parent, candidate, rescue outcome, Generator or Critic may be accessed. Passing A1c only makes the task5 Generator protocol ready for separate authorization.
