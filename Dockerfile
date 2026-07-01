# Throughline backend (API + worker) — Python 3.12 + a JRE 17 for the MPXJ importer (org.mpxj via JPype).
# One image serves both the API and the queue worker (different commands; see docker-compose.yml).
FROM python:3.12-slim AS base

# JRE 17 (MPXJ/JPype) + build tools for any wheels that need compiling.
RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-17-jre-headless build-essential \
    && rm -rf /var/lib/apt/lists/*
ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
# Install the engine + the api/import extras (FastAPI, SQLAlchemy, redis, MPXJ/JPype, etc.).
RUN pip install --no-cache-dir ".[api,import]"

COPY deploy/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

EXPOSE 8000
# Default: run migrations-on-boot then serve the API. Override the command for the worker.
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["api"]
