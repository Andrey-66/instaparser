FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium chromium-driver ffmpeg ca-certificates fonts-liberation \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir selenium==4.41.0 requests==2.32.5
WORKDIR /probe
COPY probe.py .
ENTRYPOINT ["python", "-u", "probe.py"]
