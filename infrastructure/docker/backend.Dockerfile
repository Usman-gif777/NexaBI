# Build context: the repository root.  Builds the web app, then serves it from the backend (same origin).
FROM node:22-slim AS web
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/web
ENV STATIC_DIR=/app/web ENVIRONMENT=production UPLOAD_DIR=/data/uploads BACKUP_DIR=/data/backups
RUN useradd -m nexabi && mkdir -p /data && chown -R nexabi /data
USER nexabi
EXPOSE 8000
# ONE worker: migrations run at start-up and rate limiters/metrics are per process.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log"]
