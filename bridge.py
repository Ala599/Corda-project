"""Pont de polling entre le webserver Corda et l'API FastAPI locale."""

import logging
import os
import time
from datetime import datetime, timezone
from typing import Any

import requests


CHAMPS_CONTRAT = (
    "case_id",
    "document_hash",
    "corda_tx_id",
    "event_type",
    "timestamp",
)

CORDA_EVENTS_URL = os.getenv(
    "CORDA_EVENTS_URL", "http://localhost:10050/events"
)
MIDDLEWARE_EVENTS_URL = os.getenv(
    "MIDDLEWARE_EVENTS_URL", "http://localhost:8000/events"
)
POLL_INTERVAL_SECONDS = float(os.getenv("BRIDGE_POLL_INTERVAL_SECONDS", "2"))
REQUEST_TIMEOUT_SECONDS = float(os.getenv("BRIDGE_REQUEST_TIMEOUT_SECONDS", "5"))

logging.basicConfig(
    level=os.getenv("BRIDGE_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("bridge")


def _timestamp_reception() -> str:
    """Produit un timestamp UTC ISO-8601 si celui de Corda est inutilisable."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _timestamp_valide(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    # Instant.toString() de Java utilise le suffixe Z ; Python attend parfois
    # l'offset explicite +00:00 pour analyser cette même valeur.
    candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def construire_charge(event: dict[str, Any]) -> dict[str, str]:
    """Garde uniquement le contrat public et remplace un timestamp illisible."""
    if not isinstance(event, dict):
        raise ValueError("Un événement Corda doit être un objet JSON")

    champs_requis = CHAMPS_CONTRAT[:-1]
    manquants = [champ for champ in champs_requis if champ not in event]
    if manquants:
        raise ValueError(f"Événement Corda incomplet : {manquants}")

    timestamp = event.get("timestamp")
    if not _timestamp_valide(timestamp):
        logger.warning(
            "Timestamp Corda absent ou invalide ; utilisation de l'heure de réception"
        )
        timestamp = _timestamp_reception()

    # Liste blanche stricte : artifact_id, document_type, seq et status
    # restent côté Corda et ne sont jamais envoyés au middleware.
    return {
        "case_id": event["case_id"],
        "document_hash": event["document_hash"],
        "corda_tx_id": event["corda_tx_id"],
        "event_type": event["event_type"],
        "timestamp": timestamp,
    }


def poll_once(
    after: int,
    session: requests.Session,
    *,
    corda_url: str = CORDA_EVENTS_URL,
    middleware_url: str = MIDDLEWARE_EVENTS_URL,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> int:
    """Transmet les événements disponibles et renvoie le dernier seq confirmé."""
    response = session.get(corda_url, params={"after": after}, timeout=timeout)
    response.raise_for_status()
    events = response.json()
    if not isinstance(events, list):
        raise ValueError("GET /events de Corda doit renvoyer un tableau JSON")

    cursor = after
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Un élément de GET /events n'est pas un objet JSON")
        seq = event.get("seq")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq <= cursor:
            raise ValueError("Événement Corda sans seq entier croissant")

        payload = construire_charge(event)
        sent = session.post(middleware_url, json=payload, timeout=timeout)
        sent.raise_for_status()
        # Une réponse HTTP réussie inclut ACCEPTED et DUPLICATE (202).
        cursor = seq
        logger.info("Événement transmis (seq=%s)", seq)

    return cursor


def main() -> None:
    if POLL_INTERVAL_SECONDS <= 0 or REQUEST_TIMEOUT_SECONDS <= 0:
        raise ValueError("L'intervalle et le timeout doivent être positifs")

    cursor = 0
    session = requests.Session()
    logger.info("Pont actif : %s -> %s", CORDA_EVENTS_URL, MIDDLEWARE_EVENTS_URL)
    while True:
        try:
            cursor = poll_once(cursor, session)
        except (requests.RequestException, ValueError) as exc:
            # Une erreur garde le curseur précédent ; le prochain tour réessaie.
            logger.warning("Polling/transmission échoué, nouvel essai : %s", exc)
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
