"""Append-only document versions, separate from numeric macro vintages."""
import json
import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.storage.connection import transaction
from app.schemas.evidence import DocumentAttention


def migrate(db: sqlite3.Connection) -> None:
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=15").fetchone():
        return
    db.execute("CREATE TABLE IF NOT EXISTS official_document_versions (source TEXT NOT NULL, document_id TEXT NOT NULL, "
               "version_hash TEXT NOT NULL, first_observed_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL, "
               "PRIMARY KEY(source,document_id,version_hash))")
    db.execute("INSERT OR IGNORE INTO schema_migrations VALUES (15,?)", (datetime.now(UTC).isoformat(),))


def read_document_versions(path: Path, source: str, document_id: str) -> list[dict]:
    from app.storage.database import initialize_database
    initialize_database(path)
    with transaction(path) as db:
        rows = db.execute("SELECT payload_json FROM official_document_versions WHERE source=? AND document_id=? "
                          "ORDER BY first_observed_at_utc,version_hash", (source, document_id)).fetchall()
    return [json.loads(row[0]) for row in rows]


def migrate_text_evidence(db: sqlite3.Connection) -> None:
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=16").fetchone():
        return
    db.execute("CREATE TABLE IF NOT EXISTS official_document_bodies (source TEXT NOT NULL, document_id TEXT NOT NULL, "
               "body_hash TEXT NOT NULL, first_observed_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL, "
               "PRIMARY KEY(source,document_id,body_hash))")
    db.execute("CREATE TABLE IF NOT EXISTS official_document_attention (event_id TEXT PRIMARY KEY, source TEXT NOT NULL, "
               "document_id TEXT NOT NULL, version_hash TEXT NOT NULL, observed_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_document_attention_recent ON official_document_attention(source,observed_at_utc DESC)")
    db.execute("INSERT OR IGNORE INTO schema_migrations VALUES (16,?)", (datetime.now(UTC).isoformat(),))


def record_attention(db, document, *, observed_at, kind, version_hash=None):
    version = version_hash or document.version_hash
    identity = hashlib.sha256(f"{document.source}|{document.document_id}|{version}".encode()).hexdigest()
    payload = DocumentAttention(event_id=identity, document_id=document.document_id, version_hash=version,
        source=document.source, kind=kind, title=document.title, url=document.url,
        observed_at_utc=observed_at, published_at_utc=document.published_at_utc)
    return db.execute("INSERT OR IGNORE INTO official_document_attention VALUES (?,?,?,?,?,?)", (
        identity, document.source, document.document_id, version, observed_at.isoformat(), payload.model_dump_json())).rowcount > 0


def read_attention(path, source, *, now):
    with transaction(path) as db:
        rows = db.execute("SELECT payload_json FROM official_document_attention WHERE source=? AND observed_at_utc<=? "
                          "ORDER BY observed_at_utc DESC,event_id DESC LIMIT 20", (source, now.isoformat())).fetchall()
    return [DocumentAttention.model_validate_json(row[0]).model_dump(mode="json") for row in rows]
