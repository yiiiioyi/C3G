# Checkpoint Task-Scope Audit

Status: `CHECKPOINT_SCOPE_AUDIT_COMPLETE_MULTI_SUITE`

Audit SHA256: `4221e39b11e4465a2191888c659ae0cca7ff3d4ee7596f3eefc0012edaef121f`

## Conclusion

The frozen checkpoint was fine-tuned with `dataset.repo_id=lerobot/libero`, no episode
filter, and cached metadata containing 40 tasks. Every cached task language
maps exactly to one installed LIBERO suite. The checkpoint is therefore classified as
**multi_suite** for benchmark-screen scope.

Authorized F1 primary screen suites: **libero_spatial, libero_goal**, each with LIBERO-PRO Position perturbation.
This conclusion comes from training artifacts and task metadata, never from new policy outcomes.

| Suite | Dataset tasks |
|---|---:|
| `libero_10` | 10 |
| `libero_goal` | 10 |
| `libero_object` | 10 |
| `libero_spatial` | 10 |

## Important revision caveat

The training config stores `dataset.revision=null`. The cached revision
`2e98211ba27db9322efbaa5ed108b34bb03ca163` is useful provenance but is not renamed as an exact
training-time revision. Exact dataset revision is therefore `UNPROVEN_NOT_PINNED`; task scope is
supported by the saved no-filter training config plus the locally cached 40-task metadata.

## Observation, normalization, and action contract

- Observation steps: 1.
- Input keys: `observation.images.image`, `observation.images.image2`, `observation.state`, `observation.images.empty_camera_0`.
- Rename map: `{"observation.images.agentview": "observation.images.image", "observation.images.eyeinhand": "observation.images.image2"}`.
- Normalization: `lerobot-quantiles-sha256:e2007a17900c64a3992f8a3af45169815466131f6fcace8281e15db30cc22b37`; visual identity, state/action quantiles.
- Action space/dimension: `eef_delta` / 7.
- Model chunk / checkpoint-native execution steps: 50 / 10.
- Legacy prefix 20 is recorded as engineering history, not a checkpoint-native assumption.

This read-only audit did not load the policy, call the service, run simulation, train a selector,
or authorize Critic training.
