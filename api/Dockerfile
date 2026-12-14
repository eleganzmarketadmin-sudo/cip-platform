FROM python:3.12-slim

WORKDIR /app

# poppler-utils (pdftotext/pdftoppm/pdfinfo) + tesseract-ocr (fra) : requis par
# app/ingestion.py pour extraire automatiquement le texte de chaque nouveau
# texte réglementaire téléversé (PDF numérique OU scanné), selon la méthode
# validée manuellement le 14/12/2026 sur le corpus BCC (105 PDF).
RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils tesseract-ocr tesseract-ocr-fra \
    && rm -rf /var/lib/apt/lists/*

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
