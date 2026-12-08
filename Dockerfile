# Universal Dockerfile (Azure App Service, AKS, ACR, or local `docker build .`)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RUNNING_IN_DOCKER=true \
    APP_ROLE=web \
    PORT=8000

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY wsgi.py app.py ./

RUN useradd --create-home --uid 10001 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; p=os.getenv('PORT', os.getenv('WEBSITES_PORT','8000')); urllib.request.urlopen(f'http://127.0.0.1:{p}/healthz')" || exit 1

CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-${WEBSITES_PORT:-8000}} --workers 2 --threads 4 --access-logfile - wsgi:app"]
