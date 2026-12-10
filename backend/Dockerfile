# Built from the repository root (it needs openapi/): docker build -f backend/Dockerfile .
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENAPI_PATH=/app/openapi/address-api.yaml
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY openapi ./openapi
RUN useradd --system --uid 10001 api
USER api
EXPOSE 3001
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:3001/api/status', timeout=4).status == 200 else 1)"]
# Behind a TLS reverse proxy: its X-Forwarded-* headers are trusted from FORWARDED_ALLOW_IPS.
CMD ["sh", "-c", "exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 3001 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
