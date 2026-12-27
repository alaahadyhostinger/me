# me.alaahady.com hologram card platform (Django + gunicorn). Runs with docker-compose.yml (adds PostgreSQL).
# The old static single-page version is kept as Dockerfile.static.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MEDIA_ROOT=/data/media PORT=8000

# ffmpeg converts uploaded videos (H.264/AAC, faststart) so they start instantly on phones.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ /app/
COPY media/alaa/ /app/seed/alaa/
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput -v0

RUN useradd --uid 10001 --create-home app && mkdir -p /data/media && chown -R app /data /app
USER app
VOLUME ["/data/media"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"

CMD ["sh", "/app/entrypoint.sh"]
