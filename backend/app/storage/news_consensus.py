"""Append-only source-labelled forecasts actually observed before a release."""
import hashlib
import sqlite3
from datetime import UTC, datetime

from app.services.news_confirmation import calculate_surprise
from app.storage.connection import transaction


def migrate(db):
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=14").fetchone():
        return
    db.execute("CREATE TABLE news_consensus_vintages (event_key TEXT NOT NULL, source TEXT NOT NULL, title TEXT NOT NULL, event_time_utc TEXT NOT NULL, known_at_utc TEXT NOT NULL, forecast TEXT NOT NULL, source_url TEXT NOT NULL, PRIMARY KEY(event_key,known_at_utc))")
    db.execute("INSERT INTO schema_migrations VALUES (14,?)", (datetime.now(UTC).isoformat(),))


def event_key(event):
    return hashlib.sha256(f"{event.source}|{event.title.casefold().strip()}|{event.event_time_utc.astimezone(UTC).isoformat()}".encode()).hexdigest()


def record_consensus(path, *, events, observed_at):
    from app.storage.database import initialize_database
    if observed_at.tzinfo is None:
        raise ValueError("CONSENSUS_OBSERVATION_REQUIRES_TIMEZONE")
    initialize_database(path)
    observed_at = observed_at.astimezone(UTC)
    count = 0
    with transaction(path) as db:
        for event in events:
            if not event.forecast or not observed_at < event.event_time_utc or not event.source_url.startswith("https://"):
                continue
            if calculate_surprise(event.forecast, event.forecast).delta is None:
                continue
            key = event_key(event)
            last = db.execute("SELECT forecast,known_at_utc FROM news_consensus_vintages WHERE event_key=? ORDER BY known_at_utc DESC LIMIT 1", (key,)).fetchone()
            if last and (last[0] == event.forecast or last[1] >= observed_at.isoformat()):
                continue
            count += db.execute("INSERT OR IGNORE INTO news_consensus_vintages VALUES (?,?,?,?,?,?,?)", (key, event.source, event.title,
                 event.event_time_utc.astimezone(UTC).isoformat(), observed_at.isoformat(), event.forecast, event.source_url)).rowcount
    return count


def consensus_for(path, *, event, as_of):
    from app.storage.database import initialize_database
    initialize_database(path)
    with transaction(path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT source,title,event_time_utc,known_at_utc,forecast,source_url FROM news_consensus_vintages WHERE event_key=? AND known_at_utc<=? AND known_at_utc<event_time_utc ORDER BY known_at_utc DESC", (event_key(event), as_of.astimezone(UTC).isoformat())).fetchall()
    return {**dict(rows[0]), "distinct_vintages": len(rows)} if rows else None


def read_consensus_vintages(path, *, as_of):
    from app.storage.database import initialize_database
    initialize_database(path)
    with transaction(path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT source,title,event_time_utc,known_at_utc,forecast,source_url FROM news_consensus_vintages WHERE event_time_utc<=? AND known_at_utc<event_time_utc ORDER BY known_at_utc DESC LIMIT 5000", (as_of.astimezone(UTC).isoformat(),)).fetchall()
    return [dict(r) for r in rows]
