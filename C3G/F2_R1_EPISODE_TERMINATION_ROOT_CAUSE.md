# F2-R1 Episode Termination Root Cause

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED
- Version Label: f2_r1_t2_root_cause_v1

## Unique classification

`TIME_LIMIT_TERMINATION_NOT_HANDLED`

At the last legal action (decision 38, prefix index 9), the underlying robosuite
timestep changed from 399 to 400 and its internal `done` changed from false to
true. The environment horizon is 400. Task success remained false, the real
legacy 4-tuple returned `done=false`, no truncation key existed in `info`, and
the terminal observation and closure were saved.

Robosuite computes the horizon state in `robosuite/environments/base.py:428-431`.
The LIBERO BDDL layer then replaces that returned value with `_check_success()`
at `libero/libero/envs/bddl_base_domain.py:808-811`. Consequently the adapter's
post-step checks at `c3g/sim/libero.py:255-260` saw neither returned done nor
success and returned `terminated=false`.

The runner therefore requested an unnecessary new policy chunk for decision 39.
Its first action was attempted with environment timestep 400 and internal
`done=true`; robosuite's pre-step guard at `robosuite/environments/base.py:375-376`
raised `ValueError: executing action in terminated episode`. The illegal call was
recorded once and not retried.

## Required questions

- Last legal step: environment 399→400; runner elapsed 389→390.
- First terminal flag: underlying `internal_done=true` after that step.
- Success check: after every legal `env.step`; value was false.
- Terminated/truncated check: legacy returned done was checked; separate
  terminated/truncated and underlying internal done were not available to the adapter.
- Why another action ran: the horizon done was replaced by task success=false.
- Unnecessary policy request: yes, decision 39.
- Repeatability: the original F2-T4 exception and the single exact replay agree;
  three-repeat deterministic acceptance remains R1-T5 and is not claimed here.

## Classification exclusions

- Not `ENV_TERMINATED_FAILURE_NOT_HANDLED`: the event is exactly at horizon.
- Not `TRUNCATION_NOT_HANDLED`: the 4-tuple carried no explicit truncation flag.
- Not `SUCCESS_AND_TERMINATION_ORDERING_BUG`: success remained false.
- Not primary `ENV_WRAPPER_TERMINATION_STATE_BUG`: the wrapper overwrite is the
  signal-loss mechanism, while the uniquely established terminal source is time limit.
- Not `RUNNER_STEP_ACCOUNTING_BUG`: all 390 legal policy actions were counted once;
  reset settling accounts for the other ten environment timesteps.

R1-T3 is authorized to patch termination semantics. No Base runner code was
modified during R1-T2.
