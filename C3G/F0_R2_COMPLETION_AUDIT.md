# F0-R2 Completion Audit

Audit date: 2026-07-15
Final route: `INCONCLUSIVE_LOW_DENOMINATOR`

## Scope and boundary

This audit is read-only with respect to all simulation and policy evidence. It did not start or
restart the user-managed policy service, run a simulator, request inference, generate candidates,
run Opportunity experiments, train a Critic, or execute formal held-out evaluation.

The audited service remains the single user-managed process at `http://127.0.0.1:8765`. Its live
health response reports protocol `c3g_frozen_policy_v3`, `policy_loaded=true`, and
`service_started_by_c3g=false`.

## Requirement audit

| Stage | Required result | Audited evidence | Result |
|---|---|---|---|
| R2-T0 | Freeze v2 as engineering archive; establish v3-only boundary | `C3G_PROGRESS.md`; commit `f9e8fe7` | PASS |
| R2-T1 | Reach configured service without scanning or client startup | `outputs/f0_r2_v3_migration/r2_t1_reachability/` | `SERVICE_REACHABLE` |
| R2-T2 | Exact authority/live identity registration | `outputs/f0_r2_v3_migration/r2_t2_registration/registered_identity.json` | `S1_D2_V3_IDENTITY_REGISTERED` |
| R2-T3 | Standard and original 422-state action gates | `outputs/f0_r2_v3_migration/r2_t3_action_gate/` | PASS / PASS |
| R2-T4 | New v3 Fresh Lineage, 2 parents x 4 candidates | `outputs/real_fresh_lineage_smoke_v3/` | `REAL_FRESH_LINEAGE_V3_PASS` |
| R2-T5 | v3 Real CCD and closed-loop repeat gate | `outputs/f0_t3_real_ccd_closed_loop_v3/` | `F0_T3_V3_REAL_CCD_AND_CLOSED_LOOP_PASS` |
| R2-T6 | Original episode-0 three-repeat reproducibility | `outputs/f0_r2_episode_0_v3_reproducibility/` | `F0_T4_EPISODE_0_V3_REPRODUCIBLE` |
| R2-T7 | Frozen 6-task x 8-episode base screen | `outputs/f0_t4_base_only_task_screen_v3/` | `F0_T4_V3_NO_ELIGIBLE_TASK` |
| R2-T8 / F0-T9 | Scientific route disposition | `outputs/f0_r2_route_decision/` | `INCONCLUSIVE_LOW_DENOMINATOR` |

## Identity and action-contract closure

The live identity canonical SHA256 is:

```text
ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
```

The C3G authority copy and service authority file both have SHA256:

```text
d9940a95a40020d59d95653b4076eba6cb639f42a1894057d738eee674816dc1
```

All 13 live contract fields match the frozen authority `contract_identity`, including checkpoint,
preprocessor, postprocessor, normalization, protocol, service commit, action space/chunk size, and
environment transform. The registered transition explicitly replaces v2 while preserving the old
v2 registration file.

The standard observation and original failed observation each passed three deterministic requests.
For both, raw, postprocessed, environment-action, observation, and identity hashes are exact across
repeats; action shape is `[50, 7]`; all values are finite; request and observation echoes are exact.
The original failed observation returned valid actions with two pose components explicitly clipped
and no HTTP 422.

## Lineage and reproducibility closure

The strict Fresh Lineage validator independently passed:

```text
bundle_count=2
candidate_count=8
lineage_id=590ede6f7d7cb059238cdc437638d0d225aadf59533e45f2b88a8c377868d508
policy_protocol_version=c3g_frozen_policy_v3
mock_policy=false
local_policy_loaded=false
```

Each bundle contains the four registered families `base`, `temporal_residual`, `structured_probe`,
and `gripper_timing`; all required artifacts exist and all provider rows use the frozen v3 identity
and transform. The forbidden v2 lineage is absent.

Real CCD contains 24 repeat rows and eight exact comparisons. Its three closed-loop repeats share
the exact action sequence and terminate successfully after 69 steps. The independent episode-0 gate
also produced three exact terminal-success repeats, zero HTTP 422 responses, and no candidate or
Critic execution.

## Frozen F0-T4 and route closure

All 48 atomic episode bundles and their file/self hashes validate. The aggregate contains 582 v3
provider responses with no identity or transform drift, no infrastructure failure, and no action
rejection. All 22 episodes containing explicit pose clipping remain in the analysis.

| Task | Success | Failure | Pre-registered minimum failures | Eligible |
|---:|---:|---:|---:|---|
| 0 | 8 | 0 | 4 | no |
| 1 | 8 | 0 | 4 | no |
| 2 | 8 | 0 | 4 | no |
| 3 | 8 | 0 | 4 | no |
| 4 | 8 | 0 | 4 | no |
| 5 | 5 | 3 | 4 | no |

The maximum base-failure count is three, below the frozen minimum of four. Therefore no primary
gate task exists. Executing F0-T5 through F0-T8 would violate their prerequisite and reduce the
denominator post hoc. The audited route correctly records all four as
`NOT_RUN_NO_PRIMARY_GATE_TASK`, with G1/G2 not evaluable and Critic training unauthorized.

## Integrity hashes

```text
Fresh Lineage report = ab40a2a74c43118dfcdd381745c6685b16a9367099c77d81dcdb7f6231864f9d
Real CCD report       = 909229e24c4bfc0112c91df63d9b7eccfab0b80afaeb906129e29f6fac4b2382
Episode-0 report      = fcab7cc7b8b06b8643843cda5c29434ccb3187ddcf0c9fc7ca85e8b1c72e6459
F0-T4 report          = f401cf08563ecc1c57ea0018b358e6a01ad10fc4243b76104920815cbf9aa315
F0-T4 manifest file   = 02573cb81ee2d928bd177172066f57e60442dff76d6f4e77a63de863c27e2466
Route decision        = 592c3c1785c4d55ef94d622a4fe2201180492bcc0b6be769be40d6d6efcf2ab1
Route manifest file   = 59c51d38ac4865d06dcd4a77bdf91a87ae308663ba90d8ed9964b0ebb0c9a06d
```

## Final disposition

```text
route_decision=INCONCLUSIVE_LOW_DENOMINATOR
opportunity_experiment_executed=false
critic_training_authorized=false
formal_held_out_executed=false
local_policy_loaded=false
service_started_by_client=false
```

F0-R2 is complete at its protocol-defined stopping condition. Any new data collection, denominator
change, task selection, Opportunity run, or Critic work requires a new explicitly authorized
protocol; it must not be folded back into this frozen result.

Final repository verification:

```text
CPU Guard = PASS; selected_device=cpu; torch_cuda_available=false
C3G full tests = 169 passed
git diff --check = PASS
final live identity HTTP = 200
final live identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
```
