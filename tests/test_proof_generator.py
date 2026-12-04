import pytest

from proof_generator import ALLOWED_FIELDS, generate_proof


def test_valid_proof_has_only_allowlisted_fields(sample_event):
    event = {
        **sample_event,
        "artifact_id": "PRIVATE-EXTRA",
        "document_type": "PRIVATE-EXTRA",
        "status": "REGISTERED",
        "seq": 17,
    }

    proof = generate_proof(event)

    assert set(proof) == set(ALLOWED_FIELDS) | {"proof_id"}
    assert proof["document_hash"] == "a" * 64
    assert proof["proof_id"]


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda event: event.pop("timestamp"), "incomplet"),
        (lambda event: event.update(document_hash="g" * 64), "Hash SHA-256"),
        (lambda event: event.update(event_type="UNKNOWN"), "event_type inconnu"),
    ],
)
def test_invalid_events_are_rejected(sample_event, change, message):
    event = dict(sample_event)
    change(event)

    with pytest.raises(ValueError, match=message):
        generate_proof(event)
