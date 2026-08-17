# LIBERO-Plus Fallback Handoff

Trigger: `BENCHMARK_INCOMPATIBLE_CONFIRMED` from F1-R1 T4.

LIBERO-PRO is stopped because its official isolated runtime could instantiate and capture a
203-field state closure, but could not restore that closure exactly before any action comparison.
No Base screen, candidate rollout, Opportunity pilot, Selector training, or Critic training was run.

Any LIBERO-Plus fallback must be registered as a new protocol. It must preserve simulation-only and
CPU-only execution, the frozen v3 HTTP policy identity, Base-only task selection, at least four Base
failures, and the existing Opportunity gates. LIBERO-PRO task outcomes may not be reused for fallback
task selection. The LIBERO-Plus code/data identity, license, perturbation preset, worker runtime,
action contract, and exact restore gate must pass before its Base screen is authorized.
