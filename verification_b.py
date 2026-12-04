"""Lecture et sélection des preuves Hedera pour le Verification Engine."""

import json

import hedera_connector as hc
import sync_manager as sm


class ProofNotFound(LookupError):
    """Aucune preuve publiée ne correspond au dossier demandé."""


def get_proof_row(case_id: str, corda_tx_id: str | None = None) -> dict:
    """Retourne une ligne PUBLISHED, la plus récente si aucun tx id n'est donné."""
    if corda_tx_id:
        row = sm.get_by_tx(corda_tx_id)
        if not row or row["case_id"] != case_id or row["status"] != "PUBLISHED":
            raise ProofNotFound("Preuve publiée introuvable")
        return row

    published = [row for row in sm.get_by_case(case_id) if row["status"] == "PUBLISHED"]
    if not published:
        raise ProofNotFound("Aucune preuve publiée pour ce dossier")
    return published[-1]


def get_corda_hash(case_id: str, corda_tx_id: str | None = None) -> str:
    """Lit le hash de l'événement Corda enregistré dans SQLite."""
    row = get_proof_row(case_id, corda_tx_id)
    event = json.loads(row["event_json"])
    return event["document_hash"].lower()


def get_hedera_hash(case_id: str, corda_tx_id: str | None = None) -> dict:
    """Relit HCS et renvoie le hash, l'identifiant et le timestamp de consensus."""
    row = get_proof_row(case_id, corda_tx_id)
    proof = hc.read_proof(row["hedera_topic"], row["hedera_seq"])
    return {
        "document_hash": proof["document_hash"],
        "proof_id": proof["proof_id"],
        "_consensus_timestamp": proof.get("_consensus_timestamp"),
    }
