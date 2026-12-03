from threading import Event, get_ident
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient


class PowerBackend:
    supported = True
    ac = True
    succeeds = True

    def __init__(self):
        self.changes = []
        self.acquired = Event()
        self.released = Event()

    def ac_online(self):
        return self.ac

    def set_required(self, required):
        self.changes.append((get_ident(), required))
        (self.acquired if required else self.released).set()
        return self.succeeds


def test_keep_awake_starts_off_and_never_claims_a_lease_by_default(tmp_path):
    from app.services.keep_awake import KeepAwakeService
    backend = PowerBackend()
    service = KeepAwakeService(tmp_path / "power.db", lambda: True, backend=backend)
    service.refresh_once()
    assert service.snapshot()["enabled"] is False
    assert service.snapshot()["active"] is False
    assert backend.changes == []


def test_poll_closes_its_database_connection_even_when_reading_fails(tmp_path, monkeypatch):
    import sqlite3
    from app.services import keep_awake
    from app.storage.database import initialize_database

    path = tmp_path / "closed.db"
    initialize_database(path)
    connect = sqlite3.connect
    connections = []

    class TrackedConnection(sqlite3.Connection):
        closed = False

        def close(self):
            self.closed = True
            super().close()

    def tracked_connect(*args, **kwargs):
        connection = connect(*args, **kwargs, factory=TrackedConnection)
        connections.append(connection)
        return connection

    monkeypatch.setattr(keep_awake, "initialize_database", lambda _: None)
    monkeypatch.setattr(keep_awake.sqlite3, "connect", tracked_connect)
    service = keep_awake.KeepAwakeService(path, lambda: True, backend=PowerBackend())
    service.refresh_once()
    assert connections[-1].closed
    with connect(path) as db:
        db.execute("DROP TABLE research_operations_controls")
    service.refresh_once()
    assert connections[-1].closed
    assert service.snapshot()["state"] == "ERROR"


def test_keep_awake_requires_ac_and_running_research_and_releases_on_battery(tmp_path):
    from app.services.keep_awake import KeepAwakeService
    running = [True]
    backend = PowerBackend()
    service = KeepAwakeService(tmp_path / "power.db", lambda: running[0], backend=backend)
    service.set_enabled(True)
    service.refresh_once()
    assert service.snapshot()["state"] == "ACTIVE"
    backend.ac = False
    service.refresh_once()
    assert service.snapshot()["state"] == "ON_BATTERY"
    assert service.snapshot()["active"] is False
    backend.ac = None
    service.refresh_once()
    assert service.snapshot()["state"] == "POWER_UNKNOWN"
    backend.ac = True
    running[0] = False
    service.refresh_once()
    assert service.snapshot()["state"] == "RESEARCH_INACTIVE"
    assert [required for _, required in backend.changes] == [True, False]


def test_preference_survives_restart_but_does_not_resume_on_battery(tmp_path):
    from app.services.keep_awake import KeepAwakeService
    path = tmp_path / "persist.db"
    KeepAwakeService(path, lambda: True, backend=PowerBackend()).set_enabled(True)
    backend = PowerBackend()
    backend.ac = False
    restored = KeepAwakeService(path, lambda: True, backend=backend)
    restored.refresh_once()
    assert restored.snapshot()["enabled"] is True
    assert restored.snapshot()["active"] is False


def test_native_failure_is_reported_not_claimed_as_active(tmp_path):
    from app.services.keep_awake import KeepAwakeService
    backend = PowerBackend()
    backend.succeeds = False
    service = KeepAwakeService(tmp_path / "failure.db", lambda: True, backend=backend)
    service.set_enabled(True)
    service.refresh_once()
    assert service.snapshot()["state"] == "ERROR"
    assert service.snapshot()["active"] is False


def test_stop_releases_on_the_same_os_thread_that_acquired_the_lease(tmp_path):
    from app.services.keep_awake import KeepAwakeService
    backend = PowerBackend()
    service = KeepAwakeService(tmp_path / "thread.db", lambda: True, backend=backend, poll_seconds=0.05)
    service.set_enabled(True)
    service.start()
    try:
        assert backend.acquired.wait(timeout=2)
    finally:
        service.stop()
    assert backend.released.is_set()
    assert backend.changes[0][0] == backend.changes[-1][0] != get_ident()
    assert service.snapshot()["active"] is False


def test_native_backend_uses_system_only_flags_and_unknown_ac_is_not_accepted():
    from app.services.keep_awake import WindowsPowerBackend
    seen = []
    class Kernel:
        def SetThreadExecutionState(self, flags):
            seen.append(flags)
            return 0x80000000
        def GetSystemPowerStatus(self, pointer):
            pointer._obj.ACLineStatus = 255
            return 1
    backend = WindowsPowerBackend(kernel=Kernel())
    assert backend.ac_online() is None
    assert backend.set_required(True)
    assert backend.set_required(False)
    assert seen == [0x80000001, 0x80000000]  # No display/away-mode flags.


def test_native_api_unavailability_cannot_break_core_startup(monkeypatch):
    from app.services import keep_awake
    monkeypatch.setattr(keep_awake.sys, "platform", "win32")
    def unavailable(*args, **kwargs):
        raise OSError("Windows API unavailable")
    monkeypatch.setattr(keep_awake.ctypes, "WinDLL", unavailable, raising=False)
    backend = keep_awake.WindowsPowerBackend()
    assert backend.supported is False
    assert backend.ac_online() is None


def test_pausing_or_losing_known_power_releases_an_existing_lease(tmp_path):
    from app.services.keep_awake import KeepAwakeService
    running = [True]
    backend = PowerBackend()
    service = KeepAwakeService(tmp_path / "pause.db", lambda: running[0], backend=backend)
    service.set_enabled(True)
    service.refresh_once()
    running[0] = False
    service.refresh_once()
    assert service.snapshot()["active"] is False
    assert service.snapshot()["state"] == "RESEARCH_INACTIVE"
    running[0] = True
    service.refresh_once()
    backend.ac = None
    service.refresh_once()
    assert service.snapshot()["active"] is False
    assert service.snapshot()["state"] == "POWER_UNKNOWN"


def test_power_controller_requires_token_and_strict_boolean(tmp_path, monkeypatch):
    from app.api.power import router
    from app.api import routes
    from app.services.keep_awake import KeepAwakeService
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="owner"))
    app = FastAPI()
    app.include_router(router)
    app.state.keep_awake = KeepAwakeService(tmp_path / "api.db", lambda: True, backend=PowerBackend())
    client = TestClient(app)
    assert client.get("/api/research/power").json()["enabled"] is False
    assert client.post("/api/research/power/control", json={"enabled": True}).status_code == 403
    headers = {"X-Pyon-Operator-Token": "owner"}
    assert client.post("/api/research/power/control", json={"enabled": "true"}, headers=headers).status_code == 422
    response = client.post("/api/research/power/control", json={"enabled": True}, headers=headers)
    assert response.status_code == 200
    assert response.json()["enabled"] is True
    assert response.json()["state"] == "PENDING"
