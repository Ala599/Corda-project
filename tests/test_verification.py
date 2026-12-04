import hedera_connector as hc
import queue_worker as qw
import sync_manager as sm
import verification_b as vb
from proof_generator import same_public_proof


def test_get_hedera_hash_returns_only_requested_fields(clean_db, sample_event):
    sm.add_event(__import__("json").dumps(sample_event), sample_event["corda_tx_id"], sample_event["case_id"])
    assert qw.run_once() == 0

    result = vb.get_hedera_hash(sample_event["case_id"], sample_event["corda_tx_id"])

    assert set(result) == {"document_hash", "proof_id", "_consensus_timestamp"}
    assert result["document_hash"] == sample_event["document_hash"]
    assert result["proof_id"] == sm.get_by_tx(sample_event["corda_tx_id"])["proof_id"]
    assert result["_consensus_timestamp"] is None  # le mock n'émet pas de consensus time


def test_proof_comparison_ignores_private_metadata():
    assert same_public_proof(
        {"document_hash": "abc", "_consensus_timestamp": "2030-01-01T00:00:00Z"},
        {"document_hash": "abc"},
    )


def test_verify_route_reports_valid_modified_and_incoherent(api_client, sample_event):
    valid = dict(sample_event)
    assert api_client.post("/events", json=valid).status_code == 202
    assert qw.run_once() == 0
    valid_result = api_client.get(
        f"/verify/{valid['case_id']}", params={"offchain_hash": valid["document_hash"]}
    )
    assert valid_result.status_code == 200
    assert valid_result.json()["status"] == "VALID"

    modified = {**sample_event, "case_id": "CASE-MODIFIED", "corda_tx_id": "TX-MODIFIED"}
    assert api_client.post("/events", json=modified).status_code == 202
    assert qw.run_once() == 0
    modified_result = api_client.get(
        f"/verify/{modified['case_id']}", params={"offchain_hash": "b" * 64}
    )
    assert modified_result.status_code == 200
    assert modified_result.json()["status"] == "MODIFIED"

    incoherent = {**sample_event, "case_id": "CASE-INCOHERENT", "corda_tx_id": "TX-INCOHERENT"}
    assert api_client.post("/events", json=incoherent).status_code == 202
    assert qw.run_once() == 0
    row = sm.get_by_tx(incoherent["corda_tx_id"])
    hc._mock_store[(row["hedera_topic"], row["hedera_seq"])]["document_hash"] = "c" * 64
    incoherent_result = api_client.get(
        f"/verify/{incoherent['case_id']}", params={"offchain_hash": incoherent["document_hash"]}
    )
    assert incoherent_result.status_code == 200
    assert incoherent_result.json()["status"] == "INCOHERENT"


def test_verify_route_can_be_called_without_file_hash(api_client, sample_event):
    assert api_client.post("/events", json=sample_event).status_code == 202
    assert qw.run_once() == 0

    response = api_client.get(f"/verify/{sample_event['case_id']}")

    assert response.status_code == 200
    assert response.json()["status"] == "VALID"
    assert response.json()["offchain_checked"] is False


def test_verify_route_rejects_invalid_file_hash(api_client):
    response = api_client.get("/verify/CASE-TEST", params={"offchain_hash": "bad"})
    assert response.status_code == 422
