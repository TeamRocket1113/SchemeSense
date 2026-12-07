# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10

WORKDIR /app

# torch (CPU) in its own layer: it is the largest download and rarely changes.
# The pip cache mount keeps downloaded wheels across builds, so an interrupted build resumes.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu

# Install dependencies before copying code so code edits do not invalidate this layer.
COPY pyproject.toml ./
RUN --mount=type=cache,target=/root/.cache/pip \
    mkdir app && touch app/__init__.py \
 && pip install ".[dev,embed]" \
 && pip uninstall -y schemesense-backend \
 && rm -rf app build *.egg-info

COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
