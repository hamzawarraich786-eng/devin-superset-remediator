FROM docker.io/library/python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ ./src/

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir .

ENV PYTHONPATH=/app/src

RUN mkdir -p /app/reports

CMD ["python", "-m", "remediator.main"]
