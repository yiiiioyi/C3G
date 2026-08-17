from c3g.experiments.f3_d_timeout_recovery import _expected_coordinates, _latency_audit
from c3g.experiments.f3_d_timeout_recovery_validation import _client_infer_identity_precedes_payload


def test_remaining_coordinates_are_unique_51() -> None:
    coordinates = _expected_coordinates()
    assert len(coordinates) == 96
    assert len(set(coordinates)) == 96
    assert coordinates[45] == (2, 7, 0)
    assert len(coordinates[45:]) == 51


def test_missing_latency_is_not_fabricated() -> None:
    rows = [
        {
            "parent_row": 1,
            "candidate_index": 0,
            "request_id": "r0",
            "repeat_index": 0,
            "continuation_decision_index": 0,
            "environment_timestep": 40,
        }
    ]
    audit = _latency_audit(rows)
    assert audit["latency_seconds"]["p50"] is None
    assert audit["payload_size_latency_relationship"] is None
    assert audit["outcome_fields_read_for_grouping"] is False


def test_client_call_order_check_is_scoped_to_infer() -> None:
    source = '''
class Client:
    def infer(
        self,
    ):
        identity = self.identity()
        payload = build_inference_payload(
            identity=identity,
        )

def _array_hash(value):
    identity = client.identity()
'''
    assert _client_infer_identity_precedes_payload(source)
