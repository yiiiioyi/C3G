#!/usr/bin/env python3
"""No-env.step interface probe against the actual C3G B2 runner modules."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import sys

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from c3g.action.adapter import EEFDeltaAdapter
from c3g.candidates.eqcrg_v2 import compile_frozen_library
from c3g.experiments.f4_task5_generator import _controller_action
from c3g.types import ActionChunk
import scripts.run_c3g_post_d1_b2_eqcrg_formal_144 as runner


ROOT = REPO
controller = json.loads((ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json").read_text())["closed_loop_controller"]
identity = json.loads((ROOT / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json").read_text())

world_object = np.eye(4, dtype=np.float64)
world_object[:3, 3] = [0.45, 0.0, 0.05]
world_eef = np.eye(4, dtype=np.float64)
world_eef[:3, 3] = [0.40, -0.03, 0.16]
library = compile_frozen_library(
    object_transform=world_object,
    eef_transform=world_eef,
    object_half_extents_m=(0.04, 0.04, 0.03),
)

# Query the seven scripted arms at one arbitrary current pose without env.step.
scripted = []
for candidate in library:
    proposal, _ = _controller_action(
        world_eef,
        candidate.target_transforms[0],
        gripper=-1.0,
        controller=controller,
    )
    scripted.append(proposal)

# Exercise the actual generic action validator on a fractional-gripper mixture.
mixed = np.asarray([[0.4, 0, 0, 0, 0, 0, 0.1875]], dtype=np.float64)
chunk = ActionChunk(mixed, 1, 7, "eef_delta", identity["normalization_id"])
EEFDeltaAdapter(1.0, 1.0).validate(chunk)

source = inspect.getsource(runner.run_branch)
result = {
    "scripted_arm_count": len(scripted),
    "scripted_shapes": [list(value.shape) for value in scripted],
    "scripted_query_without_env_step": True,
    "base_query_api_on_run_branch": False,
    "run_branch_parameters": list(inspect.signature(runner.run_branch).parameters),
    "runner_calls_client_infer": "client.infer(" in source,
    "runner_calls_env_step": "adapter.env.step(" in source,
    "runner_has_uniform_query_action_proposal": "query_action_proposal" in source,
    "candidate_targets_shape": list(library[0].target_transforms.shape),
    "runner_scripted_phase_loop_is_3x8": "for phase_index in range(3)" in source and "for phase_step in range(8)" in source,
    "runner_provider_continuation_after_prefix": "while terminal_reason is None" in source and "client.infer(" in source,
    "generic_adapter_accepts_fractional_gripper": True,
    "registered_environment_transform": identity["environment_action_transform_id"],
    "registered_gripper_semantics": identity["gripper_semantics"],
}
print(json.dumps(result, indent=2, sort_keys=True))
