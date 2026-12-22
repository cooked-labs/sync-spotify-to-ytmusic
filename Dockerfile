FROM mcr.microsoft.com/playwright/python:v1.52.0-noble

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY scripts/ ./scripts/
COPY log/ ./log/

ENV PYTHONUNBUFFERED=1
ENV CHROME_DEBUG_HOST=host.docker.internal
ENV CHROME_DEBUG_PORT=9222

CMD ["python", "scripts/local/run_sync_with_retry.py"]
