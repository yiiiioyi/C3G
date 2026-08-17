#!/usr/bin/env python3
"""Static-only QCRC-V2 task adapter; deliberately no simulator imports."""

from __future__ import annotations

from dataclasses import dataclass


ROLES = {"target_object", "source_anchor", "goal_receptacle", "eef"}
PREDICATES = {"On", "In"}
PERTURBATIONS = {
    "target_object_translation": "target_object",
    "goal_receptacle_translation": "goal_receptacle",
    "initial_eef_translation": "eef",
}


@dataclass(frozen=True)
class Predicate:
    kind: str
    subject_role: str
    object_role: str

    def validate(self) -> None:
        if self.kind not in PREDICATES:
            raise ValueError("unsupported predicate")
        if self.subject_role not in ROLES or self.object_role not in ROLES:
            raise ValueError("predicate role not registered")


@dataclass(frozen=True)
class TaskAdapterSpec:
    task_id: str
    suite: str
    bddl_sha256: str
    instruction: str
    roles: dict[str, str]
    initial_predicate: Predicate
    success_predicate: Predicate
    goal_region: str | None

    def validate(self) -> None:
        if not self.task_id or not self.suite or not self.instruction:
            raise ValueError("identity field missing")
        if len(self.bddl_sha256) != 64 or any(c not in "0123456789abcdef" for c in self.bddl_sha256):
            raise ValueError("invalid BDDL digest")
        if set(self.roles) != ROLES or any(not value for value in self.roles.values()):
            raise ValueError("role registry must be exact")
        self.initial_predicate.validate()
        self.success_predicate.validate()

    def perturbation_target(self, family: str) -> str:
        role = PERTURBATIONS.get(family)
        if role is None:
            raise ValueError("unsupported perturbation family")
        return self.roles[role]


def from_dict(value: dict) -> TaskAdapterSpec:
    required = {"task_id", "suite", "bddl_sha256", "instruction", "roles", "initial_predicate", "success_predicate", "goal_region"}
    if set(value) != required:
        raise ValueError("task adapter schema not exact")
    spec = TaskAdapterSpec(
        task_id=value["task_id"], suite=value["suite"], bddl_sha256=value["bddl_sha256"], instruction=value["instruction"], roles=dict(value["roles"]),
        initial_predicate=Predicate(**value["initial_predicate"]), success_predicate=Predicate(**value["success_predicate"]), goal_region=value["goal_region"]
    )
    spec.validate()
    return spec
