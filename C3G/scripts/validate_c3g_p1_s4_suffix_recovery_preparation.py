#!/usr/bin/env python3
"""Independent validation of the outcome-blind S4 suffix preparation."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
CONTROL = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
RECOVERY = P1 / "p1_r6r2_s4_suffix_recovery_v1"
ORDER = AUTHORITY / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
FAILURE = CONTROL / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json"
AUDIT = RECOVERY / "P1_S4_PREFIX_1278_EXACT_REUSE_AUDIT.json"
REGISTRY = RECOVERY / "P1_S4_PREFIX_1278_MANIFEST_REGISTRY.jsonl"
SERVICE = RECOVERY / "P1_S4_SUFFIX_SERVICE_EQUIVALENCE.json"
SUFFIX = RECOVERY / "P1_S4_SUFFIX_18_EXECUTION_ORDER.jsonl"
AUTH = RECOVERY / "P1_S4_SUFFIX_RECOVERY_AUTHORIZATION.json"
T0 = RECOVERY / "P1_S4_SUFFIX_RECOVERY_T0.json"
OUTPUT = RECOVERY / "P1_S4_SUFFIX_RECOVERY_PREPARATION_INDEPENDENT_VALIDATION.json"


def load(path): return json.loads(path.read_text())
def rows(path): return [json.loads(x) for x in path.read_text().splitlines() if x]
def self_hash(value, key): return value[key] == sha256_json({k: v for k, v in value.items() if k != key})
def atomic(path, value):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True); handle.write("\n"); tmp=Path(handle.name)
    tmp.replace(path)


def main():
    if OUTPUT.exists(): raise SystemExit("P1_S4_SUFFIX_PREP_VALIDATION_NOT_FRESH")
    failure, audit, service, auth, t0 = map(load, (FAILURE, AUDIT, SERVICE, AUTH, T0))
    full, suffix, registry = rows(ORDER), rows(SUFFIX), rows(REGISTRY)
    checks = {
        "failure_lock_exact": failure["status"] == "P1_S4_INFRASTRUCTURE_HARD_STOP" and failure["completed_prefix_branches"] == 1278 and self_hash(failure, "failure_sha256"),
        "prefix_audit_exact": audit["status"] == "P1_S4_PREFIX_EXACT_REUSE_PASS_1278_OF_1278" and audit["manifests_exact"] == 1278 and audit["scientific_outcome_fields_read"] == 0 and self_hash(audit, "audit_sha256"),
        "prefix_registry_exact": len(registry) == 1278 and [x["execution_index"] for x in registry] == list(range(1278)) and audit["registry_sha256"] == sha256_file(REGISTRY),
        "prefix_manifest_hashes_current": all(sha256_file(ROOT / x["relative_manifest"]) == x["manifest_sha256"] for x in registry),
        "service_three_three_three_exact": service["status"] == "P1_S4_SUFFIX_SERVICE_EQUIVALENCE_PASS" and service["health_pass_count"] == service["identity_pass_count"] == service["fixed_action_pass_count"] == 3 and service["identity_bytes_exact"] and service["fixed_action_hashes_exact"] and self_hash(service, "report_sha256"),
        "service_identity_action_authority_exact": all(x["identity_sha256"] == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64" for x in service["identity_rows"] + service["fixed_action_rows"]),
        "suffix_exact_18": len(full) == 1296 and suffix == full[1278:] and [x["execution_index"] for x in suffix] == list(range(1278,1296)),
        "authorization_exact": auth["status"] == "P1_S4_SUFFIX_18_EXPLICITLY_AUTHORIZED" and auth["new_suffix_branches"] == 18 and auth["automatic_retry"] is False and self_hash(auth, "authorization_sha256"),
        "t0_exact": t0["status"].endswith("PENDING_INDEPENDENT_VALIDATION") and t0["prefix"] == 1278 and t0["suffix"] == 18 and t0["target"] == 1296 and self_hash(t0, "t0_sha256"),
        "fresh_suffix_output": not (RECOVERY / "suffix_execution").exists() and not (RECOVERY / "P1_S4_SUFFIX_EXECUTION_FAILURE_LOCK.json").exists(),
        "no_simulator_or_formal_outcome": t0["simulator_reset"] == t0["env_step"] == t0["formal_provider_request"] == t0["candidate_execution"] == t0["scientific_outcome_fields_read"] == 0,
        "source_hashes_current": all(sha256_file({"authorization":AUTH,"prefix_audit":AUDIT,"service_equivalence":SERVICE,"suffix_order":SUFFIX}[key]) == digest for key,digest in t0["source_sha256"].items()),
    }
    passed=all(checks.values())
    value={"schema_version":"c3g_p1_s4_suffix_preparation_independent_validation_v1","status":"P1_S4_PREFIX_1278_REUSE_SUFFIX_18_READY" if passed else "P1_S4_SUFFIX_RECOVERY_PREPARATION_REJECTED","checks":checks,"checks_passed":sum(checks.values()),"checks_total":len(checks),"simulator_reset":0,"env_step":0,"formal_provider_request":0,"candidate_execution":0,"scientific_outcome_fields_read":0,"source_sha256":{"failure":sha256_file(FAILURE),"audit":sha256_file(AUDIT),"registry":sha256_file(REGISTRY),"service":sha256_file(SERVICE),"suffix":sha256_file(SUFFIX),"authorization":sha256_file(AUTH),"t0":sha256_file(T0)}}
    value["validation_sha256"]=sha256_json(value); atomic(OUTPUT,value); print(value["status"]); return 0 if passed else 1


if __name__ == "__main__": raise SystemExit(main())
