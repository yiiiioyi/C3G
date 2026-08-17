# C3G Frozen PI0.5 Policy Service

Thin, user-managed HTTP wrapper around the exact LeRobot PI0.5 inference path
used by the GhostGuard terminal pilot. The server implements the immutable C3G
`c3g_frozen_policy_v2` contract with Python's standard-library HTTP server; it
does not download models or dependencies.

The v2 response preserves three distinct arrays and hashes: raw policy output,
policy-postprocessed output, and an explicit LIBERO environment action.  The
environment transform leaves valid pose dimensions unchanged and exposes
robosuite Panda's documented gripper sign semantics as a versioned, hashed
contract step.  It never silently clips pose actions.

This source update does not alter a running v1 deployment. A user-managed
restart requires a newly frozen deployment identity containing the v2 response
schema and environment transform ID/hash.

The service is deployment infrastructure. It does not run C3G collection,
simulation, opportunity, CCD, critic, or paper experiments.
