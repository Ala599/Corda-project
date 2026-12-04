"""Configuration des tests : aucun accès réseau ni lecture du fichier .env."""

import os
import threading

import dotenv
import pytest

# Le connecteur charge normalement .env au démarrage. En test, les variables
# sont explicites et ce chargeur est neutralisé avant d'importer l'application.
dotenv.load_dotenv = lambda *args, **kwargs: False
os.environ["HEDERA_MOCK"] = "1"

import api
import hedera_connector as hc
import queue_worker as qw
import sync_manager as sm


@pytest.fixture
def sample_event():
    return {
        "case_id": "CASE-TEST-001",
        "document_hash": "a" * 64,
        "corda_tx_id": "TX-TEST-001",
        "event_type": "RECORD_REGISTERED",
        "timestamp": "2026-11-27T12:00:00Z",
    }


@pytest.fixture
def clean_db(tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "DB", str(tmp_path / "sync.db"))
    sm.init_db()
    hc.MOCK = True
    hc._mock_store.clear()
    qw.SIMULATE_OUTAGE["on"] = False
    yield
    qw.SIMULATE_OUTAGE["on"] = False


@pytest.fixture
def api_client(clean_db, monkeypatch):
    # Les tests pilotent le worker à la demande au lieu de démarrer un thread.
    stopped = threading.Event()
    monkeypatch.setattr(api.qw, "start_worker", lambda: stopped)
    from fastapi.testclient import TestClient

    with TestClient(api.app) as client:
        yield client
