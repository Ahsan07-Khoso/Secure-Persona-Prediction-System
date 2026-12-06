# Secure Persona — single-container production image.
# Stage 1 builds the React app; stage 2 builds Python wheels; stage 3 is the slim runtime where
# Gunicorn serves the API and (SERVE_FRONTEND=True) the built SPA from one origin.

# ---------------------------------------------------------------- 1. frontend build
FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi
COPY frontend/ ./
ENV VITE_API_BASE_URL=/api
RUN npm run build

# ---------------------------------------------------------------- 2. python wheels (needs compilers)
FROM python:3.12-slim AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential default-libmysqlclient-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r /tmp/requirements.txt

# ---------------------------------------------------------------- 3. runtime
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    SERVE_FRONTEND=True \
    PROTECTED_FILES_ROOT=/app/data/private_storage \
    PORT=8000
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --create-home --home-dir /app --uid 10001 app
COPY --from=wheels /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels

WORKDIR /app/backend
COPY --chown=app:app backend/ ./
COPY --chown=app:app --from=frontend /src/frontend/dist /app/frontend/dist
COPY --chown=app:app deploy/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod 755 /app/docker-entrypoint.sh \
    && mkdir -p /app/backend/staticfiles /app/data/private_storage \
    && chown app:app /app/backend \
    && chown -R app:app /app/backend/staticfiles /app/data

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/healthz',timeout=4)" || exit 1
ENTRYPOINT ["/app/docker-entrypoint.sh"]
