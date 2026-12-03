import importlib.util
import json
from io import BytesIO
from pathlib import Path


def doctor():
    spec = importlib.util.spec_from_file_location(
        "source_doctor",
        Path(__file__).resolve().parents[2] / "scripts/source-doctor.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_optional_source_doctor_is_read_only_and_reports_missing_keys_without_secrets(
    monkeypatch, capsys
):
    module = doctor()
    calls = []

    def fetch(url, **kwargs):
        calls.append(url)
        payload = {
            "sources": [
                {"source": "FRED_ALFRED", "state": "NOT_CONFIGURED", "records": 0}
            ]
        }
        return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(module, "urlopen", fetch)
    assert module.check_references(8765) == 2
    output = capsys.readouterr().out
    assert "FRED_ALFRED: NOT_CONFIGURED" in output
    assert "Do not delete" in output
    assert calls == [
        "http://127.0.0.1:8765/api/sources/research-status",
    ]


def test_source_doctor_unreachable_service_has_a_recoverable_message(
    monkeypatch, capsys
):
    module = doctor()

    def unavailable(*args, **kwargs):
        raise TimeoutError("Local service not ready")

    monkeypatch.setattr(module, "urlopen", unavailable)
    assert module.check_references(8765) == 1
    assert "Start the local launcher" in capsys.readouterr().out


def test_source_doctor_malformed_optional_envelope_is_not_a_traceback(
    monkeypatch, capsys
):
    module = doctor()
    monkeypatch.setattr(
        module, "urlopen", lambda *args, **kwargs: BytesIO(b'{"published_macro":"bad"}')
    )
    assert module.check_references(8765) == 1
    assert "response is incomplete" in capsys.readouterr().out
