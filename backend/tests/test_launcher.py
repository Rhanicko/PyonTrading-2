import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


spec = importlib.util.spec_from_file_location("pyon_launcher", Path(__file__).resolve().parents[2] / "scripts" / "launch.py")
launcher = importlib.util.module_from_spec(spec)


@pytest.fixture(autouse=True)
def load_launcher():
    spec.loader.exec_module(launcher)


def project(tmp_path):
    for name in (".venv/Scripts/python.exe", "frontend/dist/index.html"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return tmp_path


def test_reuses_ready_workstation_and_explicitly_opens_chrome(tmp_path, monkeypatch):
    root = project(tmp_path)
    monkeypatch.setattr(launcher, "is_ready", lambda url: True)
    monkeypatch.setattr(launcher, "find_chrome", lambda: Path('C:/Chrome/chrome.exe'))
    spawn = Mock()
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    launcher.launch(root, port=8765)
    assert spawn.call_count == 1
    args = spawn.call_args.args[0]
    assert Path(args[0]).as_posix() == 'C:/Chrome/chrome.exe'
    assert args[1:] == ['--new-tab', 'http://127.0.0.1:8765']


def test_waits_for_service_before_opening_browser(tmp_path, monkeypatch):
    root = project(tmp_path)
    responses = iter([False, False, True])
    monkeypatch.setattr(launcher, "is_ready", lambda url: next(responses))
    monkeypatch.setattr(launcher, "port_in_use", lambda port: False)
    monkeypatch.setattr(launcher, "find_chrome", lambda: Path('C:/Chrome/chrome.exe'))
    monkeypatch.setattr(launcher.time, "sleep", lambda _: None)
    spawned = []
    def spawn(args, **kwargs):
        spawned.append(args)
        return SimpleNamespace(pid=123, poll=lambda: None)
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    launcher.launch(root, port=9876)
    assert len(spawned) == 2
    assert spawned[0][-2:] == ['--port', '9876']
    assert spawned[1][-1] == 'http://127.0.0.1:9876'


def test_server_exit_reports_log_and_never_opens_browser(tmp_path, monkeypatch):
    root = project(tmp_path)
    monkeypatch.setattr(launcher, "is_ready", lambda url: False)
    monkeypatch.setattr(launcher, "port_in_use", lambda port: False)
    monkeypatch.setattr(launcher, "find_chrome", lambda: Path('C:/Chrome/chrome.exe'))
    spawn = Mock(return_value=SimpleNamespace(pid=123, poll=lambda: 1))
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    with pytest.raises(launcher.LaunchError, match="server-error.log"):
        launcher.launch(root, port=8765)
    assert spawn.call_count == 1


def test_unrelated_listener_is_not_killed_or_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "is_ready", lambda url: False)
    monkeypatch.setattr(launcher, "port_in_use", lambda port: True)
    monkeypatch.setattr(launcher, "find_chrome", lambda: Path('C:/Chrome/chrome.exe'))
    spawn = Mock()
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    with pytest.raises(launcher.LaunchError, match="already in use"):
        launcher.launch(project(tmp_path), port=8765)
    spawn.assert_not_called()


def test_no_browser_mode_does_not_require_chrome(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "is_ready", lambda url: True)
    monkeypatch.setattr(launcher, "find_chrome", lambda: (_ for _ in ()).throw(AssertionError('Chrome lookup')))
    launcher.launch(project(tmp_path), port=8765, no_browser=True)


def test_missing_setup_and_invalid_port_fail_before_starting(tmp_path):
    with pytest.raises(launcher.LaunchError, match="setup.bat"):
        launcher.launch(tmp_path, port=8765)
    with pytest.raises(launcher.LaunchError, match="port"):
        launcher.launch(project(tmp_path), port=0)


def test_health_requires_correct_app_identity_and_ready_boolean(monkeypatch):
    import json
    from io import BytesIO
    monkeypatch.setattr(launcher, "urlopen", lambda *a, **k: BytesIO(json.dumps({'source': 'OTHER', 'ready': True}).encode()))
    assert not launcher.is_ready('http://127.0.0.1:8765')
    monkeypatch.setattr(launcher, "urlopen", lambda *a, **k: BytesIO(json.dumps({'source': 'PYONTRADING2', 'ready': False}).encode()))
    assert not launcher.is_ready('http://127.0.0.1:8765')
    monkeypatch.setattr(launcher, "urlopen", lambda *a, **k: BytesIO(json.dumps({'source': 'PYONTRADING2', 'ready': True}).encode()))
    assert launcher.is_ready('http://127.0.0.1:8765')


def test_startup_timeout_does_not_open_browser_or_kill_slow_service(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "is_ready", lambda url: False)
    monkeypatch.setattr(launcher, "port_in_use", lambda port: False)
    monkeypatch.setattr(launcher, "find_chrome", lambda: Path('C:/Chrome/chrome.exe'))
    child = SimpleNamespace(pid=123, poll=lambda: None)
    spawn = Mock(return_value=child)
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    with pytest.raises(launcher.LaunchError, match="may still be starting"):
        launcher.launch(project(tmp_path), port=8765, timeout=0)
    assert spawn.call_count == 1


def test_double_click_lock_prevents_simultaneous_startup_and_releases(tmp_path):
    if launcher.sys.platform != 'win32':
        pytest.skip('Windows file locking')
    path = tmp_path / 'startup.lock'
    with launcher.startup_lock(path, timeout=0):
        with pytest.raises(launcher.LaunchError, match='Another launch'):
            with launcher.startup_lock(path, timeout=0):
                pytest.fail('Duplicate launcher entered the startup section')
    with launcher.startup_lock(path, timeout=0):
        pass


def test_missing_chrome_reports_actionable_error(monkeypatch):
    monkeypatch.setattr(launcher.Path, 'is_file', lambda path: False)
    with pytest.raises(launcher.LaunchError, match='Install Chrome'):
        launcher.find_chrome()


def test_monitor_failure_does_not_prevent_workstation_launch(tmp_path, monkeypatch):
    root = project(tmp_path)
    monkeypatch.setattr(launcher, "is_ready", lambda url: True)
    monkeypatch.setattr(launcher, "ensure_monitor", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("unavailable")))
    launcher.launch(root, port=8765, no_browser=True)


def test_monitor_reuses_only_matching_companion_identity(tmp_path, monkeypatch):
    from io import BytesIO
    import json
    root = project(tmp_path)
    (root / "scripts").mkdir()
    (root / "scripts/monitor.py").touch()
    monkeypatch.setattr(launcher, "urlopen", lambda *a, **k: BytesIO(json.dumps({"source":"PYON_WORKFLOW_MONITOR", "ready":True, "target":"http://127.0.0.1:8765"}).encode()))
    monkeypatch.setattr(launcher, "port_in_use", lambda port: True)
    assert launcher.ensure_monitor(root, "http://127.0.0.1:8765") == "http://127.0.0.1:8766"
    with pytest.raises(launcher.LaunchError, match="different|unrelated|already in use"):
        launcher.ensure_monitor(root, "http://127.0.0.1:9999")
