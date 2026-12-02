#!/bin/sh
# Container entrypoint: make sure the requirements data and its embeddings are loaded,
# then serve. Both scripts are safe to re-run on every start (they skip unchanged data).
set -e
python -m scripts.load_requirements
python -m scripts.embed_requirements
exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --proxy-headers --forwarded-allow-ips="*"
