import hashlib
import json

import requests
from fastapi.testclient import TestClient

import api as api_module
import pseudonymize as pseudonymize_module
from pseudonymize import canonical, pseudonymize


client = TestClient(api_module.app)


def sample(national_id="12345678"):
    return {
        "national_id": national_id,
        "name": "Test",
        "first_name": "Fictif",
        "last_name": "Patient",
        "phone": "00000000",
        "email": "fiction@example.invalid",
        "address": "Rue fictive",
        "date_of_birth": "1990-01-01",
        "diagnosis": "fictitious",
    }


def test_pseudonymization_is_deterministic():
    case_a, _ = pseudonymize(sample("12345678"))
    case_b, _ = pseudonymize(sample("12345678"))
    assert case_a == case_b


def test_different_key_produces_different_case_id(monkeypatch):
    case_a, _ = pseudonymize(sample("12345678"))
    monkeypatch.setattr(pseudonymize_module, "SECRET", b"another-fictitious-secret")
    case_b, _ = pseudonymize_module.pseudonymize(sample("12345678"))
    assert case_a != case_b


def test_no_identifiers_in_stored_file_or_response(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"corda_tx_id": "ABCD"}

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: Response())
    response = client.post("/cases", json={"document": sample(), "document_type": "lab_report"})
    assert response.status_code == 201
    body = response.json()
    data = json.loads((api_module.STORAGE / body["case_id"] / f"{body['artifact_id']}.json").read_text())
    for field in ("name", "first_name", "last_name", "national_id", "phone", "email", "address", "date_of_birth"):
        assert field not in data
        assert field not in body


def test_hash_matches_file_and_changes_after_modification(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"corda_tx_id": "EF01"}

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: Response())
    response = client.post("/cases", json={"document": sample(), "document_type": "lab_report"})
    body = response.json()
    path = api_module.STORAGE / body["case_id"] / f"{body['artifact_id']}.json"
    stored = path.read_bytes()
    assert body["document_hash"] == hashlib.sha256(stored).hexdigest()
    assert hashlib.sha256(stored).hexdigest() != hashlib.sha256(stored[:-1] + b"X").hexdigest()


def test_create_case_success(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"corda_tx_id": "1234ABCD"}

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: Response())
    response = client.post("/cases", json={"document": sample(), "document_type": "lab_report"})
    assert response.status_code == 201


def test_create_case_missing_national_id(monkeypatch):
    response = client.post("/cases", json={"document": {"name": "Fictif"}, "document_type": "lab_report"})
    assert response.status_code == 400


def test_create_case_gateway_failure_removes_file(monkeypatch):
    def unreachable(*args, **kwargs):
        raise requests.ConnectionError("gateway unavailable")

    monkeypatch.setattr(requests, "post", unreachable)
    before = set(api_module.STORAGE.rglob("*"))
    response = client.post("/cases", json={"document": sample("87654321"), "document_type": "lab_report"})
    assert response.status_code == 502
    assert set(api_module.STORAGE.rglob("*")) == before


def test_create_case_contract_refusal(monkeypatch):
    class Response:
        status_code = 400
        def json(self):
            return {"error": "Document hash must be 64 hexadecimal characters (SHA-256)"}

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: Response())
    response = client.post("/cases", json={"document": sample(), "document_type": "lab_report"})
    assert response.status_code == 422
    assert "Document hash" in response.json()["detail"]


def test_get_artifact_success(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"corda_tx_id": "CAFEBABE"}

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: Response())
    created = client.post("/cases", json={"document": sample("11111111"), "document_type": "lab_report"})
    body = created.json()
    response = client.get(f"/cases/{body['case_id']}/artifacts/{body['artifact_id']}")
    assert response.status_code == 200
    assert response.json()["case_id"] == body["case_id"]


def test_get_artifact_missing():
    response = client.get("/cases/CASE-000000000000/artifacts/ART-missing")
    assert response.status_code == 404


def test_get_artifact_invalid_identifier():
    response = client.get("/cases/CASE-test/artifacts/..%2fsecret")
    assert response.status_code == 400
