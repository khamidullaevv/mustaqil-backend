FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=mustaqil_backend.settings

# Build-time SECRET_KEY (overridden at runtime via docker-compose env_file)
ARG SECRET_KEY=django-insecure-build-dummy-key-do-not-use-in-production
ENV SECRET_KEY=$SECRET_KEY

WORKDIR /app

# System dependencies for psycopg2 (PostgreSQL)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq-dev \
        gcc \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies (copied first for layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Project code
COPY . .

# Collect static files during build
RUN python manage.py collectstatic --noinput

# Non-root user for running the app
RUN useradd --create-home --shell /bin/bash appuser
RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["gunicorn", "mustaqil_backend.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]