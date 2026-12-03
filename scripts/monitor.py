"""Run the independent loopback workflow observer (no broker access)."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    import uvicorn
    from monitoring.service import create_app

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--target", default="http://127.0.0.1:8765")
    parser.add_argument(
        "--no-collect",
        action="store_true",
        help="UI tests only; no runtime is contacted",
    )
    parser.add_argument(
        "--owned",
        action="store_true",
        help="Exit after the main service is offline for 60 seconds",
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Invalid monitoring port")
    app = create_app(
        args.target,
        ROOT / "data" / f"workflow-monitor-{args.port}.sqlite",
        collect=not args.no_collect,
        stop_when_offline=args.owned,
    )
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=args.port,
            log_level="warning",
            timeout_graceful_shutdown=3,
        )
    )
    app.state.server = server
    server.run()


if __name__ == "__main__":
    main()
