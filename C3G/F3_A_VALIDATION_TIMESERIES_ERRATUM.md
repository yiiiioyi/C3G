# F3-A Validation Time-series Erratum

Status: `F3_A_VALIDATION_TIMESERIES_SUMMARY_CORRECTED`.

The independent validation report's `parents_by_failure` summary listed
environment timesteps as `0,10,...,380`. The validated parent rows themselves
correctly record `10,20,...,390`: reset performs 10 settle steps before the first
policy decision. Remaining horizon is therefore `390,380,...,10`.

This is a reporting-summary offset only. The original validation report and
manifest remain preserved. Snapshot payloads, observations, actions, decision
indices, exact-restore results, deterministic comparisons, post-terminal checks,
and privileged-field isolation are unaffected. No simulator, policy, Candidate,
Opportunity, or Critic execution was used to produce this erratum.
