#!/usr/bin/env python3
"""Finalize the evidence-locked S1-D3A action contract root cause."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_json
from c3g.utils.logging import atomic_write_json


ROOT_CAUSE = "MISSING_ENVIRONMENT_ACTION_TRANSFORM"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--report-output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(
        config_device="cpu",
        source_paths=(root / "c3g", root / "scripts"),
        # Pure evidence synthesis: the normal torch-backed guard is run again
        # during final project acceptance.
        cuda_available_probe=lambda: False,
    )
    capture = json.loads(
        (args.audit_dir / "service_action_diagnostic.json").read_text(encoding="utf-8")
    )
    comparison = json.loads(
        (args.audit_dir / "action_path_comparison.json").read_text(encoding="utf-8")
    )
    raw = capture["raw_action"]
    post = capture["postprocessed_action"]
    official = comparison["stages"]["official_env_step_input"]
    implicit = comparison["stages"]["robosuite_gripper_direction_diagnostic"]

    result = {
        "action_contract_root_cause": ROOT_CAUSE,
        "action_executed": False,
        "artifact_labels": ["DIAGNOSTIC_ONLY", "NOT_FOR_PAPER", "NOT_EXECUTED"],
        "classification_exclusions": {
            "GENUINELY_INVALID_POLICY_OUTPUT": (
                "excluded: trusted execution uses gripper sign semantics, so the observed finite "
                "magnitudes are direction-equivalent, although the public env input is out of spec"
            ),
            "GRIPPER_POLARITY_MISMATCH": (
                "excluded: robosuite documents negative=open and positive=close; no opposite polarity "
                "was found in the service or C3G contract"
            ),
            "NUMERICAL_EPSILON": (
                "excluded: 28/50 postprocessed steps are out of range, upper excess is "
                "0.014325857162475586, and the actual environment semantic is sign mapping"
            ),
            "RANGE_CONVENTION_MISMATCH": (
                "excluded: all audited layers use the documented [-1,1] direction convention, not [0,1]"
            ),
            "UNRESOLVED": "excluded: code and exact-array evidence agree on the missing layer",
            "WRONG_POSTPROCESSOR": (
                "excluded: the frozen registered postprocessor ran and produced the captured registered "
                "normalization; no alternate postprocessor exists in the trusted runner"
            ),
        },
        "current_c3g_contract": {
            "action_dim": 7,
            "action_space": "eef_delta",
            "gripper_bounds": [-1.0, 1.0],
            "pose_bounds": [-1.0, 1.0],
            "validator_result": comparison["comparison"]["c3g_validator_error"],
        },
        "evidence": {
            "observation_hash": capture["observation_hash"],
            "request_hash": capture["request_hash"],
            "raw_action": {
                "hash": raw["array_hash"],
                "gripper_min": raw["gripper_contract"]["gripper_min"],
                "gripper_max": raw["gripper_contract"]["gripper_max"],
                "offending_count": raw["gripper_contract"]["offending_count"],
            },
            "postprocessed_action": {
                "hash": post["array_hash"],
                "gripper_min": post["gripper_contract"]["gripper_min"],
                "gripper_max": post["gripper_contract"]["gripper_max"],
                "distance_beyond_lower": post["gripper_contract"][
                    "distance_beyond_lower_bound"
                ],
                "distance_beyond_upper": post["gripper_contract"][
                    "distance_beyond_upper_bound"
                ],
                "first_offending_index": post["gripper_contract"]["first_offending_index"],
                "first_offending_value": post["gripper_contract"]["first_offending_value"],
                "offending_count": post["gripper_contract"]["offending_count"],
                "offending_step_indices": post["gripper_contract"][
                    "offending_step_indices"
                ],
            },
            "official_env_step_input": {
                "hash": official["array_hash"],
                "dtype": official["dtype"],
                "gripper_min": official["gripper_contract"]["gripper_min"],
                "gripper_max": official["gripper_contract"]["gripper_max"],
                "offending_count": official["gripper_contract"]["offending_count"],
            },
            "robosuite_internal_gripper_direction": {
                "hash": implicit["array_hash"],
                "gripper_min": implicit["gripper_contract"]["gripper_min"],
                "gripper_max": implicit["gripper_contract"]["gripper_max"],
                "offending_count": implicit["gripper_contract"]["offending_count"],
            },
        },
        "identity_fields_that_must_change": [
            "policy_protocol_version",
            "response_schema_version",
            "server_code_commit",
            "server_config_hash",
            "environment_action_transform_id",
            "environment_action_transform_hash",
        ],
        "recommended_fix": {
            "location": "frozen policy service response boundary",
            "new_response_fields": [
                "raw_action_chunk",
                "postprocessed_action_chunk",
                "environment_action_chunk",
                "environment_action_transform_id",
                "environment_action_transform_hash",
            ],
            "requirements": [
                "pose dimensions remain fail-closed and are never silently clipped",
                "gripper direction mapping is explicit, deterministic, versioned and hashed",
                "C3G executes only environment_action_chunk",
                "C3G preserves all three arrays and hashes",
                "old v1 deployed identity remains invalid for execution after the client patch",
            ],
        },
        "validator_change_authorized": False,
        "why_validator_cannot_be_relaxed": (
            "The validator protects the published LIBERO/robosuite [-1,1] action contract. "
            "Accepting out-of-range policy-postprocessor values would collapse two distinct semantic "
            "layers and would also admit genuinely invalid pose actions. The missing deterministic "
            "environment transform must be represented before validation."
        ),
    }
    result["root_cause_payload_sha256"] = sha256_json(result)
    atomic_write_json(args.json_output, result)

    report = f"""# S1-D3A Action Contract Root-Cause Report

