import queue_worker as qw
import sync_manager as sm


def test_api_accepts_lists_and_reads_proof(api_client, sample_event):
    first = api_client.post("/events", json=sample_event)
    assert first.status_code == 202
    assert first.json()["status"] == "ACCEPTED"

    duplicate = api_client.post("/events", json=sample_event)
    assert duplicate.status_code == 202
    assert duplicate.json()["status"] == "DUPLICATE"

    pending = api_client.get(f"/proofs/{sample_event['case_id']}")
    assert pending.status_code == 200
    assert pending.json()[0]["status"] == "PENDING"

    assert qw.run_once() == 0
    published = sm.get_by_tx(sample_event["corda_tx_id"])
    assert published["status"] == "PUBLISHED"

    onchain = api_client.get(
        f"/proofs/{sample_event['case_id']}/{sample_event['corda_tx_id']}/onchain"
    )
    assert onchain.status_code == 200
    assert onchain.json()["document_hash"] == sample_event["document_hash"]


def test_ui_is_served_by_fastapi(api_client):
    response = api_client.get("/ui")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Preuves Corda–Hedera" in response.text
