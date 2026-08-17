"""Deterministic two-episode acceptance for F2-R1 termination recovery."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from c3g.experiments.position_base_screen import _run_episode, environment_seed
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


SCHEMA = "c3g_f2_r1_deterministic_revalidation_v1"
PASS = "F2_R1_DETERMINISTIC_EPISODE_REVALIDATION_PASS"
BLOCKED = "PIPELINE_BLOCKED_TERMINATION_NONDETERMINISM"
EXACT_FIELDS = (
    "terminal_success",
    "termination_reason",
    "step_count",
    "decision_count",
    "provider_request_count",
    "action_sequence_hash",
    "final_state_closure_hash",
    "final_observation_hash",
)


class TerminationRevalidationError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TerminationRevalidationError(f"JSON object required: {path}")
    return value


def _atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def validate_config(config: Mapping[str, Any]) -> None:
    expected = {
        "schema_version": SCHEMA,
        "device": "cpu",
        "patch_commit": "d5778ba5e36fa70318dcfed2f58862907cdd4e77",
        "acceptance_commit": "aae22501fda9aca1fbd26a8abf7088c94de94e33",
        "repeats": 3,
        "execution_prefix": 10,
        "max_steps": 400,
        "policy_seed": 0,
        "candidate_generation": False,
        "selector": False,
        "critic": False,
        "local_policy": False,
    }
    mismatches = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise TerminationRevalidationError(f"R1-T5 config mismatch: {mismatches}")
    cases = config.get("cases")
    if not isinstance(cases, list) or cases != [
        {
            "case_id": "known_success",
            "suite": "libero_spatial_swap",
            "suite_index": 0,
            "task_id": 0,
            "episode_index": 0,
            "environment_seed": 20260715,
            "expected_terminal_success": True,
            "expected_terminal_reason": "SUCCESS",
        },
        {
            "case_id": "recovered_time_limit",
            "suite": "libero_spatial_swap",
            "suite_index": 0,
            "task_id": 1,
            "episode_index": 0,
            "environment_seed": 20260815,
            "expected_terminal_success": False,
            "expected_terminal_reason": "TIME_LIMIT",
        },
    ]:
        raise TerminationRevalidationError("R1-T5 cases drift")


def compare_repeats(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 3:
        raise TerminationRevalidationError("deterministic case requires three repeats")
    reference = rows[0]
    comparisons = {
        field: all(row.get(field) == reference.get(field) for row in rows[1:])
        for field in EXACT_FIELDS
    }
    comparisons["post_terminal_step_attempts_zero"] = all(
        int(row.get("post_terminal_step_attempts", -1)) == 0 for row in rows
    )
    comparisons["provider_calls_after_terminal_zero"] = all(
        int(row.get("provider_calls_after_terminal", -1)) == 0 for row in rows
    )
    return {
        "all_exact": all(comparisons.values()),
        "field_exact": comparisons,
        "reference": {field: reference.get(field) for field in EXACT_FIELDS},
    }


def _write_repeat(
    root: Path,
    *,
    case_id: str,
    repeat_index: int,
    summary: Mapping[str, Any],
    steps: Sequence[Mapping[str, Any]],
) -> None:
    name = f"{case_id}-repeat-{repeat_index:02d}"
    final = root / "repeats" / name
    temporary = final.with_name(f".{name}.tmp")
    if final.exists() or temporary.exists():
        raise TerminationRevalidationError(f"repeat output exists: {name}")
    temporary.mkdir(parents=True)
    _atomic_json(temporary / "episode_summary.json", dict(summary))
    _atomic_text(
        temporary / "step_rows.jsonl",
        "".join(json.dumps(dict(row), sort_keys=True) + "\n" for row in steps),
    )
    manifest = {
        "schema_version": SCHEMA,
        "case_id": case_id,
        "repeat_index": repeat_index,
        "bundle_complete": True,
        "files_sha256": {
            path.name: sha256_file(path)
            for path in sorted(temporary.iterdir())
            if path.is_file()
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(temporary / "REPEAT_MANIFEST.json", manifest)
    temporary.replace(final)


def run_revalidation(
    *, repo_root: Path | str, config_path: Path | str, protocol_path: Path | str
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    config_path = Path(config_path).resolve()
    protocol_path = Path(protocol_path).resolve()
    config = _json(config_path)
    protocol = _json(protocol_path)
    validate_config(config)
    if protocol.get("status") != "F2_R1_T5_PROTOCOL_LOCKED_NOT_EXECUTED":
        raise TerminationRevalidationError("R1-T5 protocol is not locked")
    if protocol.get("config_sha256") != sha256_file(config_path):
        raise TerminationRevalidationError("R1-T5 config hash drift")
    for relative, expected in protocol["source_sha256"].items():
        if sha256_file(root / relative) != expected:
            raise TerminationRevalidationError(f"R1-T5 source drift: {relative}")
    if subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=root, text=True
    ).strip():
        raise TerminationRevalidationError("R1-T5 requires a clean commit")

    output = root / config["output_dir"]
    work = output.with_name(f".{output.name}.work")
    if output.exists() or work.exists():
        raise TerminationRevalidationError("R1-T5 output already exists")
    work.mkdir(parents=True)
    _atomic_json(work / "config.snapshot.json", config)
    _atomic_json(work / "protocol.snapshot.json", protocol)

    base = _json(root / config["base_screen_config"])
    task_report = _json(root / config["task_transplant_report"])
    task_identities = {
        (row["suite"], int(row["task_id"])): row["task_definition_identity"][
            "identity_sha256"
        ]
        for row in task_report["task_rows"]
    }
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(_json(root / config["service_config"]))
    )
    identity = client.identity()
    identity_sha256 = sha256_json(identity.to_dict())
    if identity_sha256 != config["required_service_identity_sha256"]:
        raise TerminationRevalidationError("R1-T5 service identity drift")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()

    case_reports = []
    all_rows = []
    for case in config["cases"]:
        if environment_seed(
            base,
            int(case["suite_index"]),
            int(case["task_id"]),
            int(case["episode_index"]),
        ) != int(case["environment_seed"]):
            raise TerminationRevalidationError("R1-T5 environment seed drift")
        repeats = []
        for repeat_index in range(int(config["repeats"])):
            summary, steps = _run_episode(
                root=root,
                config=base,
                client=client,
                identity=identity,
                identity_sha256=identity_sha256,
                expected_task_identities=task_identities,
                commit=commit,
                suite_index=int(case["suite_index"]),
                suite=case["suite"],
                task_id=int(case["task_id"]),
                episode_index=int(case["episode_index"]),
            )
            summary["case_id"] = case["case_id"]
            summary["repeat_index"] = repeat_index
            for row in steps:
                row["case_id"] = case["case_id"]
                row["repeat_index"] = repeat_index
            _write_repeat(
                work,
                case_id=case["case_id"],
                repeat_index=repeat_index,
                summary=summary,
                steps=steps,
            )
            repeats.append(summary)
            all_rows.append(summary)
        comparison = compare_repeats(repeats)
        expected = all(
            row["terminal_success"] == case["expected_terminal_success"]
            and row["termination_reason"] == case["expected_terminal_reason"]
            for row in repeats
        )
        case_reports.append(
            {
                "case": case,
                "repeat_count": len(repeats),
                "expected_outcome_exact": expected,
                "comparison": comparison,
            }
        )
    passed = all(
        row["expected_outcome_exact"] and row["comparison"]["all_exact"]
        for row in case_reports
    )
    final_identity = client.identity().to_dict()
    if final_identity != identity.to_dict():
        raise TerminationRevalidationError("R1-T5 service identity drift after repeats")
    status = PASS if passed else BLOCKED
    report = {
        "schema_version": SCHEMA,
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "collector_git_commit": commit,
        "service_identity_sha256": identity_sha256,
        "service_identity_drift": False,
        "case_count": len(case_reports),
        "repeat_count": len(all_rows),
        "case_reports": case_reports,
        "post_terminal_step_attempts": sum(
            int(row["post_terminal_step_attempts"]) for row in all_rows
        ),
        "provider_calls_after_terminal": sum(
            int(row["provider_calls_after_terminal"]) for row in all_rows
        ),
        "infrastructure_failure_count": sum(
            int(row["infrastructure_failure_count"]) for row in all_rows
        ),
        "candidate_generation_used": False,
        "selector_or_critic_trained": False,
        "local_policy_loaded": False,
        "service_started_or_restarted_by_collector": False,
        "task_selection_authorized": False,
    }
    _atomic_json(work / "F2_R1_T5_REPORT.json", report)
    files = {
        str(path.relative_to(work)): sha256_file(path)
        for path in sorted(work.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": SCHEMA,
        "status": status,
        "files_sha256": files,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    _atomic_json(work / "F2_R1_T5_MANIFEST.json", manifest)
    work.replace(output)
    _atomic_json(root / config["root_report_json"], report)
    markdown = f"""# F2-R1 Deterministic Episode Revalidation

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15
- Verification Status: {'VERIFIED' if passed else 'UNVERIFIED'}
- Version Label: f2_r1_t5_revalidation_v1

