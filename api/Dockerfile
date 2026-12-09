FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/api
RUN useradd --create-home --uid 10001 app
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api/ /srv/api/
COPY rag/ /srv/rag/
RUN mkdir -p media && chown -R app /srv
USER app
EXPOSE 8000
# Migrations puis démarrage ; --proxy-headers pour l'IP réelle derrière l'hébergeur
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
