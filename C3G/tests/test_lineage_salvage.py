from c3g.data.lineage_salvage import (
    EvidenceStatus,
    FieldEvidence,
    MANDATORY_FIELDS,
    canonical_lineage_id,
    evaluate_lineage,
)


def _records(status=EvidenceStatus.PROVEN):
    return [
        FieldEvidence(
            lineage_name="fixture",
            field_name=field,
            status=status,
            evidence_path=f"/{field}.json",
            evidence_hash="a" * 64,
            evidence_excerpt_or_key=field,
            value=f"value:{field}",
        )
        for field in MANDATORY_FIELDS
    ]


def test_all_mandatory_fields_proven_recovers_lineage():
    result = evaluate_lineage(_records())
    assert result["result"] == "RECOVERED_VALID_LINEAGE"
    assert len(result["lineage_id"]) == 64


def test_any_missing_field_rejects_lineage():
    records = _records()
    records[0] = FieldEvidence(
        lineage_name="fixture",
        field_name=records[0].field_name,
        status=EvidenceStatus.MISSING,
    )
    result = evaluate_lineage(records)
    assert result["result"] == "NO_RECOVERABLE_LINEAGE"
    assert records[0].field_name in result["non_proven_fields"]


def test_inferred_only_and_conflicting_are_not_proven():
    for status in (EvidenceStatus.INFERRED_ONLY, EvidenceStatus.CONFLICTING):
        records = _records()
        records[-1] = FieldEvidence(
            lineage_name="fixture",
            field_name=records[-1].field_name,
            status=status,
        )
        assert evaluate_lineage(records)["result"] == "NO_RECOVERABLE_LINEAGE"


def test_lineage_id_is_stable_canonical_json():
    records = _records()
    assert canonical_lineage_id(records) == canonical_lineage_id(list(reversed(records)))


def test_nonmandatory_field_does_not_affect_gate():
    records = _records() + [
        FieldEvidence(
            lineage_name="fixture",
            field_name="timestamp",
            status=EvidenceStatus.MISSING,
            mandatory=False,
        )
    ]
    assert evaluate_lineage(records)["result"] == "RECOVERED_VALID_LINEAGE"