Status: `{status}`

- Cases: 2
- Repeats: 3 per case, 6 total
- Post-terminal environment steps: {report['post_terminal_step_attempts']}
- Provider calls after terminal: {report['provider_calls_after_terminal']}
- Infrastructure failures: {report['infrastructure_failure_count']}
"""
    _atomic_text(root / config["root_report_md"], markdown)
    return report


def validate_output(output_dir: Path | str) -> dict[str, Any]:
    output = Path(output_dir)
    report = _json(output / "F2_R1_T5_REPORT.json")
    manifest = _json(output / "F2_R1_T5_MANIFEST.json")
    if report.get("status") != PASS or report.get("repeat_count") != 6:
        raise TerminationRevalidationError("R1-T5 did not pass all six repeats")
    if report.get("post_terminal_step_attempts") or report.get(
        "provider_calls_after_terminal"
    ) or report.get("infrastructure_failure_count"):
        raise TerminationRevalidationError("R1-T5 contains terminal/infrastructure failure")
    repeat_manifests = sorted((output / "repeats").glob("*/REPEAT_MANIFEST.json"))
    if len(repeat_manifests) != 6:
        raise TerminationRevalidationError("R1-T5 repeat bundle count drift")
    for path in repeat_manifests:
        value = _json(path)
        for relative, expected in value["files_sha256"].items():
            if sha256_file(path.parent / relative) != expected:
                raise TerminationRevalidationError("R1-T5 repeat hash mismatch")
        canonical = {key: val for key, val in value.items() if key != "manifest_sha256"}
        if sha256_json(canonical) != value["manifest_sha256"]:
            raise TerminationRevalidationError("R1-T5 repeat manifest mismatch")
    for relative, expected in manifest["files_sha256"].items():
        if sha256_file(output / relative) != expected:
            raise TerminationRevalidationError("R1-T5 output hash mismatch")
    canonical = {key: val for key, val in manifest.items() if key != "manifest_sha256"}
    if sha256_json(canonical) != manifest["manifest_sha256"]:
        raise TerminationRevalidationError("R1-T5 manifest mismatch")
    return report
