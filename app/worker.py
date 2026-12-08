"""Background Worker Pod for AKS (no HTTP port; sends heartbeats to api-service)."""

from __future__ import annotations

import json
import os
import signal
import socket
import sys
import time
from pathlib import Path

from app.common import http_json, utc_now_iso

_RUNNING = True
_HEALTH_FILE = Path(os.getenv("WORKER_HEALTH_FILE", "/tmp/worker-healthy"))


def _handle_shutdown(signum: int, _frame: object) -> None:
    global _RUNNING
    print(json.dumps({"event": "shutdown_signal", "signal": signum, "time": utc_now_iso()}), flush=True)
    _RUNNING = False


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)

    interval = max(2, int(os.getenv("WORKER_INTERVAL_SECONDS", "10")))
    worker_name = os.getenv("POD_NAME", socket.gethostname())
    node_name = os.getenv("NODE_NAME", "local-node")
    api_url = os.getenv("BACKEND_API_URL", "").rstrip("/")

    print(
        json.dumps(
            {
                "event": "worker_started",
                "worker_name": worker_name,
                "node_name": node_name,
                "backend_api_url": api_url or "standalone",
                "interval_seconds": interval,
                "time": utc_now_iso(),
            }
        ),
        flush=True,
    )

    tick = 0
    while _RUNNING:
        tick += 1
        try:
            _HEALTH_FILE.write_text(f"{utc_now_iso()} tick={tick}\n", encoding="utf-8")
        except OSError:
            pass

        payload = {
            "worker_name": worker_name,
            "node_name": node_name,
            "tick": tick,
            "timestamp": utc_now_iso(),
        }

        if api_url:
            ok, resp = http_json(f"{api_url}/api/heartbeat", method="POST", payload=payload, timeout=3.0)
            log_entry = {"event": "heartbeat", "ok": ok, "tick": tick, "response": resp}
        else:
            log_entry = {"event": "heartbeat_local", "tick": tick, "worker_name": worker_name}

        print(json.dumps(log_entry), flush=True)

        for _ in range(interval):
            if not _RUNNING:
                break
            time.sleep(1)

    print(json.dumps({"event": "worker_stopped", "worker_name": worker_name, "time": utc_now_iso()}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
