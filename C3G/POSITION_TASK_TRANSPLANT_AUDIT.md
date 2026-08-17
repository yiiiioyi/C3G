# F2-T1 Official Position Task Transplant Audit

Status: `POSITION_TASK_TRANSPLANT_COMPATIBLE`

Audited tasks: 20/20
Failure reason: none

The audit binds official LIBERO-PRO Position BDDL, init states, task map, language, and goals to the canonical installed LIBERO simulator. It does not use the isolated worker, a local policy, candidates, Selector, or Critic.

## Required semantic checks

- `bddl_parses`: `True`
- `asset_references_resolve`: `True`
- `object_names_exact`: `True`
- `fixture_names_exact`: `True`
- `goal_object_names_resolve`: `True`
- `task_language_exact`: `True`
- `bddl_language_exact`: `True`
- `initial_state_dimensionality_exact`: `True`
- `success_predicate_bound_to_exact_goal`: `True`
- `robot_embodiment_exact`: `True`
- `camera_keys_compatible`: `True`
- `state_dimension_8`: `True`
- `action_space_eef_delta_7d`: `True`
- `max_episode_steps_registered`: `True`
- `success_predicate_source_exact`: `True`

Reset alone is not treated as equivalence: success-predicate source identity, exact parsed goals, object/fixture names, embodiment, policy state, action contract, and horizon are independently checked.
