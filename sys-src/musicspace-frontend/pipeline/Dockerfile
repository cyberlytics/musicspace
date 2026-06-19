FROM python:3.12-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1

WORKDIR /app

ADD . /app

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates unzip \
    && curl https://rclone.org/install.sh | bash \
    && apt-get purge -y --auto-remove unzip \
    && rm -rf /var/lib/apt/lists/*

RUN uv sync --no-dev

RUN chmod +x /app/entrypoint.sh

CMD ["/app/entrypoint.sh"]
