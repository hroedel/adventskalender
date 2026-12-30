FROM debian:trixie-slim

# Dieselben Pakete wie bei der Installation ohne Docker, daher ohne Compiler.
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-flask python3-waitress python3-spidev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY run.py ./
COPY ledapp ledapp

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATE_DIRECTORY=/data
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python3", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/', timeout=4)"]

ENTRYPOINT ["python3", "run.py"]
CMD ["--output", "spi"]
