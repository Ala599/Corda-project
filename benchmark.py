"""Benchmark de délai entre réception API et confirmation Hedera."""

import argparse
import csv
import hashlib
import os
import sqlite3
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests


API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
COUNT = int(os.getenv("BENCHMARK_COUNT", "30"))
POLL_INTERVAL_SECONDS = float(os.getenv("BENCHMARK_POLL_INTERVAL_SECONDS", "0.5"))
TIMEOUT_SECONDS = float(os.getenv("BENCHMARK_TIMEOUT_SECONDS", "300"))
CSV_PATH = os.getenv("BENCHMARK_CSV")  # surcharge facultative ; sinon un nom par mode


def parse_timestamp(value: str) -> datetime:
    """Lit un timestamp ISO-8601 et assure qu'il est exprimé en UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def delay_seconds(created_at: str, published_at: str) -> float:
    return (parse_timestamp(published_at) - parse_timestamp(created_at)).total_seconds()


def summarize(delays: list[float]) -> dict[str, float]:
    if not delays:
        raise ValueError("Aucun délai à résumer")
    return {
        "mean": statistics.fmean(delays),
        "std_dev": statistics.pstdev(delays),
        "min": min(delays),
        "max": max(delays),
    }


def _warn_pending_or_failed(db_path: str | None = None) -> None:
    """Signale les événements en attente ou échoués dans la base locale."""
    db_path = db_path or os.getenv("SYNC_DB", "sync.db")
    if db_path == ":memory:" or not Path(db_path).is_file():
        print(
            f"AVERTISSEMENT : base SQLite inaccessible ({db_path}); "
            "états PENDING/FAILED non vérifiés.",
            file=sys.stderr,
        )
        return

    try:
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True) as connection:
            counts = dict(connection.execute(
                "SELECT status, COUNT(*) FROM sync "
                "WHERE status IN ('PENDING', 'FAILED') GROUP BY status"
            ).fetchall())
    except sqlite3.Error as error:
        print(
            f"AVERTISSEMENT : impossible de vérifier la file SQLite ({error}).",
            file=sys.stderr,
        )
        return

    pending = counts.get("PENDING", 0)
    failed = counts.get("FAILED", 0)
    if pending or failed:
        print(
            f"AVERTISSEMENT : file existante — PENDING={pending}, FAILED={failed}.",
            file=sys.stderr,
        )


def _prepare_benchmark(session: requests.Session) -> None:
    """Désactive la panne de démonstration et inspecte la file locale."""
    response = session.post(
        f"{API_BASE_URL}/admin/outage/off", json={}, timeout=10
    )
    response.raise_for_status()
    state = response.json()
    if not isinstance(state, dict) or state.get("outage") is not False:
        raise RuntimeError("Impossible de confirmer l'arrêt de la panne Hedera")
    _warn_pending_or_failed()


def _new_event(run_id: str, index: int) -> dict[str, str]:
    synthetic_value = f"hedera-benchmark-{run_id}-{index}"
    return {
        "case_id": f"CASE-BENCH-{run_id}-{index:02d}",
        "document_hash": hashlib.sha256(synthetic_value.encode("utf-8")).hexdigest(),
        "corda_tx_id": f"BENCH-{run_id}-{index:02d}",
        "event_type": "RECORD_REGISTERED",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def _wait_for_result(
    session: requests.Session, case_id: str, corda_tx_id: str
) -> dict:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        response = session.get(f"{API_BASE_URL}/proofs/{case_id}", timeout=10)
        if response.status_code == 404:
            time.sleep(POLL_INTERVAL_SECONDS)
            continue
        response.raise_for_status()
        row = next((r for r in response.json() if r["corda_tx_id"] == corda_tx_id), None)
        if row is None or row["status"] == "PENDING":
            time.sleep(POLL_INTERVAL_SECONDS)
            continue
        if row["status"] == "FAILED":
            raise RuntimeError(f"Publication échouée pour {corda_tx_id} : {row['last_error']}")
        if row["status"] == "PUBLISHED":
            return row
        time.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError(f"Délai dépassé en attendant {corda_tx_id}")


def write_csv(results: list[dict], path: str | None = None) -> None:
    if path is None:
        path = CSV_PATH or "benchmark_sequential.csv"
    columns = (
        "case_id",
        "corda_tx_id",
        "status",
        "created_at",
        "published_at",
        "delay_seconds",
        "proof_id",
        "hedera_topic",
        "hedera_seq",
    )
    with open(path, "w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        writer.writerows(results)


def run_benchmark(count: int = COUNT, mode: str = "sequential") -> list[dict]:
    if count <= 0:
        raise ValueError("Le nombre d'événements doit être positif")
    if mode not in {"sequential", "burst"}:
        raise ValueError("Le mode doit être 'sequential' ou 'burst'")
    run_id = uuid.uuid4().hex[:8].upper()
    events = [_new_event(run_id, index) for index in range(1, count + 1)]
    started = time.perf_counter()

    with requests.Session() as session:
        results = []
        if mode == "sequential":
            for event in events:
                response = session.post(
                    f"{API_BASE_URL}/events", json=event, timeout=10
                )
                response.raise_for_status()
                row = _wait_for_result(session, event["case_id"], event["corda_tx_id"])
                results.append(_result_row(event, row))
        else:
            # Burst : soumettre tous les événements avant d'attendre les reçus.
            for event in events:
                response = session.post(
                    f"{API_BASE_URL}/events", json=event, timeout=10
                )
                response.raise_for_status()
            for event in events:
                row = _wait_for_result(session, event["case_id"], event["corda_tx_id"])
                results.append(_result_row(event, row))

    total_seconds = time.perf_counter() - started
    csv_path = CSV_PATH or f"benchmark_{mode}.csv"
    write_csv(results, path=csv_path)
    stats = summarize([result["delay_seconds"] for result in results])
    print(f"Mode              : {mode}")
    print(f"Événements publiés : {len(results)}")
    print(f"Délai moyen       : {stats['mean']:.3f} s")
    print(f"Écart-type        : {stats['std_dev']:.3f} s")
    print(f"Minimum           : {stats['min']:.3f} s")
    print(f"Maximum           : {stats['max']:.3f} s")
    if mode == "burst":
        throughput = len(results) / total_seconds if total_seconds > 0 else 0.0
        print(f"Temps total       : {total_seconds:.3f} s")
        print(f"Débit             : {throughput:.3f} événements/s")
    print(f"CSV               : {csv_path}")
    return results


def _result_row(event: dict, row: dict) -> dict:
    return {
        "case_id": event["case_id"],
        "corda_tx_id": event["corda_tx_id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "published_at": row["published_at"],
        "delay_seconds": delay_seconds(row["created_at"], row["published_at"]),
        "proof_id": row["proof_id"],
        "hedera_topic": row["hedera_topic"],
        "hedera_seq": row["hedera_seq"],
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Mesure les délais de publication Hedera")
    parser.add_argument(
        "--mode",
        choices=("sequential", "burst"),
        default="sequential",
        help="séquentiel (latence par événement) ou burst (envoi groupé)",
    )
    args = parser.parse_args(argv)

    # Le script ne lance aucune mesure si l'API ou le préflight est indisponible.
    try:
        with requests.Session() as session:
            _prepare_benchmark(session)
        run_benchmark(mode=args.mode)
    except requests.RequestException as error:
        parser.error(
            f"API injoignable ou endpoint indisponible à {API_BASE_URL}. "
            "Démarrez l'API dans un autre terminal, par exemple avec "
            "'HEDERA_MOCK=1 uvicorn api:app --host 0.0.0.0 --port 8000'. "
            f"Détail : {error}"
        )


if __name__ == "__main__":
    main()
