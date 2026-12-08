"""WSGI entrypoint for Gunicorn, Azure App Service, and container deployments."""

from __future__ import annotations

import os

from app.api import create_api_app
from app.web import create_web_app

role = os.getenv("APP_ROLE", "web").strip().lower()
app = create_api_app() if role == "api" else create_web_app()
