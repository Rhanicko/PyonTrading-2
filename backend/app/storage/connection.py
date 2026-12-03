"""Own each SQLite connection and its transaction for exactly one operation."""
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path
from app.observability import recorder

_active_unit: ContextVar[tuple[Path, sqlite3.Connection] | None] = ContextVar("research_storage_unit", default=None)


class _UnitConnection(sqlite3.Connection):
    defer_commit = True

    def commit(self):
        if not self.defer_commit:
            super().commit()


def in_unit_of_work(path: Path) -> bool:
    unit = _active_unit.get()
    return unit is not None and unit[0] == path.resolve()


@contextmanager
def unit_of_work(path: Path):
    """Commit one worker review atomically, including existing nested writers."""
    if _active_unit.get() is not None:
        raise RuntimeError("NESTED_RESEARCH_UNIT_UNSUPPORTED")
    with recorder.span("database", "atomic_review"), closing(sqlite3.connect(path, factory=_UnitConnection)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        token = _active_unit.set((path.resolve(), connection))
        try:
            yield connection
            connection.defer_commit = False
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            _active_unit.reset(token)


@contextmanager
def transaction(path: Path):
    # sqlite's transaction context alone does not close the connection.
    active = _active_unit.get()
    if active is not None and active[0] == path.resolve():
        yield active[1]
        return
    with recorder.span("database", "transaction"), closing(sqlite3.connect(path)) as connection, connection:
        yield connection
