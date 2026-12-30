FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XTZ_DATA_DIR=/data \
    XTZ_HOST=0.0.0.0 \
    XTZ_PORT=8080 \
    XTZ_DEMO=1

COPY pyproject.toml README.md LICENSE ./
COPY xtz ./xtz

RUN pip install --no-cache-dir .

RUN mkdir -p /data && useradd --create-home --uid 10001 xtz \
    && chown -R xtz:xtz /data /app

USER xtz
EXPOSE 8080
VOLUME ["/data"]

CMD ["xtz"]
