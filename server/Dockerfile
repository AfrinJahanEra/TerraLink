# One image for the API and the worker (docker-compose.yml starts it two ways). Build from the server/ folder.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# rasterio's wheel carries its own GDAL but uses the system's libexpat, which the slim image leaves out. Without it the
# API stops at start-up, because the satellite routes import rasterio.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

# Packages first, so a code change does not reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Only the application. Model weights are mounted at /app/models (docker-compose.yml), never baked into the image.
COPY app ./app

# Do not run as root. The photo folder is made here so a fresh named volume mounted on it is writable by that user.
RUN useradd --create-home --uid 10001 terralink && mkdir -p /app/storage && chown terralink /app/storage
USER terralink

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/ready', timeout=4)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
