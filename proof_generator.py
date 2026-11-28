import uuid

ALLOWED_FIELDS = ("case_id", "document_hash", "corda_tx_id", "event_type", "timestamp")
EVENT_TYPES = {"RECORD_REGISTERED", "RECORD_UPDATED", "RECORD_DELETED",
               "CREATE", "UPDATE", "DELETE"}

def generate_proof(event: dict) -> dict:
    missing = [f for f in ALLOWED_FIELDS if f not in event]
    if missing:
        raise ValueError(f"Événement incomplet, champs manquants : {missing}")

    h = event["document_hash"]
    if len(h) != 64 or any(c not in "0123456789abcdefABCDEF" for c in h):
        raise ValueError("Hash SHA-256 invalide")
    if event["event_type"] not in EVENT_TYPES:
        raise ValueError(f"event_type inconnu : {event['event_type']}")

    # Liste blanche stricte : tout autre champ de l'événement est ignoré
    proof = {f: event[f] for f in ALLOWED_FIELDS}
    proof["document_hash"] = h.lower()
    proof["proof_id"] = str(uuid.uuid4())
    return proof


def same_public_proof(left: dict, right: dict) -> bool:
    """Compare les preuves en ignorant les métadonnées préfixées par _."""
    public_left = {k: v for k, v in left.items() if not k.startswith("_")}
    public_right = {k: v for k, v in right.items() if not k.startswith("_")}
    return public_left == public_right
