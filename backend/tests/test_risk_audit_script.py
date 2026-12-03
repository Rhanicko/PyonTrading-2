import hashlib
import json
from pathlib import Path
import subprocess
import sys

from test_backtest_service import source_candles
from app.storage.database import store_completed_candles
from datetime import UTC, datetime


def test_repeatable_audit_does_not_write_into_the_source_database(tmp_path):
    database = tmp_path / "source.db"
    store_completed_candles(database, source="MT5", broker_server="Demo-A", symbol="XAUUSD",
                            timeframe="M5", candles=source_candles(), timeframe_seconds=300,
                            observed_at_utc=datetime.now(UTC))
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    output = tmp_path / "report.json"
    result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[2] / "scripts/risk-backtest-audit.py"),
                             "--database", str(database), "--broker", "Demo-A", "--symbol", "XAUUSD",
                             "--limit", "180", "--repeats", "2", "--point", "1", "--output", str(output)],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text())
    assert report["repeated_results_match"] is True
    assert report["repeats"] == 2
    assert report["completed_candles"] == 180
    assert report["point_origin"]["basis"] == "EXPLICIT_SCENARIO_NOT_HISTORICAL_CONTRACT_PROOF"
    assert report["risk_analysis"]["promotion"] == "NOT_APPROVED"
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
