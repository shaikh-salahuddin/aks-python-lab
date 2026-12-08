"""Convenience root entrypoint for `python app.py` and Azure App Service auto-detection."""

from __future__ import annotations

import os

from wsgi import app

if __name__ == "__main__":
    default_port = "5000" if os.getenv("APP_ROLE", "web").lower() == "api" else "8000"
    port = int(os.getenv("PORT", os.getenv("WEBSITES_PORT", default_port)))
    app.run(host="0.0.0.0", port=port)
