# Single-Stage Production Dockerfile for StokVigil AI FastAPI Backend
# Optimized for 0.1 vCPU / 512 MB Free Tier containers with native C-extensions support

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MALLOC_ARENA_MAX=2 \
    WEB_CONCURRENCY=1 \
    PORT=8080

# Install build dependencies, curl for health checks, and OpenMP runtime for numpy/pandas
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application source code
COPY app ./app

# Expose default Cloud Run / Render port
EXPOSE 8080

# Dynamic single-worker port binding for 512 MB RAM safety
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --timeout-keep-alive 15
