"""Reusable Kubernetes liveness/readiness probe routes for Flask apps."""

from __future__ import annotations

from flask import Flask, jsonify, request

from app.common import RuntimeState, get_pod_metadata


def register_probe_routes(app: Flask, state: RuntimeState, role: str) -> None:
    """Attach /healthz, /readyz, and /api/probe/toggle endpoints to a Flask app."""

    @app.get("/healthz")
    def healthz():
        probes = state.get_probes()
        status_code = 200 if probes["liveness_ok"] else 503
        return (
            jsonify(
                {
                    "probe": "liveness",
                    "status": "ok" if probes["liveness_ok"] else "failing",
                    "role": role,
                }
            ),
            status_code,
        )

    @app.get("/readyz")
    def readyz():
        probes = state.get_probes()
        status_code = 200 if probes["readiness_ok"] else 503
        return (
            jsonify(
                {
                    "probe": "readiness",
                    "status": "ready" if probes["readiness_ok"] else "not_ready",
                    "role": role,
                }
            ),
            status_code,
        )

    @app.post("/api/probe/toggle")
    def toggle_probe():
        body = request.get_json(silent=True) or {}
        probe = body.get("probe", "readiness")
        if probe not in ("liveness", "readiness"):
            return jsonify({"error": "probe must be 'liveness' or 'readiness'"}), 400

        current = state.get_probes()
        target_healthy = body.get("healthy")
        if target_healthy is None:
            key = "liveness_ok" if probe == "liveness" else "readiness_ok"
            target_healthy = not current[key]

        updated = state.set_probe(probe, bool(target_healthy))
        meta = get_pod_metadata(role, state.request_count)
        return jsonify({"pod_name": meta["pod_name"], **updated})
