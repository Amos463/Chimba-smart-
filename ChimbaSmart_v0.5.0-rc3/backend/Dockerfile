FROM python:3.12-slim
# fonts-dejavu-core: python:slim ships no fonts, so WeasyPrint PDFs would render without readable text.
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 chimba \
    && mkdir -p /app/data/attachments && chown -R chimba:chimba /app
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=chimba:chimba backend/app ./app
COPY --chown=chimba:chimba backend/migrations ./migrations
COPY --chown=chimba:chimba backend/alembic.ini .
COPY --chown=chimba:chimba frontend ./frontend
USER chimba
ENV PYTHONUNBUFFERED=1 FORWARDED_ALLOW_IPS=127.0.0.1
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
# --proxy-headers: behind Caddy/nginx the real client IP is needed for the login rate limit.
CMD ["sh","-c","alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\""]
