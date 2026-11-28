import hashlib
import os
import uuid
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from pseudonymize import canonical, pseudonymize

CORDA_GATEWAY = os.environ.get("CORDA_GATEWAY", "http://localhost:10050")
STORAGE = Path("storage")

app = FastAPI(title="Medical records API (Part A)")


class NewRecord(BaseModel):
    document: dict
    document_type: str = "lab_report"


@app.get("/health")
def health():
    try:
        gateway = requests.get(f"{CORDA_GATEWAY}/health", timeout=5).json()
    except (requests.RequestException, ValueError):
        gateway = "unreachable"
    return {"api": "ok", "corda_gateway": gateway}


@app.post("/cases", status_code=201)
def create_case(body: NewRecord):
    # 1) Pseudonymise and compute the hash
    try:
        case_id, clean = pseudonymize(body.document)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    data = canonical(clean)
    document_hash = hashlib.sha256(data).hexdigest()

    # 2) Store the pseudonymised file off-chain
    artifact_id = "ART-" + uuid.uuid4().hex[:8]
    folder = STORAGE / case_id
    folder.mkdir(parents=True, exist_ok=True)
    file_path = folder / f"{artifact_id}.json"
    file_path.write_bytes(data)

    # 3) Register on Corda through the gateway
    payload = {
        "case_id": case_id,
        "artifact_id": artifact_id,
        "document_hash": document_hash,
        "document_type": body.document_type,
        "off_chain_ref": str(file_path),
    }
    try:
        resp = requests.post(f"{CORDA_GATEWAY}/records", json=payload, timeout=60)
    except requests.RequestException:
        file_path.unlink(missing_ok=True)  # no orphan file if Corda was not reached
        raise HTTPException(status_code=502, detail="Corda gateway unreachable")

    if resp.status_code != 200:
        file_path.unlink(missing_ok=True)
        try:
            detail = resp.json().get("error", "Corda refused the record")
        except ValueError:
            detail = "Corda refused the record"
        raise HTTPException(status_code=422, detail=detail)

    return {
        "case_id": case_id,
        "artifact_id": artifact_id,
        "document_hash": document_hash,
        "corda_tx_id": resp.json()["corda_tx_id"],
        "off_chain_ref": str(file_path),
    }


@app.get("/cases/{case_id}/history")
def history(case_id: str):
    try:
        resp = requests.get(f"{CORDA_GATEWAY}/events", params={"after": 0}, timeout=10)
        resp.raise_for_status()
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="Corda gateway unreachable")
    events = [e for e in resp.json() if e["case_id"] == case_id]
    if not events:
        raise HTTPException(status_code=404, detail="Unknown case")
    return {"case_id": case_id, "events": events}


import json
import re

SAFE_ID = re.compile(r"^[A-Za-z0-9-]+$")


@app.get("/cases/{case_id}/artifacts/{artifact_id}")
def get_artifact(case_id: str, artifact_id: str):
    # Strict identifiers: no path traversal such as ../
    if not SAFE_ID.match(case_id) or not SAFE_ID.match(artifact_id):
        raise HTTPException(status_code=400, detail="Invalid identifier")
    path = STORAGE / case_id / f"{artifact_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file missing")
    data = path.read_bytes()
    return {
        "case_id": case_id,
        "artifact_id": artifact_id,
        "recomputed_hash": hashlib.sha256(data).hexdigest(),
        "content": json.loads(data),
    }


import json
import re

SAFE_ID = re.compile(r"^[A-Za-z0-9-]+$")


@app.get("/cases/{case_id}/artifacts/{artifact_id}")
def get_artifact(case_id: str, artifact_id: str):
    # Strict identifiers: no path traversal such as ../
    if not SAFE_ID.match(case_id) or not SAFE_ID.match(artifact_id):
        raise HTTPException(status_code=400, detail="Invalid identifier")
    path = STORAGE / case_id / f"{artifact_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file missing")
    data = path.read_bytes()
    return {
        "case_id": case_id,
        "artifact_id": artifact_id,
        "recomputed_hash": hashlib.sha256(data).hexdigest(),
        "content": json.loads(data),
    }
