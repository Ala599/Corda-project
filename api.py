import json
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import sync_manager as sm
import queue_worker as qw
import hedera_connector as hc
from proof_generator import generate_proof, same_public_proof
import verification_b as vb


@asynccontextmanager
async def lifespan(app: FastAPI):
    sm.init_db()
    stop = qw.start_worker()      # worker de reprise en tâche de fond
    yield
    stop.set()


app = FastAPI(title="Middleware Corda-Hedera (partie B)", lifespan=lifespan)
UI_FILE = Path(__file__).with_name("ui.html")


@app.get("/ui", include_in_schema=False)
def demo_ui():
    return FileResponse(UI_FILE, media_type="text/html")


class Event(BaseModel):
    """Contrat d'échange avec le Event Listener de A."""
    case_id: str
    document_hash: str = Field(min_length=64, max_length=64)
    corda_tx_id: str
    event_type: str
    timestamp: str


@app.post("/events", status_code=202)
def receive_event(event: Event):
    created = sm.add_event(event.model_dump_json(), event.corda_tx_id, event.case_id)
    if not created:
        return {"status": "DUPLICATE", "corda_tx_id": event.corda_tx_id}
    return {"status": "ACCEPTED", "corda_tx_id": event.corda_tx_id}


@app.get("/proofs/{case_id}")
def get_proofs(case_id: str):
    rows = sm.get_by_case(case_id)
    if not rows:
        raise HTTPException(404, "Aucune preuve pour ce dossier")
    return [
        {k: r[k] for k in ("corda_tx_id", "proof_id", "status", "attempts",
                           "hedera_topic", "hedera_seq", "hedera_tx",
                           "created_at", "published_at", "last_error")}
        for r in rows
    ]


@app.get("/proofs/{case_id}/{corda_tx_id}/onchain")
def get_onchain_proof(case_id: str, corda_tx_id: str):
    """Relit la preuve directement sur Hedera (Mirror Node)."""
    row = sm.get_by_tx(corda_tx_id)
    if not row or row["case_id"] != case_id or row["status"] != "PUBLISHED":
        raise HTTPException(404, "Preuve non publiée ou introuvable")
    try:
        proof = hc.read_proof(row["hedera_topic"], row["hedera_seq"])
    except hc.HederaUnavailable as e:
        raise HTTPException(503, f"Hedera indisponible : {e}")

    # Compare avec l'événement conservé localement ; les métadonnées Mirror Node
    # (clés commençant par _) ne font pas partie du message HCS.
    expected = generate_proof(json.loads(row["event_json"]))
    expected["proof_id"] = row["proof_id"]
    if not same_public_proof(proof, expected):
        raise HTTPException(409, "Preuve Hedera altérée ou incohérente")
    return proof


@app.get("/verify/{case_id}")
def verify_case(
    case_id: str,
    corda_tx_id: str | None = None,
    offchain_hash: str | None = None,
):
    """Compare le hash Corda et Hedera, avec un hash fichier facultatif."""
    if offchain_hash is not None and (
        len(offchain_hash) != 64
        or any(c not in "0123456789abcdefABCDEF" for c in offchain_hash)
    ):
        raise HTTPException(422, "Hash hors chaîne invalide")

    try:
        row = vb.get_proof_row(case_id, corda_tx_id)
        corda_hash = json.loads(row["event_json"])["document_hash"].lower()
        onchain = vb.get_hedera_hash(case_id, row["corda_tx_id"])
    except vb.ProofNotFound as e:
        raise HTTPException(404, str(e))
    except hc.HederaUnavailable as e:
        raise HTTPException(503, f"Hedera indisponible : {e}")

    hedera_hash = onchain["document_hash"].lower()
    normalized_offchain = offchain_hash.lower() if offchain_hash is not None else None

    if corda_hash != hedera_hash:
        status = "INCOHERENT"
    elif normalized_offchain is not None and normalized_offchain != corda_hash:
        status = "MODIFIED"
    else:
        status = "VALID"

    return {
        "case_id": case_id,
        "corda_tx_id": row["corda_tx_id"],
        "status": status,
        "hash_corda": corda_hash,
        "hash_hedera": hedera_hash,
        "hash_offchain": normalized_offchain,
        "offchain_checked": normalized_offchain is not None,
        "proof_id": onchain["proof_id"],
        "_consensus_timestamp": onchain["_consensus_timestamp"],
    }


@app.post("/admin/outage/{state}")
def outage(state: str):
    """Interrupteur de démo : simule la panne de Hedera (on/off)."""
    qw.SIMULATE_OUTAGE["on"] = (state == "on")
    return {"outage": qw.SIMULATE_OUTAGE["on"]}


@app.post("/admin/retry-failed")
def retry_failed():
    sm.retry_failed()
    return {"status": "FAILED remis en PENDING"}
