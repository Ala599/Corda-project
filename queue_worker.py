import json, time, threading, os
import sync_manager as sm
from proof_generator import generate_proof
import hedera_connector as hc

MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "6"))
BASE_DELAY = float(os.getenv("BASE_DELAY", "2"))   # 2s, 4s, 8s...

# Interrupteur de démo : simule l'indisponibilité de Hedera
SIMULATE_OUTAGE = {"on": False}

def process_one(row) -> bool | None:
    """Retourne True si publié, False si réessayable, None si invalide."""
    try:
        event = json.loads(row["event_json"])
        proof = generate_proof(event)
        if SIMULATE_OUTAGE["on"]:
            raise hc.HederaUnavailable("Indisponibilité simulée (démo)")
        res = hc.publish_proof(proof)
        sm.mark_published(row["corda_tx_id"], proof["proof_id"],
                          res["topic_id"], res["sequence_number"], res["transaction_id"])
        return True
    except ValueError as e:
        sm.mark_failed_permanently(row["corda_tx_id"], str(e))
        return None
    except hc.HederaUnavailable as e:
        sm.mark_failed_attempt(row["corda_tx_id"], str(e), MAX_ATTEMPTS)
        return False

def run_once():
    """Traite tous les PENDING une fois. Retourne le nombre d'échecs."""
    failures = 0
    for row in sm.get_pending(MAX_ATTEMPTS):
        # Seuls les échecs Hedera réessayables déclenchent le backoff global.
        if process_one(row) is False:
            failures += 1
    return failures

def worker_loop(stop: threading.Event):
    delay = BASE_DELAY
    while not stop.is_set():
        failures = run_once()
        if failures:
            delay = min(delay * 2, 60)       # backoff exponentiel plafonné à 60 s
        else:
            delay = BASE_DELAY
        stop.wait(delay)

def start_worker():
    stop = threading.Event()
    t = threading.Thread(target=worker_loop, args=(stop,), daemon=True)
    t.start()
    return stop
