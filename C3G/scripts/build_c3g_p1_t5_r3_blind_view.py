#!/usr/bin/env python3
"""Build the R3 blind view atomically from strict pre-result authorities."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.blind_firewall import (
    FORBIDDEN_FIELD_FRAGMENTS,
    BlindArtifactReader,
    exact_schema,
)


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "p1_t5_r3_blind_view_v1"
OLD_BRANCH_ROOT = P1 / "p1_t5_v3_k8_recovery_execution/branches"

CANDIDATES = "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
ORDER = "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
SERVICE = "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
CONFIG = "configs/external_policy_identity.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def schemas() -> dict[str, frozenset[str]]:
    candidate_keys = {
        "candidate_id",
        "candidate_semantic_id",
        "canonical_row",
        "descriptor_sha256",
        "executed_prefix_contract_sha256",
        "formal_fraction",
        "full_action_contract_sha256",
        "k_eff",
        "parent_id",
        "realized_action_class",
        "source_action_sha256",
        "source_descriptor_fingerprint",
        "source_mapping_sha256",
        "source_parent_id",
        "trajectory_equivalence_class",
    }
    order_keys = {
        "branch_id",
        "candidate_id",
        "execution_index",
        "order_key_sha256",
        "parent_id",
        "repeat_id",
    }
    service_keys = {
        "authority_sha256",
        "deterministic_seed",
        "identity_sha256",
        "instruction",
        "instruction_sha256",
        "local_policy_loaded",
        "observation_file",
        "observation_sha256",
        "original_repeat_count",
        "raw_action_hash",
        "postprocessed_action_hash",
        "environment_action_hash",
        "schema_version",
        "service_started_by_c3g",
        "simulator_created_or_stepped",
        "source_path",
        "source_sha256",
        "status",
    }
    config_keys = {
        "authority_identity_path",
        "authority_identity_sha256",
        "base_url",
        "expected_identity",
        "health_path",
        "identity_path",
        "identity_response_sha256",
        "inference_path",
        "registered_at",
        "registration_status",
        "registration_transition",
        "replaced_registration_protocol",
        "timeout_seconds",
        "action_space",
        "chunk_size",
        "environment_action_transform_hash",
        "environment_action_transform_id",
        "normalization_id",
        "policy_checkpoint_hash",
        "policy_checkpoint_revision",
        "policy_protocol_version",
        "postprocessor_hash",
        "preprocessor_hash",
        "response_schema_version",
        "server_code_commit",
        "server_config_hash",
    }
    return {
        CANDIDATES: exact_schema(candidate_keys),
        ORDER: exact_schema(order_keys),
        SERVICE: exact_schema(service_keys),
        CONFIG: exact_schema(config_keys),
    }


def source_paths() -> list[tuple[str, Path, str]]:
    mapping = (
        REPO
        / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl"
    )
    return [
        ("parent_inventory", P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl", "hash_only"),
        ("vector_contract", P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json", "hash_only"),
        ("candidate_identity_audit", P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_AUDIT.json", "hash_only"),
        ("candidate_contract_rows", REPO / CANDIDATES, "strict_reader"),
        ("candidate_mapping", mapping, "hash_only"),
        ("formal_protocol", P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json", "hash_only"),
        ("execution_order", REPO / ORDER, "strict_reader"),
        ("metric_route_contract", P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json", "hash_only"),
        ("service_identity", REPO / CONFIG, "strict_reader"),
        ("fixed_probe_authority", REPO / SERVICE, "strict_reader"),
        ("environment_identity", REPO / "F2_R2_OBSERVABILITY_SCHEMA.json", "hash_only"),
        ("restore_task_identity", REPO / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json", "hash_only"),
    ]


def main() -> None:
    if OUTPUT.exists():
        raise SystemExit("R3_BLIND_VIEW_OUTPUT_NOT_FRESH")
    sources = source_paths()
    missing = [str(path) for _, path, _ in sources if not path.is_file()]
    if missing:
        raise SystemExit(f"missing pre-result authorities: {missing}")
    reader = BlindArtifactReader(REPO, schemas(), (OLD_BRANCH_ROOT,))
    candidates = reader.read_jsonl(CANDIDATES)
    order = reader.read_jsonl(ORDER)
    config = reader.read_json(CONFIG)
    service = reader.read_json(SERVICE)
    if len(candidates) != 144 or len(order) != 432:
        raise SystemExit("BLIND_AUTHORITY_CARDINALITY_MISMATCH")
    parent_ids = sorted({row["parent_id"] for row in order})
    if parent_ids != [f"P1D4R-{index:02d}" for index in range(18)]:
        raise SystemExit("BLIND_PARENT_SET_MISMATCH")
    view = {
        "schema_version": "c3g_p1_t5_r3_blind_view_v1",
        "status": "P1_T5_R3_BLIND_VIEW_FROZEN",
        "sources": [
            {
                "label": label,
                "path": str(path.relative_to(REPO)),
                "sha256": sha(path),
                "size_bytes": path.stat().st_size,
                "mode": mode,
            }
            for label, path, mode in sources
        ],
        "parent_contract": {
            "count": 18,
            "ids": parent_ids,
            "vector_files": [
                {
                    "parent_id": parent_id,
                    "sha256": sha(
                        P1 / "p1_t5_r0_exact_vectors_v1" / f"{parent_id}.npy"
                    ),
                }
                for parent_id in parent_ids
            ],
        },
        "candidate_contract": {
            "row_count": len(candidates),
            "fraction": 0.5,
            "ids": list(range(8)),
            "portfolio": [1, 5],
            "rows": candidates,
        },
        "execution_contract": {
            "row_count": len(order),
            "rows_sha256": sha(REPO / ORDER),
            "rows": order,
            "repeat_ids": [0, 1, 2],
            "reuse": 0,
            "automatic_retry": False,
        },
        "service_contract": {
            "timeout_seconds": config["timeout_seconds"],
            "identity_sha256": config["identity_response_sha256"],
            "identity": config["expected_identity"],
            "fixed_probe": {
                "observation_file": service["observation_file"],
                "observation_sha256": service["observation_sha256"],
                "instruction": service["instruction"],
                "instruction_sha256": service["instruction_sha256"],
                "deterministic_seed": service["deterministic_seed"],
                "raw_action_hash": service["raw_action_hash"],
                "postprocessed_action_hash": service["postprocessed_action_hash"],
                "environment_action_hash": service["environment_action_hash"],
                "authority_sha256": sha(REPO / SERVICE),
            },
            "local_policy_loaded": False,
            "service_started_by_c3g": False,
        },
    }
    rendered = json.dumps(view, sort_keys=True, separators=(",", ":")).casefold()
    collisions = sorted(token for token in FORBIDDEN_FIELD_FRAGMENTS if token in rendered)
    if collisions:
        raise SystemExit(f"BLIND_VIEW_FORBIDDEN_TOKEN:{collisions}")
    view["blind_view_sha256"] = canonical_sha(view)
    access = reader.summary()
    if access["forbidden_access_count"] != 0:
        raise SystemExit("PRODUCTION_BLIND_READER_FORBIDDEN_ACCESS")
    with tempfile.TemporaryDirectory(dir=P1, prefix=".p1_t5_r3_blind_view.") as tmp:
        temporary = Path(tmp)
        (temporary / "blind_view.json").write_text(
            json.dumps(view, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        (temporary / "access_log.json").write_text(
            json.dumps(access, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        Path(tmp).replace(OUTPUT)


if __name__ == "__main__":
    main()
