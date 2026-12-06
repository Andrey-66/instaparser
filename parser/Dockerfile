FROM python:3.11-slim-bookworm

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ffmpeg \
        chromium-driver \
        chromium \
        libsm6 \
        libxext6 \
        libgl1-mesa-glx \
        xvfb \
        x11vnc \
        novnc \
        websockify \
        openssl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /content && ln -sf /content /app/content

CMD ["python", "run.py"]
