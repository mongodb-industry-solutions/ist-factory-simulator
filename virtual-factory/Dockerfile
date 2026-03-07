FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV UV_LINK_MODE=copy
ENV PYTHONPATH=/app/src

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY pyproject.toml ./
COPY README.md ./
COPY .env.example ./
COPY src ./src

RUN uv sync --no-dev

EXPOSE 5050

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "5050"]