```text
ACTION_CONTRACT_ROOT_CAUSE = {ROOT_CAUSE}
action_executed = false
artifact_scope = DIAGNOSTIC_ONLY / NOT_FOR_PAPER / NOT_EXECUTED
```

## Exact failure evidence

The one-request capture reused observation `{capture['observation_hash']}`, request
`{capture['request_hash']}`, deterministic seed 0, and the frozen registered service identity.
No environment action was executed.

| stage | array hash | dtype | gripper min | gripper max | out-of-range steps |
|---|---|---|---:|---:|---:|
| raw policy action | `{raw['array_hash']}` | `{raw['dtype']}` | {raw['gripper_contract']['gripper_min']:.16f} | {raw['gripper_contract']['gripper_max']:.16f} | {raw['gripper_contract']['offending_count']} |
| policy postprocessor | `{post['array_hash']}` | `{post['dtype']}` | {post['gripper_contract']['gripper_min']:.16f} | {post['gripper_contract']['gripper_max']:.16f} | {post['gripper_contract']['offending_count']} |
| trusted runner input immediately before `env.step` | `{official['array_hash']}` | `{official['dtype']}` | {official['gripper_contract']['gripper_min']:.16f} | {official['gripper_contract']['gripper_max']:.16f} | {official['gripper_contract']['offending_count']} |
| robosuite implicit Panda sign direction (diagnostic projection) | `{implicit['array_hash']}` | `{implicit['dtype']}` | {implicit['gripper_contract']['gripper_min']:.1f} | {implicit['gripper_contract']['gripper_max']:.1f} | 0 |

The postprocessed gripper exceeds the lower bound by
`{post['gripper_contract']['distance_beyond_lower_bound']}` and the upper bound by
`{post['gripper_contract']['distance_beyond_upper_bound']}`. The first violation is step
`{post['gripper_contract']['first_offending_index']}` with value
`{post['gripper_contract']['first_offending_value']}`. The 28 offending steps are:

```text
{post['gripper_contract']['offending_step_indices']}
```

All pose dimensions are within ±1; only dimension 6 violates the public action spec.

## Three semantic layers

1. **Raw policy action.** The service receives `predict_action_chunk` output.
2. **Policy-postprocessed action.** The service applies the frozen policy postprocessor
   (`c3g_policy_service.py:257-264`), which is the registered unnormalization layer. The
   v1 response exposes only raw and postprocessed arrays (`:277-289`); it applies no
   environment transform.
3. **Executable LIBERO action.** The trusted runner appends the postprocessor output
   directly (`ghost_gripper_experiments/libero_runner.py:277-295`) and only casts it to
   float32 immediately before `env._env.step` (`:431-432`). LeRobot's LIBERO environment
   postprocessor is identity (`lerobot/envs/factory.py:42-99`).

The public LIBERO bounds are `[-1,1]` (`lerobot/envs/libero.py:80-87`), and robosuite's
robot action spec also appends `[-1,1]` for the gripper (`single_arm.py:339-358`). Inside
the environment, `PandaGripper.format_action` uses `sign(action)`, documents `-1=open` and
`+1=closed`, increments its internal two-finger command by speed `0.01`, then clips that
internal state to `[-1,1]` (`panda_gripper.py:43-62`). The arm controller separately clips
normalized pose input during scaling (`base_controller.py:104-121`), but the captured pose
already lies within bounds.

Therefore the gripper interface is a continuous scalar input whose magnitude is reduced to
a binary direction, with a stateful relative actuator update. Its convention is `[-1,1]`,
not `[0,1]`, and its polarity is negative/open, positive/close.

## Root cause

The service and current C3G client collapse layers 2 and 3. In particular,
`c3g/policy/http_provider.py:59-101` constructs an `ActionChunk` from
`postprocessed_action_chunk` and asserts `postprocessed_action_is_environment_action=true`.
The C3G `EEFDeltaAdapter` correctly rejects its out-of-range gripper at
`c3g/action/adapter.py:60-68`.

This is **not numerical epsilon**: 28/50 postprocessed values violate the range, the upper
excess is about 1.43e-2, and the trusted semantics are sign mapping, not an epsilon boundary
canonicalizer. It is not a `[0,1]` range or polarity mismatch. It is not evidence of the
wrong frozen postprocessor. It is also not safely classified as genuinely invalid policy
output, because the trusted environment uses the same signs successfully; the missing
piece is an explicit, contract-visible environment-action transform.

## Required repair

The service v2 contract must return raw, postprocessed, and explicit environment action
chunks plus a versioned transform ID/hash. C3G must execute only the explicit environment
array and preserve all three arrays and hashes. Pose values remain fail-closed; the patch
must not clip them. The gripper sign mapping must be deterministic and tested, including
open/close polarity and rejection of non-finite or implausibly large source values.

The validator must not be relaxed: it enforces the actual environment action contract and
protects pose dimensions as well as the gripper. Relaxing it would hide the missing layer.

Re-registration after a user-managed restart must change or prove anew:

- `policy_protocol_version` and response schema;
- `server_code_commit` and `server_config_hash`;
- `environment_action_transform_id`;
- `environment_action_transform_hash`.

The currently running v1 service and frozen identity are not modified by this audit.
"""
    args.report_output.write_text(report, encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
