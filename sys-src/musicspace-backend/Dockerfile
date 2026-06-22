FROM python:3.12-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /uvx /bin/

WORKDIR /app

ADD . /app

# install requirements -> pyproject.toml
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ && \
    uv sync && \
    apt-get purge -y --auto-remove gcc g++ && \
    rm -rf /var/lib/apt/lists/*

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
