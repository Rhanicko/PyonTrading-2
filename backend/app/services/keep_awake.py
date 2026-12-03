"""Opt-in Windows idle-sleep lease, on AC and only while research runs.

No power-plan, display, lid, wake timer or broker settings are changed. Windows
requires acquisition/release on the same thread, so a dedicated worker owns it.
"""
from __future__ import annotations

import ctypes
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
import sqlite3
import sys
from threading import Event, RLock, Thread
from typing import Callable

from app.storage.database import initialize_database, write_operation_control

KEY = "keep_awake_while_monitoring"


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)]


class WindowsPowerBackend:
    def __init__(self, *, kernel=None):
        self.supported = kernel is not None or sys.platform == "win32"
        self.kernel = kernel
        if self.supported and kernel is None:
            try:
                self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                self.kernel.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
                self.kernel.SetThreadExecutionState.restype = ctypes.c_uint32
                self.kernel.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_PowerStatus)]
                self.kernel.GetSystemPowerStatus.restype = ctypes.c_int
            except (OSError, AttributeError):
                self.supported = False
                self.kernel = None

    def ac_online(self) -> bool | None:
        status = _PowerStatus()
        if not self.supported or not self.kernel.GetSystemPowerStatus(ctypes.byref(status)):
            return None
        return True if status.ACLineStatus == 1 else False if status.ACLineStatus == 0 else None

    def set_required(self, required: bool) -> bool:
        return bool(self.supported and self.kernel.SetThreadExecutionState(0x80000001 if required else 0x80000000))


class KeepAwakeService:
    def __init__(self, database_path: Path, monitoring_active: Callable[[], bool], *, backend=None, poll_seconds=5.0):
        self.database_path = database_path
        self.monitoring_active = monitoring_active
        self.backend = backend if backend is not None else WindowsPowerBackend()
        self.poll_seconds = poll_seconds
        self._guard = RLock()
        self._wake, self._stop = Event(), Event()
        self._thread: Thread | None = None
        self._status = {"enabled": False, "active": False, "supported": self.backend.supported,
                        "power_ac": None, "monitoring_active": False, "state": "OFF", "error": None,
                        "observed_at_utc": datetime.now(UTC).isoformat()}

    def snapshot(self) -> dict:
        with self._guard:
            return dict(self._status)

    def set_enabled(self, enabled: bool) -> dict:
        if enabled and not self.backend.supported:
            raise ValueError("KEEP_AWAKE_WINDOWS_ONLY")
        with self._guard:
            write_operation_control(self.database_path, key=KEY, value="true" if enabled else "false",
                                    actor="LOCAL_OPERATOR", action="KEEP_AWAKE_ENABLED" if enabled else "KEEP_AWAKE_DISABLED")
            self._status.update(enabled=enabled, state="PENDING", error=None)
        self.notify()
        return self.snapshot()

    def notify(self) -> None:
        self._wake.set()

    def refresh_once(self) -> None:
        with self._guard:
            try:
                initialize_database(self.database_path)
                with closing(sqlite3.connect(self.database_path)) as db:
                    row = db.execute("SELECT value FROM research_operations_controls WHERE key=?", (KEY,)).fetchone()
                enabled = bool(row and row[0] == "true")
                running = bool(self.monitoring_active())
                ac = self.backend.ac_online() if self.backend.supported else None
                required = enabled and running and ac is True and self.backend.supported
                if required != self._status["active"]:
                    if not self.backend.set_required(required):
                        raise RuntimeError("WINDOWS_EXECUTION_STATE_FAILED")
                    self._status["active"] = required
                state = ("UNSUPPORTED" if not self.backend.supported else "OFF" if not enabled
                         else "RESEARCH_INACTIVE" if not running else "POWER_UNKNOWN" if ac is None
                         else "ON_BATTERY" if not ac else "ACTIVE")
                self._status.update(enabled=enabled, monitoring_active=running, power_ac=ac, state=state, error=None)
            except Exception as error:
                # Unknown controls/power/worker state must not keep an old lease.
                if self._status["active"]:
                    try:
                        if self.backend.set_required(False):
                            self._status["active"] = False
                    except Exception:
                        pass  # Still visibly ERROR; next tick retries release.
                self._status.update(state="ERROR", error=str(error) if isinstance(error, RuntimeError) else type(error).__name__)
            self._status["observed_at_utc"] = datetime.now(UTC).isoformat()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(target=self._run, name="pyon-power-lease", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                self.refresh_once()
                self._wake.wait(self.poll_seconds)
                self._wake.clear()
        finally:
            with self._guard:
                if self._status["active"] and self.backend.set_required(False):
                    self._status["active"] = False
                self._status.update(state="STOPPED" if not self._status["active"] else "ERROR", observed_at_utc=datetime.now(UTC).isoformat())

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=6)
            if self._thread.is_alive():
                raise RuntimeError("KEEP_AWAKE_WORKER_SHUTDOWN_TIMEOUT")
