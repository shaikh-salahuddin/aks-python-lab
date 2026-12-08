"""Dynamic Web Dashboard Pod for AKS, Azure App Service, Docker, and Local runs."""

from __future__ import annotations

import os
import socket

from flask import Flask, jsonify, render_template, request

from app.common import RuntimeState, get_pod_metadata, http_json, run_cpu_burn
from app.probes import register_probe_routes


def _get_client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def create_web_app() -> Flask:
    app = Flask(__name__, template_folder="templates")
    state = RuntimeState(initial_note_source=os.getenv("POD_NAME", socket.gethostname()))
    register_probe_routes(app, state, role="web")

    @app.get("/")
    def home():
        count = state.increment_requests()
        meta = get_pod_metadata("web", count)
        probes = state.get_probes()

        backend_result = None
        if meta["backend_api_url"]:
            ok, data = http_json(f"{meta['backend_api_url']}/api/telemetry")
            backend_result = {"connected": ok, "data": data}

        return render_template(
            "index.html",
            meta=meta,
            probes=probes,
            client_ip=_get_client_ip(),
            backend=backend_result,
            request_headers=dict(list(request.headers.items())[:10]),
        )

    @app.get("/api/info")
    def api_info():
        count = state.increment_requests()
        meta = get_pod_metadata("web", count)
        return jsonify(
            {
                "pod": meta,
                "probes": state.get_probes(),
                "client_ip": _get_client_ip(),
                "headers": dict(request.headers),
            }
        )

    @app.get("/api/backend-ping")
    def backend_ping():
        meta = get_pod_metadata("web", state.request_count)
        if not meta["backend_api_url"]:
            return jsonify({"configured": False, "results": []})

        pings = max(1, min(int(request.args.get("count", "5")), 10))
        results = []
        for idx in range(pings):
            ok, data = http_json(f"{meta['backend_api_url']}/api/telemetry")
            if ok and isinstance(data, dict) and "pod" in data:
                pod = data["pod"]
                results.append(
                    {
                        "seq": idx + 1,
                        "ok": True,
                        "api_pod": pod.get("pod_name"),
                        "api_ip": pod.get("pod_ip"),
                        "api_color": pod.get("pod_color"),
                        "api_hits": pod.get("request_count"),
                        "workers": data.get("workers", []),
                    }
                )
            else:
                results.append({"seq": idx + 1, "ok": False, "error": data})
        return jsonify({"configured": True, "frontend_pod": meta["pod_name"], "results": results})

    @app.post("/api/stress")
    def stress():
        body = request.get_json(silent=True) or {}
        seconds = body.get("seconds", 5)
        result = run_cpu_burn(float(seconds))
        meta = get_pod_metadata("web", state.request_count)
        return jsonify({"pod_name": meta["pod_name"], **result})

    @app.route("/api/notes", methods=["GET", "POST"])
    def notes():
        meta = get_pod_metadata("web", state.request_count)
        api_url = meta["backend_api_url"]

        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            message = str(body.get("message", "")).strip()
            if not message:
                return jsonify({"error": "message is required"}), 400
            author = str(body.get("author", "")).strip() or "user"

            if api_url:
                ok, data = http_json(
                    f"{api_url}/api/notes",
                    method="POST",
                    payload={"author": author, "message": message},
                )
                if ok:
                    return jsonify({"source": "backend-api", **data}), 201

            entry = state.add_note(author=f"{author} (local {meta['pod_name']})", message=message)
            return jsonify({"source": "local-pod", "created": entry}), 201

        if api_url:
            ok, data = http_json(f"{api_url}/api/notes")
            if ok and isinstance(data, dict):
                return jsonify({"source": "backend-api", **data})

        return jsonify({"source": "local-pod", "notes": state.get_notes(), "served_by": meta["pod_name"]})

    return app


app = create_web_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", os.getenv("WEBSITES_PORT", "8000")))
    app.run(host="0.0.0.0", port=port)
