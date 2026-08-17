#!/usr/bin/env python3
"""Validate the deployed v3 service on preserved real LIBERO observations.

This is a deployment-contract validator. It does not create or step an
environment, load a local policy, generate candidates, or run a C3G experiment.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

# Direct execution sets sys.path to deployment/, while the audited service
# module is a repository-root file rather than an installed package.
import sys

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from c3g_policy_service import (
    IDENTITY_FIELDS,
    REQUEST_SCHEMA,
    RESPONSE_SCHEMA,
    array_hash,
    canonical_json_bytes,
    environment_action_transform_hash,
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def bytes_hash(array: np.ndarray) -> str:
    return sha256_bytes(np.ascontiguousarray(array).tobytes())


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
        temporary = Path(handle.name)
    os.replace(temporary, path)


def get_json(url: str, *, timeout: float) -> tuple[int, bytes, dict[str, Any]]:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        body = response.read()
        value = json.loads(body)
        if not isinstance(value, dict):
            raise RuntimeError(f"JSON object required from {url}")
        return int(response.status), body, value


def post_json(
    url: str, value: dict[str, Any], *, timeout: float
) -> tuple[int, bytes, dict[str, Any]]:
    body = canonical_json_bytes(value)
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_body = response.read()
            parsed = json.loads(response_body)
            if not isinstance(parsed, dict):
                raise RuntimeError("response JSON object required")
            return int(response.status), response_body, parsed
    except urllib.error.HTTPError as error:
        response_body = error.read()
        raise RuntimeError(
            f"HTTP {error.code}: {response_body.decode('utf-8', errors='replace')}"
        ) from error


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://127.0.0.1:8765")
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--observation", type=Path, required=True)
    parser.add_argument("--instruction", required=True)
    parser.add_argument("--expected-instruction-hash", required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--request-prefix", required=True)
    parser.add_argument("--validation-kind", required=True)
    parser.add_argument("--require-pose-clipping", action="store_true")
    parser.add_argument("--source-request-metadata", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args()

    if args.repeats != 3:
        raise RuntimeError("the frozen deployment protocol requires exactly 3 repeats")
    instruction_hash = sha256_bytes(args.instruction.encode("utf-8"))
    if instruction_hash != args.expected_instruction_hash:
        raise RuntimeError("instruction does not match the preserved instruction hash")

    identity_file_bytes = args.identity.read_bytes()
    identity_document = json.loads(identity_file_bytes)
    expected_identity = identity_document["contract_identity"]
    observation_bytes = args.observation.read_bytes()
    observation_hash = sha256_bytes(observation_bytes)
    source_request_metadata = None
    source_request_metadata_sha256 = None
    if args.source_request_metadata is not None:
        source_request_metadata_bytes = args.source_request_metadata.read_bytes()
        source_request_metadata = json.loads(source_request_metadata_bytes)
        source_request_metadata_sha256 = sha256_bytes(source_request_metadata_bytes)
        if source_request_metadata.get("observation_hash") != observation_hash:
            raise RuntimeError("source request metadata observation hash mismatch")
        if source_request_metadata.get("instruction_hash") != instruction_hash:
            raise RuntimeError("source request metadata instruction hash mismatch")
        if int(source_request_metadata.get("policy_seed")) != args.seed:
            raise RuntimeError("source request metadata policy seed mismatch")

    health_status, health_raw, health = get_json(
        args.endpoint.rstrip("/") + "/health", timeout=args.timeout
    )
    identity_status, live_identity_raw, live_identity = get_json(
        args.endpoint.rstrip("/") + "/identity", timeout=args.timeout
    )
    if health_status != 200 or identity_status != 200:
        raise RuntimeError("health and identity must return HTTP 200")
    if live_identity != expected_identity:
        raise RuntimeError("live identity does not exactly match frozen v3 identity")
    if health.get("policy_loaded") is not True:
        raise RuntimeError("policy_loaded must be true")

    expected_identity_hash = sha256_bytes(canonical_json_bytes(expected_identity))
    repeats: list[dict[str, Any]] = []
    for repeat_index in range(args.repeats):
        request_id = f"{args.request_prefix}:repeat-{repeat_index}"
        request_value = {
            "schema_version": REQUEST_SCHEMA,
            "request_id": request_id,
            "observation_bytes_base64": __import__("base64").b64encode(
                observation_bytes
            ).decode("ascii"),
            "observation_hash": observation_hash,
            "instruction": args.instruction,
            "deterministic_seed": args.seed,
            "expected_identity": expected_identity,
        }
        request_body = canonical_json_bytes(request_value)
        status, response_raw, response = post_json(
            args.endpoint.rstrip("/") + "/actions",
            request_value,
            timeout=args.timeout,
        )
        if status != 200:
            raise RuntimeError(f"expected HTTP 200, received {status}")
        if response.get("schema_version") != RESPONSE_SCHEMA:
            raise RuntimeError("response schema mismatch")
        if response.get("request_id") != request_id:
            raise RuntimeError("request ID echo mismatch")
        if response.get("observation_hash") != observation_hash:
            raise RuntimeError("observation hash echo mismatch")
        response_identity = {field: response[field] for field in IDENTITY_FIELDS}
        if response_identity != expected_identity:
            raise RuntimeError("response identity mismatch")

        raw = np.asarray(response["raw_action_chunk"], dtype=np.float64)
        postprocessed = np.asarray(
            response["postprocessed_action_chunk"], dtype=np.float64
        )
        environment = np.asarray(
            response["environment_action_chunk"], dtype=np.float64
        )
        expected_shape = (int(expected_identity["chunk_size"]), 7)
        if raw.shape != expected_shape or postprocessed.shape != expected_shape:
            raise RuntimeError("raw/postprocessed action shape mismatch")
        if environment.shape != expected_shape:
            raise RuntimeError("environment action shape mismatch")
        if response.get("action_dtype") != "float64":
            raise RuntimeError("action dtype mismatch")
        if not (
            np.isfinite(raw).all()
            and np.isfinite(postprocessed).all()
            and np.isfinite(environment).all()
        ):
            raise RuntimeError("non-finite action returned")

        expected_environment_pose = np.clip(postprocessed[..., :6], -1.0, 1.0)
        expected_environment_gripper = np.sign(postprocessed[..., 6])
        if not np.array_equal(environment[..., :6], expected_environment_pose):
            raise RuntimeError("environment pose is not exact clip(postprocessed pose)")
        if not np.array_equal(environment[..., 6], expected_environment_gripper):
            raise RuntimeError("environment gripper is not exact sign(postprocessed gripper)")
        if not np.all((environment >= -1.0) & (environment <= 1.0)):
            raise RuntimeError("environment action is outside [-1, 1]")
        if response.get("environment_action_transform_id") != expected_identity[
            "environment_action_transform_id"
        ]:
            raise RuntimeError("transform ID mismatch")
        if response.get("environment_action_transform_hash") != environment_action_transform_hash():
            raise RuntimeError("transform hash mismatch")

        observed_hashes = {
            "raw_action_hash": array_hash(raw),
            "postprocessed_action_hash": array_hash(postprocessed),
            "environment_action_hash": array_hash(environment),
        }
        for field, observed in observed_hashes.items():
            if response.get(field) != observed:
                raise RuntimeError(f"service action hash mismatch: {field}")

        repeats.append(
            {
                "repeat_index": repeat_index,
                "http_status": status,
                "request_id": request_id,
                "request_body_sha256": sha256_bytes(request_body),
                "response_body_sha256": sha256_bytes(response_raw),
                "response_identity_sha256": sha256_bytes(
                    canonical_json_bytes(response_identity)
                ),
                **observed_hashes,
                "raw_action_bytes_sha256": bytes_hash(raw),
                "postprocessed_action_bytes_sha256": bytes_hash(postprocessed),
                "environment_action_bytes_sha256": bytes_hash(environment),
                "shape": list(environment.shape),
                "dtype": str(environment.dtype),
                "all_finite": True,
                "pose_component_count": int(postprocessed[..., :6].size),
                "pose_clipped_component_count": int(
                    np.count_nonzero(postprocessed[..., :6] != environment[..., :6])
                ),
                "gripper_component_count": int(postprocessed[..., 6].size),
                "gripper_sign_exact_count": int(
                    np.count_nonzero(
                        environment[..., 6] == np.sign(postprocessed[..., 6])
                    )
                ),
                "gripper_sign_changed_count": int(
                    np.count_nonzero(postprocessed[..., 6] != environment[..., 6])
                ),
                "raw_action_chunk": raw.tolist(),
                "postprocessed_action_chunk": postprocessed.tolist(),
                "environment_action_chunk": environment.tolist(),
            }
        )

    exact_fields = (
        "raw_action_hash",
        "postprocessed_action_hash",
        "environment_action_hash",
        "raw_action_bytes_sha256",
        "postprocessed_action_bytes_sha256",
        "environment_action_bytes_sha256",
        "response_identity_sha256",
    )
    exact_across_repeats = {
        field: len({str(row[field]) for row in repeats}) == 1 for field in exact_fields
    }
    pose_clip_counts = [row["pose_clipped_component_count"] for row in repeats]
    gripper_sign_counts = [row["gripper_sign_exact_count"] for row in repeats]
    passed = (
        all(exact_across_repeats.values())
        and all(row["http_status"] == 200 for row in repeats)
        and all(row["shape"] == [50, 7] for row in repeats)
        and all(row["dtype"] == "float64" for row in repeats)
        and all(row["all_finite"] for row in repeats)
        and len(set(pose_clip_counts)) == 1
        and len(set(gripper_sign_counts)) == 1
        and (not args.require_pose_clipping or pose_clip_counts[0] > 0)
    )
    result = {
        "status": "POLICY_SERVICE_V3_ACTION_VALIDATION_PASS"
        if passed
        else "POLICY_SERVICE_V3_ACTION_VALIDATION_FAIL",
        "validation_kind": args.validation_kind,
        "started_and_finished_at": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "endpoint": args.endpoint,
        "service_pid": int(health["pid"]),
        "policy_protocol_version": expected_identity["policy_protocol_version"],
        "identity_file": str(args.identity.resolve()),
        "identity_file_sha256": sha256_bytes(identity_file_bytes),
        "live_identity_raw_sha256": sha256_bytes(live_identity_raw),
        "contract_identity_sha256": expected_identity_hash,
        "health_raw_sha256": sha256_bytes(health_raw),
        "observation_file": str(args.observation.resolve()),
        "observation_byte_count": len(observation_bytes),
        "observation_sha256": observation_hash,
        "instruction": args.instruction,
        "instruction_sha256": instruction_hash,
        "deterministic_seed": args.seed,
        "repeat_count": args.repeats,
        "source_request_metadata_file": (
            str(args.source_request_metadata.resolve())
            if args.source_request_metadata is not None
            else None
        ),
        "source_request_metadata_sha256": source_request_metadata_sha256,
        "source_request_metadata": source_request_metadata,
        "exact_across_repeats": exact_across_repeats,
        "pose_clipped_component_count": pose_clip_counts[0],
        "gripper_sign_exact_count": gripper_sign_counts[0],
        "gripper_sign_changed_count": repeats[0]["gripper_sign_changed_count"],
        "environment_action_in_valid_range": True,
        "local_policy_loaded": False,
        "service_started_by_validator": False,
        "environment_created": False,
        "environment_stepped": False,
        "candidate_generation": False,
        "c3g_experiment": False,
        "repeats": repeats,
    }
    atomic_write_json(args.output, result)
    print(json.dumps(result, sort_keys=True))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
