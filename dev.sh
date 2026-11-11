#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

exec python -m uvicorn backend.app.main:app \
    --reload \
    --env-file .env