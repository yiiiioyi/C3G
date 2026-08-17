# Hard Benchmark Selection Protocol

Status: `F1_BENCHMARK_PROTOCOL_FROZEN`

Frozen at: `2026-07-15T05:56:35.526475+00:00`

Protocol SHA256: `df1d55e657d8a93b35b002a21086be5acf4dc31a1a89349cbcc17ad3e71e7fe2`

## Benchmark roles

- Primary: **LIBERO-PRO Position perturbation**.
- Secondary held-out: **LIBERO-Plus Layout** and **Robot Initial State**.
- Secondary data are forbidden from the first selector training split.
- VLA-Arena, LIBERO-X, RoboCasa365, RoboTwin 2.0, and ManiSkill-HAB are deferred.

## Frozen qualification thresholds

| Gate | Frozen value |
|---|---:|
| Base success range | 20%–70% |
| Preferred Base range | 30%–60% |
| Minimum Base failures | 4 |
| Opportunity@8 | >= 20% |
| Oracle@8 − Base | >= 8 pp |
| Mean effective K | >= 5 |

Task qualification and selection use **Base-policy outcomes only**. Candidate outcomes may not be
used to select a task or alter these thresholds. At most one generator hyperparameter may be
revised, using development parents, followed by held-out-parent revalidation.

This protocol does not authorize selector or Critic training.
