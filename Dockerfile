FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock README.md AGENTS.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY db ./db
COPY prompts ./prompts
COPY contracts ./contracts
COPY data ./data
COPY docs ./docs
COPY reports ./reports

EXPOSE 10000

CMD ["sh", "-c", "if [ -n \"$AMP_CA_CERT_B64\" ]; then python3 -c \"import base64, os, pathlib; pathlib.Path('/tmp/amp-ca.crt').write_bytes(base64.b64decode(os.environ['AMP_CA_CERT_B64']))\"; fi && exec uv run --no-sync uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
