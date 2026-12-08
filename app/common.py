"""Shared helpers for runtime detection, pod metadata, probes, and HTTP calls."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import socket
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

START_TIME = time.time()

_PALETTE = [
    "#2563eb",  # blue
    "#7c3aed",  # violet
    "#059669",  # emerald
    "#d97706",  # amber
    "#dc2626",  # red
    "#0891b2",  # cyan
    "#db2777",  # pink
    "#4f46e5",  # indigo
]


class RuntimeState:
    """Thread-safe in-memory pod state for counters, probes, and notes."""

    def __init__(self, initial_note_source: str) -> None:
        self._lock = threading.Lock()
        self.request_count = 0
        self.liveness_ok = True
        self.readiness_ok = True
        self.workers: dict[str, dict[str, Any]] = {}
        self.notes: list[dict[str, str]] = [
            {
                "id": "init-1",
                "author": initial_note_source,
                "message": "Pod booted and ready to serve traffic.",
                "timestamp": utc_now_iso(),
            }
        ]

    def increment_requests(self) -> int:
        with self._lock:
            self.request_count += 1
            return self.request_count

    def set_probe(self, probe: str, healthy: bool) -> dict[str, bool]:
        with self._lock:
            if probe == "liveness":
                self.liveness_ok = healthy
            elif probe == "readiness":
                self.readiness_ok = healthy
            return {
                "liveness_ok": self.liveness_ok,
                "readiness_ok": self.readiness_ok,
            }

    def get_probes(self) -> dict[str, bool]:
        with self._lock:
            return {
                "liveness_ok": self.liveness_ok,
                "readiness_ok": self.readiness_ok,
            }

    def add_note(self, author: str, message: str) -> dict[str, str]:
        entry = {
            "id": f"note-{int(time.time() * 1000)}",
            "author": author[:64],
            "message": message[:280],
            "timestamp": utc_now_iso(),
        }
        with self._lock:
            self.notes.insert(0, entry)
            self.notes = self.notes[:25]
        return entry

    def get_notes(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self.notes)

    def record_worker_heartbeat(self, payload: dict[str, Any]) -> None:
        worker_name = str(payload.get("worker_name", "unknown-worker"))
        with self._lock:
            self.workers[worker_name] = {
                "worker_name": worker_name,
                "node_name": payload.get("node_name", "unknown"),
                "tick": payload.get("tick", 0),
                "last_seen": utc_now_iso(),
            }

    def get_workers(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.workers.values())


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def detect_platform() -> str:
    """Identify whether the app runs on Azure App Service, Kubernetes/AKS, Docker, or Local."""
    if os.getenv("WEBSITE_SITE_NAME"):
        return "Azure App Service"
    if os.getenv("KUBERNETES_SERVICE_HOST"):
        return "Kubernetes / AKS Pod"
    if os.path.exists("/.dockerenv") or os.getenv("RUNNING_IN_DOCKER") == "true":
        return "Docker Container"
    return "Local Python Host"


def color_for_name(name: str) -> str:
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return _PALETTE[int(digest[:8], 16) % len(_PALETTE)]


def get_local_ip() -> str:
    hostname = socket.gethostname()
    try:
        return socket.gethostbyname(hostname)
    except OSError:
        return "127.0.0.1"


def get_pod_metadata(role: str, request_count: int = 0) -> dict[str, Any]:
    """Collect host, container, Kubernetes Downward API, and App Service metadata."""
    hostname = socket.gethostname()
    pod_name = os.getenv("POD_NAME", hostname)
    return {
        "role": role,
        "platform": detect_platform(),
        "hostname": hostname,
        "pod_name": pod_name,
        "pod_ip": os.getenv("POD_IP", get_local_ip()),
        "node_name": os.getenv("NODE_NAME", os.getenv("WEBSITE_INSTANCE_ID", "local-node")),
        "namespace": os.getenv("POD_NAMESPACE", "default"),
        "pod_color": color_for_name(pod_name),
        "python_version": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "request_count": request_count,
        "server_time": utc_now_iso(),
        "app_env": os.getenv("APP_ENV", "development"),
        "app_theme": os.getenv("APP_THEME", "ocean"),
        "app_message": os.getenv(
            "APP_MESSAGE",
            "Dynamic Python App running without custom Apache/Nginx boilerplate!",
        ),
        "app_secret_configured": bool(os.getenv("APP_SECRET")),
        "app_service_site": os.getenv("WEBSITE_SITE_NAME", ""),
        "backend_api_url": os.getenv("BACKEND_API_URL", "").rstrip("/"),
    }


def http_json(
    url: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 2.5,
) -> tuple[bool, Any]:
    """Perform a lightweight JSON HTTP call using only the Python standard library."""
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return True, json.loads(raw) if raw else {}
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        return False, {"error": str(exc), "url": url}


def run_cpu_burn(seconds: float) -> dict[str, Any]:
    """Run controlled CPU load to help test Kubernetes HorizontalPodAutoscaler (HPA)."""
    duration = max(0.5, min(float(seconds), 15.0))
    end = time.time() + duration
    acc = 0
    while time.time() < end:
        acc = (acc + 1) % 1000003
    return {"burned_seconds": duration, "checksum": acc}
