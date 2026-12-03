"""A fresh interpreter matters: the rest of pytest has already warmed schemas."""
import subprocess
import sys
import textwrap


def test_cold_history_requests_do_not_inherit_the_parent_envelope_validator():
    code = textwrap.dedent('''
        from concurrent.futures import ThreadPoolExecutor
        from datetime import UTC, datetime
        from threading import Event
        from pydantic import main
        from app.schemas.market import SignalHistoryResponse

        entered, release = Event(), Event()
        original = main._model_construction.complete_model_class
        def delayed(cls, *args, **kwargs):
            if cls is SignalHistoryResponse:
                entered.set()
                release.wait(2)
            return original(cls, *args, **kwargs)
        main._model_construction.complete_model_class = delayed

        def history():
            result = SignalHistoryResponse(observed_at_utc=datetime.now(UTC), data_status="MARKET_CLOSED",
                broker_server="Fixture-Broker", symbol="XAUUSD", entries=[], outcome_summary=None)
            assert result.symbol == "XAUUSD" and result.entries == []

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(history)
            try:
                if entered.wait(.2):
                    history()
            finally:
                release.set()
            first.result(timeout=3)
    ''')
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
