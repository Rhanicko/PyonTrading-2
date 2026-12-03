from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import subprocess
import sys
from threading import Thread


def test_source_doctor_explains_pending_clock_using_only_read_requests():
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            payload = {"ready": True, "terminal_connected": True, "broker_server": "Demo-A",
                       "configured_symbol": "XAUUSD", "data_status": "SOURCE_ERROR",
                       "reason_codes": ["BROKER_CLOCK_CALIBRATION_PENDING"], "login": "MUST_NOT_PRINT",
                       "source": "MT5_LOCAL_ARCHIVE", "candles": [{"completed": True}]}
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[2] / "scripts/source-doctor.py"),
                                 "--port", str(server.server_port)], capture_output=True, text=True, timeout=15)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    assert result.returncode == 2, result.stderr
    assert "Waiting for advancing broker ticks" in result.stdout
    assert "MUST_NOT_PRINT" not in result.stdout
    assert set(requests) == {"/api/health", "/api/connection", "/api/quote", "/api/candles?tf=M5&limit=5"}
