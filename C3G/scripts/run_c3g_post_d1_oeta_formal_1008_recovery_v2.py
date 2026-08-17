#!/usr/bin/env python3
"""Versioned OETA formal runner with pre-refresh closure identity semantics."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from scripts import run_c3g_post_d1_oeta_formal_1008 as base


RECOVERY_AUTHORIZATION = (
    base.CONTROL / "OETA_FORMAL_1008_RECOVERY_V2_AUTHORIZATION.json"
)


def guarded_adapter(parent: dict):
    adapter = base.BASE_ADAPTER_FOR(parent)
    original_reset = adapter.reset
    original_restore = adapter.restore_state
    holder: dict[str, object] = {}

    def reset():
        result = original_reset()
        holder["canonical"] = np.asarray(
            adapter.env.env.sim.model.geom_friction, dtype=np.float64
        ).copy()
        holder["indices"] = base.target_indices(adapter, parent["target_object"])
        return result

    def restore(snapshot):
        result = original_restore(snapshot)
        immediate_closure = adapter.state_closure_hash()
        if immediate_closure != parent["closure_sha256"]:
            raise RuntimeError("OETA formal immediate post-restore closure mismatch")

        canonical = np.asarray(holder["canonical"], dtype=np.float64)
        indices = list(holder["indices"])
        friction = adapter.env.env.sim.model.geom_friction
        friction[:] = canonical
        friction[np.asarray(indices, dtype=np.int64), 0] = (
            canonical[np.asarray(indices, dtype=np.int64), 0]
            * float(parent["sliding_friction_multiplier"])
        )
        adapter.env.env.sim.forward()
        adapter.env._post_process()
        adapter.env._update_observables(force=True)
        adapter._last_observation = adapter.env.env._get_observations()

        actual_visible = base.visible_hash(adapter)
        actual_contact = base.contact_hash(adapter)
        actual_friction = base.ahash(np.asarray(friction, dtype=np.float64))
        if actual_visible != parent["visible_observation_sha256"]:
            raise RuntimeError("OETA formal visible observation identity mismatch")
        if actual_contact != parent["contact_sha256"]:
            raise RuntimeError("OETA formal contact identity mismatch")
        if actual_friction != parent["applied_friction_sha256"]:
            raise RuntimeError("OETA formal friction model identity mismatch")

        base.engine.atomic_json(
            Path(parent["formal_identity_evidence_path"]),
            {
                "status": "OETA_FORMAL_PREACTION_IDENTITY_PASS",
                "recovery_version": "OETA_FORMAL_RECOVERY_V2",
                "closure_comparison_epoch": (
                    "immediate_post_restore_before_model_application"
                ),
                "side_parent_id": parent["parent_id"],
                "pair_id": parent["pair_id"],
                "side_id": parent["side_id"],
                "sliding_friction_multiplier": parent[
                    "sliding_friction_multiplier"
                ],
                "target_geom_count": len(indices),
                "target_geom_indices": indices,
                "closure_expected": parent["closure_sha256"],
                "closure_actual": immediate_closure,
                "visible_expected": parent["visible_observation_sha256"],
                "visible_actual": actual_visible,
                "contact_expected": parent["contact_sha256"],
                "contact_actual": actual_contact,
                "friction_expected": parent["applied_friction_sha256"],
                "friction_actual": actual_friction,
                "all_exact": True,
                "env_step_before_identity": 0,
                "provider_request_before_identity": 0,
            },
        )
        return result

    adapter.reset = reset
    adapter.restore_state = restore
    return adapter


def main() -> int:
    if not RECOVERY_AUTHORIZATION.is_file():
        raise SystemExit("OETA_FORMAL_RECOVERY_V2_EXPLICIT_AUTHORIZATION_REQUIRED")
    authorization = json.loads(RECOVERY_AUTHORIZATION.read_text())
    if authorization.get("recovery_version") != "OETA_FORMAL_RECOVERY_V2":
        raise SystemExit("OETA_FORMAL_RECOVERY_V2_AUTHORIZATION_INVALID")
    base.AUTHORIZATION = RECOVERY_AUTHORIZATION
    base.guarded_adapter = guarded_adapter
    return base.main()


if __name__ == "__main__":
    raise SystemExit(main())
