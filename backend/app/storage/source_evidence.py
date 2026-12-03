"""Append-only versions for non-document official context. No signal mutations."""
from datetime import UTC, datetime


def migrate(db):
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=17").fetchone():
        return
    db.execute("CREATE TABLE IF NOT EXISTS source_evidence_versions (source TEXT NOT NULL, evidence_id TEXT NOT NULL, "
               "version_hash TEXT NOT NULL, first_observed_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL, "
               "PRIMARY KEY(source,evidence_id,version_hash))")
    db.execute("INSERT OR IGNORE INTO schema_migrations VALUES (17,?)", (datetime.now(UTC).isoformat(),))
