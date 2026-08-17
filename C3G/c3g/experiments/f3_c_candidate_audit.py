"""Formal offline F3-C candidate generation and quality audit."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.candidates.stage_conditioned_k8 import generate_stage_conditioned_k8
from c3g.data.real_fresh_lineage import action_array_hash


PASS = "F3_C_STAGE_CONDITIONED_K8_PROTOCOL_PASS"
BLOCKED_EFFECTIVE_K = "F3_C_BLOCKED_INSUFFICIENT_EFFECTIVE_K"
BLOCKED_SAFETY_IDENTITY = "F3_C_BLOCKED_SAFETY_OR_IDENTITY"
BLOCKED_INPUT_DRIFT = "F3_C_PIPELINE_BLOCKED_INPUT_DRIFT"
F3_D_AUTHORIZED = "F3_D_CANDIDATE_TRUTH_PILOT_AUTHORIZED_NOT_RUN"


class F3CAuditError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise F3CAuditError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def atomic_jsonl(path: Path, rows: list[Mapping[str, Any]]) -> None:
    atomic_bytes(
        path,
        b"".join((json.dumps(row, sort_keys=True) + "\n").encode() for row in rows),
    )


def atomic_text(path: Path, value: str) -> None:
    atomic_bytes(path, value.encode())


def atomic_npy(path: Path, array: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        np.save(handle, np.asarray(array), allow_pickle=False)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _verify_manifest(path: Path) -> dict[str, Any]:
    manifest = load_json(path)
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    require(manifest.get("manifest_sha256") == sha256_json(canonical), f"manifest self-hash drift: {path}")
    for relative, expected in manifest["files_sha256"].items():
        registered = path.parent / relative
        require(registered.is_file() and sha256_file(registered) == expected, f"manifest file drift: {registered}")
    return manifest


def _source_lock(root: Path, protocol: Mapping[str, Any]) -> str:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True)
    require(status.returncode == 0 and not status.stdout, "worktree is not clean")
    protocol_path = root / "F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json"
    committed_protocol = subprocess.check_output(
        ["git", "show", f"{commit}:F3_C_STAGE_CONDITIONED_K8_PROTOCOL.json"], cwd=root
    )
    require(committed_protocol == protocol_path.read_bytes(), "protocol is not exact at source-lock commit")
    require(protocol["audit_source_sha256"], "audit source hashes are not frozen")
    for relative, expected in protocol["audit_source_sha256"].items():
        path = root / relative
        require(path.is_file() and sha256_file(path) == expected, f"source drift: {relative}")
        committed = subprocess.check_output(["git", "show", f"{commit}:{relative}"], cwd=root)
        require(hashlib.sha256(committed).hexdigest() == expected, f"source not exact at commit: {relative}")
    return commit


def _parent_dir(root: Path, protocol: Mapping[str, Any], parent: Mapping[str, Any]) -> Path:
    return (
        root
        / protocol["input_dir"]
        / "episodes"
        / parent["bundle_id"]
        / "parents"
        / f"decision-{int(parent['parent_decision']):03d}"
    )


def verify_inputs(root: Path, protocol: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = root / protocol["output_dir"]
    require(not output.exists(), "F3-C output path is not fresh")
    for relative, expected in protocol["input_authority_sha256"].items():
        path = root / relative
        require(path.is_file() and sha256_file(path) == expected, f"input drift: {relative}")
    for relative, expected in protocol["downstream_protocol_sha256"].items():
        path = root / relative
        require(path.is_file() and sha256_file(path) == expected, f"downstream protocol drift: {relative}")

    input_dir = root / protocol["input_dir"]
    _verify_manifest(input_dir / "F3_A_COLLECTION_MANIFEST.json")
    _verify_manifest(input_dir / "independent_validation/F3_A_INDEPENDENT_VALIDATION_MANIFEST.json")
    _verify_manifest(root / "outputs/f3_b_multi_parent_recoverability/F3_B_MANIFEST.json")
    f3a = load_json(root / "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_REPORT.json")
    f3b = load_json(root / "outputs/f3_b_multi_parent_recoverability/F3_B_RECOVERABILITY_REPORT.json")
    f3b_validation = load_json(root / "outputs/f3_b_multi_parent_recoverability/F3_B_INDEPENDENT_VALIDATION.json")
    require(
        f3a.get("status") == "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_COMPLETE"
        and f3a["independent_validation"]["status"] == "F3_A_INDEPENDENT_VALIDATION_PASS"
        and f3a["independent_validation"]["exact_restore_count"] == 312,
        "F3-A completion audit drift",
    )
    require(
        f3b.get("status") == "F3_B_MULTI_PARENT_RECOVERABILITY_GATE_PASS"
        and f3b["gate"]["recoverable_count"] == 4
        and f3b["gate"]["valid_canonical_parent_count"] == 4,
        "F3-B gate drift",
    )
    require(
        f3b_validation.get("status") == "F3_B_INDEPENDENT_VALIDATION_PASS"
        and len(f3b_validation["checks"]) == 11
        and all(f3b_validation["checks"].values()),
        "F3-B independent validation drift",
    )
    historical = f3b["historical_f2_r2_t3"]
    require(
        historical["preserved_not_overwritten"] is True
        and historical["recoverable_count"] == 1
        and historical["recoverable_proportion"] == 0.25
        and historical["classification"] == "HISTORICAL_SINGLE_PARENT_PROTOCOL_RESULT",
        "historical F2-R2-T3 result drift",
    )
    boundaries = f3b["execution_boundaries"]
    require(
        boundaries["candidate_generated"] is False
        and boundaries["candidate_truth_run"] is False
        and boundaries["opportunity_run"] is False
        and boundaries["critic_trained"] is False,
        "forbidden pre-F3-C work detected",
    )

    canonical = load_json(root / "outputs/f3_b_multi_parent_recoverability/canonical_parent_rows.json")
    require(len(canonical) == len(protocol["canonical_parents"]) == 4, "canonical parent count drift")
    validated = load_jsonl(input_dir / "independent_validation/validated_parent_timeseries_rows.jsonl")
    result: list[dict[str, Any]] = []
    for frozen in protocol["canonical_parents"]:
        actual = next((row for row in canonical if int(row["init_row"]) == int(frozen["parent_row"])), None)
        require(actual is not None, f"missing canonical row {frozen['parent_row']}")
        require(
            int(actual["selected_decision"]) == int(frozen["parent_decision"])
            and actual["failure_type"] == frozen["failure_type"]
            and actual["snapshot_hash"] == frozen["snapshot_hash"]
            and actual["observation_hash"] == frozen["observation_hash"]
            and actual["selected"] is True,
            f"F3-B canonical identity drift: row {frozen['parent_row']}",
        )
        parent_row = next(
            (
                row
                for row in validated
                if int(row["init_row"]) == int(frozen["parent_row"])
                and int(row["repeat_index"]) == 0
                and int(row["decision_index"]) == int(frozen["parent_decision"])
            ),
            None,
        )
        require(parent_row is not None, f"validated canonical payload missing: row {frozen['parent_row']}")
        require(
            parent_row["bundle_id"] == frozen["bundle_id"]
            and parent_row["parent_id"] == frozen["parent_id"]
            and parent_row["snapshot_closure_sha256"] == frozen["snapshot_hash"]
            and parent_row["observation_bytes_sha256"] == frozen["observation_hash"]
            and parent_row["environment_action_sha256"] == frozen["base_environment_action_hash"]
            and parent_row["exact_restore"] is True
            and parent_row["pre_terminal"] is True,
            f"F3-A canonical payload identity drift: row {frozen['parent_row']}",
        )
        parent_dir = _parent_dir(root, protocol, frozen)
        parent_manifest = _verify_manifest(parent_dir / "PARENT_MANIFEST.json")
        require(
            parent_manifest["snapshot_closure_sha256"] == frozen["snapshot_hash"]
            and sha256_file(parent_dir / "observation.bin") == frozen["observation_hash"],
            f"canonical parent file drift: row {frozen['parent_row']}",
        )
        with np.load(parent_dir / "base_actions.npz", allow_pickle=False) as archive:
            base = np.asarray(archive["environment"], dtype=np.float64)
        require(action_array_hash(base) == frozen["base_environment_action_hash"], f"Base action drift: row {frozen['parent_row']}")
        result.append({"frozen": dict(frozen), "validated": parent_row, "base": base})
    return result


def _identity_checks(
    base: np.ndarray,
    generated: tuple[Any, ...],
    *,
    failure_type: str,
) -> dict[str, bool]:
    base_hash = action_array_hash(base)
    hashes = [action_array_hash(candidate.before_safety) for candidate in generated]
    result = {
        "base_index_0_exact": bool(
            generated[0].candidate_index == 0
            and generated[0].candidate_family == "base"
            and np.array_equal(generated[0].before_safety, base)
            and generated[0].after_safety is not None
            and np.array_equal(generated[0].after_safety, base)
        ),
        "candidate_indices_exact": [candidate.candidate_index for candidate in generated] == list(range(8)),
        "all_nonbase_hashes_differ_from_base": all(value != base_hash for value in hashes[1:]),
        "all_before_hashes_unique": len(set(hashes)) == 8,
    }
    if failure_type == "NO_CONTACT":
        result["no_contact_gripper_preserved"] = all(
            np.array_equal(candidate.before_safety[:, 6], base[:, 6]) for candidate in generated
        )
    else:
        result["gripper_candidates_pose_preserved"] = all(
            np.array_equal(generated[index].before_safety[:, :6], base[:, :6]) for index in (3, 4, 5)
        )
        result["pose_candidates_gripper_preserved"] = all(
            np.array_equal(generated[index].before_safety[:, 6], base[:, 6]) for index in (1, 2, 6, 7)
        )
        base_polarities = set(np.unique(base[:, 6]).tolist())
        result["gripper_polarity_not_reversed"] = all(
            set(np.unique(generated[index].before_safety[:, 6]).tolist()).issubset(base_polarities)
            for index in (3, 4, 5)
        )
    return result


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# F3-C Stage-conditioned K=8 Offline Candidate Quality Audit",
        "",
        f"Status: `{report['status']}`",
        "",
        "The audit used only the four frozen F3-B canonical parents and generated no candidate outcomes.",
        "The failure/stage label is privileged development input; no final deployment trigger claim is authorized.",
        "",
        "| Row | Failure | Registered K | Safety valid | Effective K | Duplicate ratio | Base exact |",
        "|---:|---|---:|---:|---:|---:|---|",
    ]
    for row in report["parent_quality"]:
        lines.append(
            f"| {row['parent_row']} | {row['failure_type']} | {row['registered_k']} | "
            f"{row['safety_valid_candidate_count']} | {row['effective_k']} | "
            f"{row['duplicate_ratio']:.3f} | {str(row['base_preservation_exact']).lower()} |"
        )
    lines.extend(
        [
            "",
            f"Mean effective K: `{report['aggregate']['mean_effective_k']:.3f}`.",
            f"Safety rejection rate: `{report['aggregate']['safety_rejection_rate']:.3f}`.",
            f"Final route: `{report['route']['status']}`.",
            "",
            "Simulator rollouts, resets, env steps, provider requests, policy inference, candidate outcomes, "
            "Opportunity, Selector, and Critic all remained zero/not run.",
        ]
    )
    return "\n".join(lines) + "\n"


def run_audit(*, repo_root: Path, protocol_path: Path) -> dict[str, Any]:
    root = repo_root.resolve()
    protocol = load_json(protocol_path)
    require(protocol.get("status") == "F3_C_PROTOCOL_PREPARED_AUTHORIZED_NOT_EXECUTED", "protocol status drift")
    parents = verify_inputs(root, protocol)
    audit_commit = _source_lock(root, protocol)
    output = root / protocol["output_dir"]
    output.mkdir(parents=True, exist_ok=False)

    rows: list[dict[str, Any]] = []
    parent_quality: list[dict[str, Any]] = []
    family_counter: Counter[str] = Counter()
    family_valid_counter: Counter[str] = Counter()
    rejection_counter: Counter[str] = Counter()
    identity_all = True
    for item in parents:
        parent = item["frozen"]
        base = item["base"]
        failure_type = parent["failure_type"]
        generated = generate_stage_conditioned_k8(
            base,
            failure_type=failure_type,
            slots=protocol["candidate_slots"][failure_type],
            contract=protocol["action_contract"],
        )
        checks = _identity_checks(base, generated, failure_type=failure_type)
        identity_all = identity_all and all(checks.values())
        candidate_ids: list[str] = []
        valid_hashes: list[str] = []
        for candidate in generated:
            family = candidate.candidate_family
            candidate_id = (
                f"f3c-row{int(parent['parent_row']):02d}-d{int(parent['parent_decision']):03d}-"
                f"k{candidate.candidate_index}-{family}"
            )
            candidate_ids.append(candidate_id)
            action_dir = output / "actions" / f"row-{int(parent['parent_row']):02d}" / f"candidate-{candidate.candidate_index:02d}-{family}"
            before_path = action_dir / "before_safety.npy"
            atomic_npy(before_path, candidate.before_safety)
            after_path: Path | None = None
            prefix_path: Path | None = None
            after_hash: str | None = None
            prefix_hash: str | None = None
            after_file_hash: str | None = None
            prefix_file_hash: str | None = None
            if candidate.after_safety is not None:
                after_path = action_dir / "after_safety.npy"
                prefix_path = action_dir / "executed_prefix.npy"
                atomic_npy(after_path, candidate.after_safety)
                atomic_npy(prefix_path, candidate.after_safety[: int(protocol["action_contract"]["execution_prefix"])])
                after_hash = action_array_hash(candidate.after_safety)
                prefix_hash = action_array_hash(candidate.after_safety[: int(protocol["action_contract"]["execution_prefix"])])
                after_file_hash = sha256_file(after_path)
                prefix_file_hash = sha256_file(prefix_path)
                valid_hashes.append(after_hash)
                family_valid_counter[family] += 1
            family_counter[family] += 1
            rejection_counter.update(candidate.rejection_reasons)
            rows.append(
                {
                    "schema_version": "c3g_f3_c_candidate_set_row_v1",
                    "candidate_id": candidate_id,
                    "candidate_index": candidate.candidate_index,
                    "candidate_family": family,
                    "candidate_parameters": dict(candidate.parameters),
                    "derived_parameters": dict(candidate.derived_parameters),
                    "parent_row": parent["parent_row"],
                    "parent_decision": parent["parent_decision"],
                    "parent_id": parent["parent_id"],
                    "failure_type": failure_type,
                    "parent_snapshot_hash": parent["snapshot_hash"],
                    "parent_observation_hash": parent["observation_hash"],
                    "base_action_hash": action_array_hash(base),
                    "before_safety_action_hash": action_array_hash(candidate.before_safety),
                    "after_safety_action_hash": after_hash,
                    "executed_prefix_hash": prefix_hash,
                    "before_safety_path": str(before_path.relative_to(output)),
                    "after_safety_path": None if after_path is None else str(after_path.relative_to(output)),
                    "executed_prefix_path": None if prefix_path is None else str(prefix_path.relative_to(output)),
                    "before_safety_file_sha256": sha256_file(before_path),
                    "after_safety_file_sha256": after_file_hash,
                    "executed_prefix_file_sha256": prefix_file_hash,
                    "action_shape": list(candidate.before_safety.shape),
                    "action_dtype": str(candidate.before_safety.dtype),
                    "action_space": protocol["action_contract"]["action_space"],
                    "execution_prefix": protocol["action_contract"]["execution_prefix"],
                    "valid": candidate.valid,
                    "rejection_reasons": list(candidate.rejection_reasons),
                    "candidate_outcome_observed": False,
                }
            )
        require(len(candidate_ids) == len(set(candidate_ids)) == 8, f"candidate ID collision: row {parent['parent_row']}")
        safety_valid = len(valid_hashes)
        unique_valid = len(set(valid_hashes))
        duplicate_ratio = 0.0 if not valid_hashes else (safety_valid - unique_valid) / safety_valid
        parent_quality.append(
            {
                "parent_row": parent["parent_row"],
                "parent_decision": parent["parent_decision"],
                "failure_type": failure_type,
                "registered_k": 8,
                "safety_valid_candidate_count": safety_valid,
                "unique_valid_action_hashes": unique_valid,
                "effective_k": unique_valid,
                "duplicate_ratio": duplicate_ratio,
                "safety_rejection_rate": (8 - safety_valid) / 8,
                "family_count": len({candidate.candidate_family for candidate in generated}),
                "base_preservation_exact": checks["base_index_0_exact"],
                "identity_checks": checks,
            }
        )

    total_valid = sum(row["safety_valid_candidate_count"] for row in parent_quality)
    total_unique = sum(row["unique_valid_action_hashes"] for row in parent_quality)
    mean_effective = float(np.mean([row["effective_k"] for row in parent_quality]))
    unsupported_dtype = sum(row["rejection_reasons"].count("unsupported_dtype") for row in rows)
    nan_inf = sum(row["rejection_reasons"].count("nan_or_inf") for row in rows)
    base_exact = all(row["base_preservation_exact"] for row in parent_quality)
    effective_gate = all(
        row["registered_k"] == 8
        and row["safety_valid_candidate_count"] >= int(protocol["gate"]["minimum_safety_valid_per_parent"])
        and row["unique_valid_action_hashes"] >= int(protocol["gate"]["minimum_unique_valid_hashes_per_parent"])
        for row in parent_quality
    ) and mean_effective >= float(protocol["gate"]["minimum_mean_effective_k"])
    safety_identity_gate = identity_all and base_exact and unsupported_dtype == 0 and nan_inf == 0
    status = PASS if safety_identity_gate and effective_gate else (
        BLOCKED_SAFETY_IDENTITY if not safety_identity_gate else BLOCKED_EFFECTIVE_K
    )
    route = F3_D_AUTHORIZED if status == PASS else "F3_D_NOT_AUTHORIZED"
    aggregate = {
        "canonical_parent_count": 4,
        "registered_candidate_slots": len(rows),
        "safety_valid_candidates": total_valid,
        "unique_valid_action_hashes_parent_sum": total_unique,
        "mean_effective_k": mean_effective,
        "duplicate_ratio": 0.0 if not total_valid else (total_valid - total_unique) / total_valid,
        "rejected_candidates": len(rows) - total_valid,
        "safety_rejection_rate": (len(rows) - total_valid) / len(rows),
        "base_preservation_exact": base_exact,
        "unsupported_dtype": unsupported_dtype,
        "nan_or_inf": nan_inf,
    }
    family_summary = {
        "schema_version": "c3g_f3_c_candidate_family_summary_v1",
        "registered_by_family": dict(sorted(family_counter.items())),
        "safety_valid_by_family": dict(sorted(family_valid_counter.items())),
        "failure_type_slots": protocol["candidate_slots"],
        "privileged_stage_label_used_for_development_candidate_family_assignment": True,
        "final_deployment_claim_authorized": False,
    }
    safety_audit = {
        "schema_version": "c3g_f3_c_candidate_safety_audit_v1",
        "status": "PASS" if safety_identity_gate else BLOCKED_SAFETY_IDENTITY,
        "contract": protocol["action_contract"],
        "parent_quality": parent_quality,
        "rejection_reason_counts": dict(sorted(rejection_counter.items())),
        "unsupported_dtype": unsupported_dtype,
        "nan_or_inf": nan_inf,
        "base_preservation_exact": base_exact,
        "clipping_used": False,
        "family_fallback_used": False,
    }
    diversity_audit = {
        "schema_version": "c3g_f3_c_candidate_diversity_audit_v1",
        "status": "PASS" if effective_gate else BLOCKED_EFFECTIVE_K,
        "parent_quality": parent_quality,
        "mean_effective_k": mean_effective,
        "duplicate_ratio": aggregate["duplicate_ratio"],
        "gate": protocol["gate"],
    }
    report = {
        "schema_version": "c3g_f3_c_report_v1",
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "audit_git_commit": audit_commit,
        "input_lock": {
            "status": "F3_C_T0_INPUT_STATE_CODE_LOCK_PASS",
            "f3_a": "F3_A_STAGE_AWARE_MULTI_PARENT_REPLAY_COMPLETE",
            "f3_b": "F3_B_MULTI_PARENT_RECOVERABILITY_GATE_PASS",
            "f3_b_independent_validation": "PASS_11_OF_11",
            "canonical_parent_count": 4,
            "input_authority_sha256": protocol["input_authority_sha256"],
            "downstream_protocol_sha256": protocol["downstream_protocol_sha256"],
        },
        "selected_task": protocol["selected_task"],
        "parent_quality": parent_quality,
        "aggregate": aggregate,
        "gate": {
            "safety_and_identity_passed": safety_identity_gate,
            "effective_k_passed": effective_gate,
            "status": status,
        },
        "privileged_scope": protocol["privileged_scope"],
        "historical_results_preserved": {
            "f2_r2_t3_single_parent": {"recoverable": 1, "failures": 4, "proportion": 0.25},
            "f3_b_multi_parent": {"recoverable": 4, "failures": 4, "proportion": 1.0},
        },
        "frozen_future_protocols": protocol["downstream_protocol_sha256"],
        "execution_boundaries": {
            "simulator_rollouts": 0,
            "simulator_resets": 0,
            "environment_steps": 0,
            "base_reruns": 0,
            "provider_requests": 0,
            "policy_inference_requests": 0,
            "candidate_outcomes": 0,
            "candidate_truth_pilot_run": False,
            "opportunity_run": False,
            "selector_trained": False,
            "critic_trained": False,
            "formal_held_out_access": False,
        },
        "route": {
            "status": route,
            "f3_d_authorized": status == PASS,
            "f3_d_executed": False,
            "formal_opportunity": "NOT_RUN",
            "critic": "NOT_AUTHORIZED",
        },
        "material_passport": {
            **protocol["material_passport"],
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "verification_status": "GENERATED_AWAITING_INDEPENDENT_VALIDATION",
        },
    }
    atomic_jsonl(output / "candidate_set_rows.jsonl", rows)
    atomic_json(output / "candidate_family_summary.json", family_summary)
    atomic_json(output / "candidate_safety_audit.json", safety_audit)
    atomic_json(output / "candidate_diversity_audit.json", diversity_audit)
    atomic_json(output / "F3_C_REPORT.json", report)
    atomic_text(output / "F3_C_REPORT.md", _report_markdown(report))
    atomic_text(
        output / "F3_C_EXECUTION.log",
        "\n".join(
            [
                f"status={status}",
                f"route={route}",
                f"audit_git_commit={audit_commit}",
                f"canonical_parents={len(parent_quality)}",
                f"registered_candidate_slots={len(rows)}",
                f"safety_valid_candidates={total_valid}",
                f"mean_effective_k={mean_effective:.6f}",
                f"duplicate_ratio={aggregate['duplicate_ratio']:.6f}",
                "simulator_rollouts=0",
                "provider_requests=0",
                "candidate_outcomes=0",
                "critic_trained=false",
            ]
        )
        + "\n",
    )
    return report
