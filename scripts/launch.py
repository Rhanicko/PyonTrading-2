"""Shared Windows launcher; no PowerShell policy changes or broker commands."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from urllib.request import urlopen


class LaunchError(RuntimeError):
    pass


def is_ready(url: str) -> bool:
    try:
        with urlopen(url + "/api/health", timeout=2) as response:
            value = json.loads(response.read(65536))
        return isinstance(value, dict) and value.get("source") == "PYONTRADING2" and value.get("ready") is True
    except (OSError, ValueError):
        return False


def port_in_use(port: int) -> bool:
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def find_chrome() -> Path:
    candidates = [Path(base) / "Google/Chrome/Application/chrome.exe"
                  for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
                  if (base := os.environ.get(key))]
    if executable := shutil.which("chrome.exe"):
        candidates.append(Path(executable))
    if sys.platform == "win32":
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as key:
                    candidates.append(Path(winreg.QueryValue(key, None).strip('"')))
            except OSError:
                continue
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise LaunchError("Google Chrome was not found. Install Chrome, then launch PyonTrading 2 again.")


@contextmanager
def startup_lock(path: Path, timeout: float):
    """Serialize double-clicks without ever killing an existing local service."""
    if sys.platform != "win32":
        yield
        return
    import msvcrt
    with path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        deadline = time.monotonic() + timeout
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LaunchError("Another launch is still starting. Check logs/launcher.log before retrying.") from None
                time.sleep(0.25)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def launch(root: Path, *, port: int, no_browser: bool = False, timeout: float = 90) -> None:
    if not 1 <= port <= 65535:
        raise LaunchError("PYON_PORT must be a valid port between 1 and 65535.")
    python = root / ".venv/Scripts/python.exe"
    if not python.is_file() or not (root / "frontend/dist/index.html").is_file():
        raise LaunchError("Setup or frontend assets are missing. Run setup.bat in the project folder first.")
    chrome = None if no_browser else find_chrome()
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    url = f"http://127.0.0.1:{port}"
    with startup_lock(logs / f"launcher-{port}.lock", timeout + 5):
        if not is_ready(url):
            if port_in_use(port):
                raise LaunchError(f"Port {port} is already in use but is not a ready PyonTrading service. No process was stopped. Check logs/server-error.log.")
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            with (logs / "server.log").open("ab") as out, (logs / "server-error.log").open("ab") as err:
                child = subprocess.Popen(
                    [str(python), "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", str(port)],
                    cwd=root, stdin=subprocess.DEVNULL, stdout=out, stderr=err, creationflags=flags,
                )
            logging.info("Started local service PID %s on port %s", child.pid, port)
            deadline = time.monotonic() + timeout
            while not is_ready(url):
                if child.poll() is not None:
                    raise LaunchError("The workstation exited during startup. See logs/server-error.log for the actual error.")
                if time.monotonic() >= deadline:
                    raise LaunchError(f"The workstation did not become ready within {timeout:g} seconds. It may still be starting. See logs/server-error.log; retry the shortcut to reconnect.")
                time.sleep(0.5)
        logging.info("Workstation ready: %s", url)
        monitor_url = None
        try:
            monitor_url = ensure_monitor(root, url)
        except (OSError, ValueError, LaunchError) as error:
            # A companion failure must never prevent access to the main system.
            logging.warning("Workflow monitor not started (%s). See logs/monitor-error.log; run scripts/monitor.py manually.", type(error).__name__)
            if sys.stderr:
                print("Workflow monitor unavailable. Main workstation is ready. Check logs/monitor-error.log or port 8766.", file=sys.stderr)
    if chrome:
        subprocess.Popen([str(chrome), "--new-tab", url], cwd=root, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        logging.info("Opened dashboard in Google Chrome")
        if monitor_url:
            webbrowser.open(monitor_url, new=2)


def ensure_monitor(root: Path, target: str, timeout: float = 12) -> str | None:
    if not (root / "scripts/monitor.py").is_file():
        return None
    port = int(os.environ.get("PYON_MONITOR_PORT", "8766"))
    if not 1 <= port <= 65535:
        raise LaunchError("Invalid PYON_MONITOR_PORT")
    url = f"http://127.0.0.1:{port}"

    def ready():
        try:
            with urlopen(url + "/health", timeout=1) as response:
                value = json.loads(response.read(65536))
            return value.get("source") == "PYON_WORKFLOW_MONITOR" and value.get("ready") is True and value.get("target") == target
        except (OSError, ValueError, AttributeError):
            return False

    (root / "logs").mkdir(exist_ok=True)
    with startup_lock(root / "logs" / f"monitor-{port}.lock", timeout + 2):
        if ready():
            return url
        if port_in_use(port):
            raise LaunchError(f"Monitoring port {port} is already in use by an unrelated service or different target; nothing was stopped.")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with (root / "logs/monitor.log").open("ab") as out, (root / "logs/monitor-error.log").open("ab") as err:
            child = subprocess.Popen([str(root / ".venv/Scripts/python.exe"), str(root / "scripts/monitor.py"),
                                      "--target", target, "--port", str(port), "--owned"], cwd=root,
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=err, creationflags=flags)
        deadline = time.monotonic() + timeout
        while not ready():
            if child.poll() is not None or time.monotonic() > deadline:
                raise LaunchError("Workflow monitor not ready. Check logs/monitor-error.log.")
            time.sleep(0.25)
    return url


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        (root / "logs").mkdir(exist_ok=True)
        logging.basicConfig(filename=root / "logs/launcher.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s")
        launch(root, port=int(os.environ.get("PYON_PORT", "8765")), no_browser=args.no_browser)
        return 0
    except Exception as error:
        message = str(error) if isinstance(error, LaunchError) else f"Launcher failed ({type(error).__name__}). See logs/launcher.log. Check PYON_PORT if configured."
        logging.exception("Launcher failed")
        if args.gui and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "PyonTrading 2", 0x10)
        elif sys.stderr:
            print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
