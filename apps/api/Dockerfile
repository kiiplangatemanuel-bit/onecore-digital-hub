FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Import the full FastAPI app at build time to catch missing runtime annotations/imports.
RUN RENDER=false python -c "from app.main import app"
# Validate that the Alembic revision graph is packaged in the production image.
RUN alembic -c /app/alembic.ini heads
RUN mkdir -p /app/data \
    && useradd --system --uid 10001 --create-home onecore \
    && chown -R onecore:onecore /app
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os, urllib.request; port=os.getenv('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/ready', timeout=3).read()" || exit 1
CMD ["sh", "-c", "alembic -c /app/alembic.ini upgrade heads && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-127.0.0.1}"]
