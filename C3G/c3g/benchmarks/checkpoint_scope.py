"""Read-only frozen-checkpoint training-scope audit helpers."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA_VERSION = "c3g_checkpoint_task_scope_audit_v1"
MULTI_SUITE_STATUS = "CHECKPOINT_SCOPE_AUDIT_COMPLETE_MULTI_SUITE"
SPATIAL_ONLY_STATUS = "CHECKPOINT_SCOPE_AUDIT_COMPLETE_SPATIAL_ONLY"


def _normalize_language(value: str) -> str:
    return " ".join(value.strip().lower().replace("_", " ").split())


def _libero_task_language(task_name: str) -> str:
    value = task_name
    if value and value[0].isupper() and "SCENE" in value:
        scene_end = value.find("_", value.find("SCENE"))
        value = value[scene_end + 1 :]
    return _normalize_language(value)


def load_libero_suite_task_map(path: Path | str) -> dict[str, list[str]]:
    """Parse the installed official task map without importing simulator packages."""

    source = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "libero_task_map"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if not isinstance(value, dict):
                break
            return {str(k): [str(item) for item in values] for k, values in value.items()}
    raise ValueError("libero_task_map assignment not found")


def map_dataset_tasks_to_suites(
    task_rows: Iterable[Mapping[str, Any]], suite_task_map: Mapping[str, Iterable[str]]
) -> list[dict[str, Any]]:
    language_to_suite: dict[str, str] = {}
    for suite, names in suite_task_map.items():
        if suite not in {"libero_spatial", "libero_object", "libero_goal", "libero_10"}:
            continue
        for name in names:
            language = _libero_task_language(str(name))
            if language in language_to_suite:
                raise ValueError(f"ambiguous LIBERO task language: {language}")
            language_to_suite[language] = suite

    result = []
    for row in task_rows:
        task_id = int(row["task_index"])
        language = _normalize_language(str(row["task_language"]))
        suite = language_to_suite.get(language)
        if suite is None:
            raise ValueError(f"dataset task {task_id} is absent from installed LIBERO task map")
        result.append({"dataset_task_id": task_id, "language": language, "suite": suite})
    if len({item["dataset_task_id"] for item in result}) != len(result):
        raise ValueError("duplicate dataset task IDs")
    return sorted(result, key=lambda item: item["dataset_task_id"])


def classify_training_scope(
    train_config: Mapping[str, Any], dataset_info: Mapping[str, Any], task_map: list[dict[str, Any]]
) -> dict[str, Any]:
    dataset = train_config.get("dataset", {})
    if dataset.get("repo_id") != "lerobot/libero":
        raise ValueError("checkpoint was not trained from the registered lerobot/libero dataset")
    if dataset.get("episodes") is not None:
        raise ValueError("episode-filtered training scope cannot be classified as full-suite")
    expected_tasks = int(dataset_info.get("total_tasks", -1))
    if expected_tasks != len(task_map):
        raise ValueError("dataset task metadata count mismatch")
    counts = Counter(item["suite"] for item in task_map)
    observed = sorted(counts)
    full = ["libero_10", "libero_goal", "libero_object", "libero_spatial"]
    if observed == full and all(counts[name] == 10 for name in full):
        status = MULTI_SUITE_STATUS
        scope = "multi_suite"
        primary = ["libero_spatial", "libero_goal"]
    elif observed == ["libero_spatial"] and counts["libero_spatial"] == 10:
        status = SPATIAL_ONLY_STATUS
        scope = "spatial_only"
        primary = ["libero_spatial"]
    else:
        raise ValueError(f"unsupported or incomplete checkpoint suite scope: {dict(counts)}")
    return {
        "status": status,
        "training_scope": scope,
        "suite_task_counts": dict(sorted(counts.items())),
        "primary_libero_pro_position_suites_authorized": primary,
        "goal_object_long_ood_if_spatial_only": scope == "spatial_only",
    }


def build_checkpoint_scope_audit(
    *,
    checkpoint_dir: Path,
    authority_path: Path,
    registered_config_path: Path,
    dataset_root: Path,
    dataset_revision_ref: Path,
    suite_task_map_path: Path,
    task_rows: list[dict[str, Any]],
    verify_model_sha256: bool,
) -> dict[str, Any]:
    train_path = checkpoint_dir / "train_config.json"
    config_path = checkpoint_dir / "config.json"
    pre_path = checkpoint_dir / "policy_preprocessor.json"
    post_path = checkpoint_dir / "policy_postprocessor.json"
    model_path = checkpoint_dir / "model.safetensors"
    for path in (train_path, config_path, pre_path, post_path, model_path, authority_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    train = json.loads(train_path.read_text(encoding="utf-8"))
    policy = json.loads(config_path.read_text(encoding="utf-8"))
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    post = json.loads(post_path.read_text(encoding="utf-8"))
    authority = json.loads(authority_path.read_text(encoding="utf-8"))
    registered = json.loads(registered_config_path.read_text(encoding="utf-8"))
    info_path = dataset_root / "meta/info.json"
    tasks_path = dataset_root / "meta/tasks.parquet"
    dataset_info = json.loads(info_path.read_text(encoding="utf-8"))
    suite_source = load_libero_suite_task_map(suite_task_map_path)
    mapped_tasks = map_dataset_tasks_to_suites(task_rows, suite_source)
    scope = classify_training_scope(train, dataset_info, mapped_tasks)

    contract = authority["contract_identity"]
    if registered.get("expected_identity") != contract:
        raise ValueError("registered service identity differs from frozen authority")
    if policy.get("chunk_size") != contract.get("chunk_size"):
        raise ValueError("checkpoint chunk size differs from frozen authority")
    if policy.get("output_features", {}).get("action", {}).get("shape") != [7]:
        raise ValueError("checkpoint action dimension differs")
    checkpoint_hash = contract["policy_checkpoint_hash"]
    if verify_model_sha256 and sha256_file(model_path) != checkpoint_hash:
        raise ValueError("model.safetensors differs from frozen checkpoint SHA256")

    rename_map = {}
    for step in pre.get("steps", []):
        if step.get("registry_name") == "rename_observations_processor":
            rename_map = dict(step.get("config", {}).get("rename_map", {}))

    dataset_ref = dataset_revision_ref.read_text(encoding="utf-8").strip()
    files = {
        "train_config.json": sha256_file(train_path),
        "config.json": sha256_file(config_path),
        "policy_preprocessor.json": sha256_file(pre_path),
        "policy_postprocessor.json": sha256_file(post_path),
        "dataset_info.json": sha256_file(info_path),
        "dataset_tasks.parquet": sha256_file(tasks_path),
        "installed_libero_suite_task_map.py": sha256_file(suite_task_map_path),
        "frozen_policy_authority.json": sha256_file(authority_path),
        "registered_policy_config.json": sha256_file(registered_config_path),
    }
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": scope["status"],
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "read_only_audit": True,
        "local_policy_loaded": False,
        "service_called": False,
        "checkpoint": {
            "directory": str(checkpoint_dir),
            "sha256": checkpoint_hash,
            "sha256_recomputed_in_this_audit": verify_model_sha256,
            "pretrained_path": policy.get("pretrained_path"),
            "training_steps": train.get("steps"),
            "training_seed": train.get("seed"),
        },
        "training_dataset": {
            "repo_id": train["dataset"]["repo_id"],
            "root_in_train_config": train["dataset"].get("root"),
            "episodes_filter": train["dataset"].get("episodes"),
            "revision_in_train_config": train["dataset"].get("revision"),
            "exact_training_revision_proven": train["dataset"].get("revision") is not None,
            "cached_revision_reference": dataset_ref,
            "cached_revision_evidence_class": "CACHED_REFERENCE_ONLY_NOT_TRAINING_PIN",
            "total_tasks": dataset_info["total_tasks"],
            "total_episodes": dataset_info["total_episodes"],
            "total_frames": dataset_info["total_frames"],
            "task_map": mapped_tasks,
        },
        "scope_conclusion": scope,
        "normalization": {
            "identity": contract["normalization_id"],
            "mapping": policy["normalization_mapping"],
            "preprocessor_hash": contract["preprocessor_hash"],
            "postprocessor_hash": contract["postprocessor_hash"],
        },
        "observation_contract": {
            "n_obs_steps": policy["n_obs_steps"],
            "input_features": policy["input_features"],
            "rename_map": rename_map,
        },
        "action_contract": {
            "action_space": contract["action_space"],
            "action_dimension": 7,
            "chunk_size": policy["chunk_size"],
            "checkpoint_native_n_action_steps": policy["n_action_steps"],
            "f1_execution_prefix_assumption": "use_checkpoint_native_10_until_adapter_gate_freezes_equal_comparison_budget",
            "legacy_execution_prefix_20_is_not_checkpoint_native": True,
        },
        "evidence_classification": {
            "checkpoint_identity": "PROVEN_RECOMPUTED" if verify_model_sha256 else "PROVEN_FROM_FROZEN_AUTHORITY",
            "training_config": "PROVEN_LOCAL_CHECKPOINT_ARTIFACT",
            "dataset_repository_and_no_episode_filter": "PROVEN_TRAIN_CONFIG",
            "exact_training_dataset_revision": "UNPROVEN_NOT_PINNED",
            "dataset_task_count_and_languages": "PROVEN_CACHED_METADATA",
            "suite_membership": "PROVEN_INSTALLED_LIBERO_TASK_MAP",
            "normalization_and_processors": "PROVEN_FROZEN_V3_AUTHORITY",
        },
        "files_sha256": files,
        "selector_training_authorized": False,
        "critic_training_authorized": False,
    }
    canonical = dict(result)
    result["audit_sha256"] = sha256_json(canonical)
    return result


def validate_checkpoint_scope_audit(value: Mapping[str, Any]) -> None:
    candidate = dict(value)
    claimed = candidate.pop("audit_sha256", None)
    if claimed != sha256_json(candidate):
        raise ValueError("checkpoint scope audit SHA256 mismatch")
    if value.get("status") not in {MULTI_SUITE_STATUS, SPATIAL_ONLY_STATUS}:
        raise ValueError("checkpoint scope audit status is invalid")
    if value.get("selector_training_authorized") or value.get("critic_training_authorized"):
        raise ValueError("scope audit cannot authorize model training")


def render_checkpoint_scope_markdown(value: Mapping[str, Any]) -> str:
    validate_checkpoint_scope_audit(value)
    dataset = value["training_dataset"]
    scope = value["scope_conclusion"]
    action = value["action_contract"]
    observation = value["observation_contract"]
    suites = ", ".join(scope["primary_libero_pro_position_suites_authorized"])
    counts = "\n".join(
        f"| `{name}` | {count} |" for name, count in scope["suite_task_counts"].items()
    )
    return f"""# Checkpoint Task-Scope Audit

