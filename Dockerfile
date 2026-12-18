FROM node:22-bookworm-slim AS frontend-build
WORKDIR /app/web/frontend
COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci
COPY web/frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend:/app \
    QS_DB=/data/queue.db \
    PORT=8000

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt /tmp/backend-requirements.txt
COPY ml/requirements-triage.txt /tmp/ml-triage-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/backend-requirements.txt -r /tmp/ml-triage-requirements.txt

COPY backend/ /app/backend/
COPY ml/ /app/ml/
COPY web/baseline/ /app/web/baseline/
COPY web/data/ /app/web/data/
COPY --from=frontend-build /app/web/frontend/dist/ /app/web/frontend/dist/

RUN mkdir -p /data && python -m ml.train && python -m ml.triage_train

WORKDIR /app/backend
EXPOSE 8000
VOLUME ["/data"]
CMD ["sh", "-c", "python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
