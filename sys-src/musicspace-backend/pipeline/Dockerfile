FROM python:3.12-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

ADD . /app

RUN uv sync --package pipeline --no-dev

RUN chmod +x /app/pipeline/entrypoint.sh

CMD ["/app/pipeline/entrypoint.sh"]
