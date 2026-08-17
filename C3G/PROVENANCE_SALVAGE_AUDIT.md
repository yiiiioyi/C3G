# P1-T6 Bounded Lineage Salvage Audit

Date: 2026-07-13

Result: `NO_RECOVERABLE_LINEAGE`

## Scope

The audit was deliberately bounded to two known artifact families:

1. clean legacy candidate cache and its original collector logs/configuration;
2. protocol v2.9 repaired snapshots and their tier-3 regression manifests.

No cache was copied, no sibling repository was modified, timestamps were not used
as lineage proof, and no clean/v2.9 cross-lineage merge was attempted.

## Mandatory-field result

| Lineage family | Proven | Non-proven mandatory fields | Result |
|---|---:|---|---|
| clean legacy candidate | 13/19 | checkpoint revision, normalization ID, action-space identity, original parent-state ID, snapshot hash, executed-action hash | `NO_RECOVERABLE_LINEAGE` |
| v2.9 repaired snapshot | 8/19 | checkpoint revision/hash, pre/postprocessor hashes, normalization ID, action space, chunk size, execution prefix, collector commit, environment versions, collector config hash | `NO_RECOVERABLE_LINEAGE` |

Evidence statuses are limited to `PROVEN`, `MISSING`, `CONFLICTING`, and
`INFERRED_ONLY`. Any mandatory status other than `PROVEN` rejects the lineage.

## Evidence artifacts

Generated under the ignored directory `outputs/lineage_salvage/`:

- `lineage_field_evidence.csv`
- `lineage_summary.csv`
- `lineage_salvage_result.json`
- `PROVENANCE_SALVAGE_AUDIT.md`

Hashes:

```text
lineage_field_evidence.csv = 58992ed0e88cc3a042d9a39f04eeba0ea43ede3eb5caaf883153d68d5d738337
lineage_summary.csv        = 48ecc4fb8ebe268577c248f26b536f5494697de65db72f3fce6b36490b3ddbf2
```

## Disposition

Legacy salvage is closed. The project must not search additional legacy caches or
relax mandatory provenance. Work moves to P1-T7 Fresh Lineage Collection
Infrastructure using only mock fixtures until a user-managed external frozen-policy
service can produce a strict real bundle.