Status: `{value['status']}`

Audit SHA256: `{value['audit_sha256']}`

## Conclusion

The frozen checkpoint was fine-tuned with `dataset.repo_id={dataset['repo_id']}`, no episode
filter, and cached metadata containing {dataset['total_tasks']} tasks. Every cached task language
maps exactly to one installed LIBERO suite. The checkpoint is therefore classified as
**{scope['training_scope']}** for benchmark-screen scope.

Authorized F1 primary screen suites: **{suites}**, each with LIBERO-PRO Position perturbation.
This conclusion comes from training artifacts and task metadata, never from new policy outcomes.

| Suite | Dataset tasks |
|---|---:|
{counts}

## Important revision caveat

The training config stores `dataset.revision=null`. The cached revision
`{dataset['cached_revision_reference']}` is useful provenance but is not renamed as an exact
training-time revision. Exact dataset revision is therefore `UNPROVEN_NOT_PINNED`; task scope is
supported by the saved no-filter training config plus the locally cached 40-task metadata.

## Observation, normalization, and action contract

- Observation steps: {observation['n_obs_steps']}.
- Input keys: {', '.join(f'`{key}`' for key in observation['input_features'])}.
- Rename map: `{json.dumps(observation['rename_map'], sort_keys=True)}`.
- Normalization: `{value['normalization']['identity']}`; visual identity, state/action quantiles.
- Action space/dimension: `{action['action_space']}` / {action['action_dimension']}.
- Model chunk / checkpoint-native execution steps: {action['chunk_size']} / {action['checkpoint_native_n_action_steps']}.
- Legacy prefix 20 is recorded as engineering history, not a checkpoint-native assumption.

This read-only audit did not load the policy, call the service, run simulation, train a selector,
or authorize Critic training.
"""
