"""Backend Microservice API Pod for AKS ClusterIP & service discovery demos."""

from __future__ import annotations

import os
import socket

from flask import Flask, jsonify, request

from app.common import RuntimeState, get_pod_metadata
from app.probes import register_probe_routes


def create_api_app() -> Flask:
    app = Flask(__name__)
    state = RuntimeState(initial_note_source=os.getenv("POD_NAME", socket.gethostname()))
    register_probe_routes(app, state, role="api")

    @app.get("/")
    def index():
        count = state.increment_requests()
        return jsonify(
            {
                "service": "aks-python-api",
                "message": "Backend API Pod is running",
                "pod": get_pod_metadata("api", count),
                "endpoints": ["/api/telemetry", "/api/notes", "/api/heartbeat", "/healthz", "/readyz"],
            }
        )

    @app.get("/api/telemetry")
    def telemetry():
        count = state.increment_requests()
        return jsonify(
            {
                "pod": get_pod_metadata("api", count),
                "probes": state.get_probes(),
                "workers": state.get_workers(),
                "note_count": len(state.get_notes()),
            }
        )

    @app.route("/api/notes", methods=["GET", "POST"])
    def notes():
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            message = str(body.get("message", "")).strip()
            if not message:
                return jsonify({"error": "message is required"}), 400
            meta = get_pod_metadata("api", state.request_count)
            author = str(body.get("author", "")).strip() or meta["pod_name"]
            entry = state.add_note(author=f"{author} (via {meta['pod_name']})", message=message)
            return jsonify({"created": entry, "served_by": meta["pod_name"]}), 201

        meta = get_pod_metadata("api", state.request_count)
        return jsonify({"notes": state.get_notes(), "served_by": meta["pod_name"]})

    @app.post("/api/heartbeat")
    def heartbeat():
        payload = request.get_json(silent=True) or {}
        state.record_worker_heartbeat(payload)
        meta = get_pod_metadata("api", state.request_count)
        return jsonify({"status": "accepted", "api_pod": meta["pod_name"]})

    return app


app = create_api_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
