# VisaPath API (Sprints 1-5). Slim image: fits a 512 MB instance such as Render's free plan.
# The Sprint 0 scraping/Celery stack has its own image: Dockerfile.scrapers.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE_PATH=/app/models

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-api.txt .
RUN pip install --upgrade pip && pip install -r requirements-api.txt

# Bake the embedding model into the image so startup needs no download.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('sentence-transformers/all-MiniLM-L6-v2')"

COPY . .

RUN adduser --disabled-password --gecos "" appuser && chown -R appuser:appuser /app && chmod +x start.sh
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -fs "http://localhost:${PORT:-8000}/health" || exit 1

CMD ["./start.sh"]
