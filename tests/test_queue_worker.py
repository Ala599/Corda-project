import json

import hedera_connector as hc
import queue_worker as qw
import sync_manager as sm


def test_hedera_unavailable_then_recovery(clean_db, sample_event):
    sm.add_event(json.dumps(sample_event), sample_event["corda_tx_id"], sample_event["case_id"])
    qw.SIMULATE_OUTAGE["on"] = True

    assert qw.run_once() == 1
    row = sm.get_by_tx(sample_event["corda_tx_id"])
    assert row["status"] == "PENDING"
    assert row["attempts"] == 1

    qw.SIMULATE_OUTAGE["on"] = False
    assert qw.run_once() == 0
    row = sm.get_by_tx(sample_event["corda_tx_id"])
    assert row["status"] == "PUBLISHED"
    assert row["attempts"] == 1


def test_duplicate_transaction_is_rejected(clean_db, sample_event):
    encoded = json.dumps(sample_event)

    assert sm.add_event(encoded, sample_event["corda_tx_id"], sample_event["case_id"])
    assert not sm.add_event(encoded, sample_event["corda_tx_id"], sample_event["case_id"])


def test_value_error_goes_directly_to_failed(clean_db, sample_event):
    sample_event["event_type"] = "UNKNOWN"
    sm.add_event(json.dumps(sample_event), sample_event["corda_tx_id"], sample_event["case_id"])
    qw.SIMULATE_OUTAGE["on"] = True

    # La validation passe avant la panne simulée et ne déclenche pas le backoff.
    assert qw.run_once() == 0
    row = sm.get_by_tx(sample_event["corda_tx_id"])
    assert row["status"] == "FAILED"
    assert row["attempts"] == 1
    assert "event_type inconnu" in row["last_error"]


def test_altered_onchain_proof_is_detected_on_read(api_client, sample_event):
    accepted = api_client.post("/events", json=sample_event)
    assert accepted.status_code == 202
    assert qw.run_once() == 0

    row = sm.get_by_tx(sample_event["corda_tx_id"])
    hc._mock_store[(row["hedera_topic"], row["hedera_seq"])]["document_hash"] = "b" * 64

    response = api_client.get(
        f"/proofs/{sample_event['case_id']}/{sample_event['corda_tx_id']}/onchain"
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Preuve Hedera altérée ou incohérente"
