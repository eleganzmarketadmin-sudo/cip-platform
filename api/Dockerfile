FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Pas de CIP_DATABASE_URL figée ici : app/config.py lit CIP_DATABASE_URL puis,
# à défaut, DATABASE_URL (fourni par Railway/Render), et retombe sur SQLite en
# local sans variable d'environnement. Une valeur codée en dur ici écraserait
# celle fournie par la plateforme de déploiement.

EXPOSE 8000
# $PORT est fourni par Railway/Render ; 8000 par défaut en local/Docker Compose.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
