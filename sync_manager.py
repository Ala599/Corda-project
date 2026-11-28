import sqlite3, os
from datetime import datetime, timezone

DB = os.getenv("SYNC_DB", "sync.db")

def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with _conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS sync (
            corda_tx_id TEXT PRIMARY KEY,
            proof_id TEXT, case_id TEXT, event_json TEXT,
            hedera_topic TEXT, hedera_seq INTEGER, hedera_tx TEXT,
            status TEXT NOT NULL DEFAULT 'PENDING',
            attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT, created_at TEXT, published_at TEXT
        )""")

def add_event(event_json: str, corda_tx_id: str, case_id: str) -> bool:
    """Insère l'événement en PENDING. Retourne False si c'est un doublon."""
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO sync (corda_tx_id, case_id, event_json, status, created_at) "
                "VALUES (?,?,?,'PENDING',?)",
                (corda_tx_id, case_id, event_json, datetime.now(timezone.utc).isoformat()),
            )
        return True
    except sqlite3.IntegrityError:
        return False

def get_pending(max_attempts: int):
    with _conn() as c:
        return c.execute(
            "SELECT * FROM sync WHERE status='PENDING' AND attempts < ? ORDER BY created_at",
            (max_attempts,),
        ).fetchall()

def mark_published(corda_tx_id, proof_id, topic, seq, tx):
    with _conn() as c:
        c.execute(
            "UPDATE sync SET status='PUBLISHED', proof_id=?, hedera_topic=?, hedera_seq=?, "
            "hedera_tx=?, published_at=?, last_error=NULL WHERE corda_tx_id=?",
            (proof_id, topic, seq, tx, datetime.now(timezone.utc).isoformat(), corda_tx_id),
        )

def mark_failed_attempt(corda_tx_id, error, max_attempts):
    with _conn() as c:
        c.execute(
            "UPDATE sync SET attempts = attempts + 1, last_error=?, "
            "status = CASE WHEN attempts + 1 >= ? THEN 'FAILED' ELSE 'PENDING' END "
            "WHERE corda_tx_id=?",
            (error, max_attempts, corda_tx_id),
        )

def mark_failed_permanently(corda_tx_id, error):
    """Marque immédiatement FAILED une donnée qui ne peut pas être publiée."""
    with _conn() as c:
        c.execute(
            "UPDATE sync SET attempts = attempts + 1, last_error=?, status='FAILED' "
            "WHERE corda_tx_id=?",
            (error, corda_tx_id),
        )

def retry_failed():
    """Relance manuelle : remet les FAILED en PENDING."""
    with _conn() as c:
        c.execute("UPDATE sync SET status='PENDING', attempts=0 WHERE status='FAILED'")

def get_by_case(case_id: str):
    with _conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM sync WHERE case_id=? ORDER BY created_at", (case_id,))]

def get_by_tx(corda_tx_id: str):
    with _conn() as c:
        r = c.execute("SELECT * FROM sync WHERE corda_tx_id=?", (corda_tx_id,)).fetchone()
        return dict(r) if r else None
