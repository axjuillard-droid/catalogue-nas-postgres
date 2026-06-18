# ═══════════════════════════════════════════════════════════════════
# Stage 1 : Build React/Vite (utilisé par le Chantier 2 — Frontend)
# Ce stage est ignoré si le dossier frontend/ n'existe pas encore.
# ═══════════════════════════════════════════════════════════════════
FROM node:20-slim AS frontend-builder
WORKDIR /frontend

# Copier uniquement les fichiers de dépendances d'abord (optimisation du cache Docker)
COPY frontend/package*.json ./

# Installer les dépendances Node uniquement si package.json existe
RUN if [ -f package.json ]; then npm ci --prefer-offline; fi

# Copier tout le code frontend et builder
COPY frontend/ ./
RUN if [ -f package.json ] && [ -f vite.config.ts ]; then \
        npm run build && mv /static/dist ./dist; \
    else \
        mkdir -p dist && echo '<!DOCTYPE html><html><body>Frontend not built</body></html>' > dist/index.html; \
    fi

# ═══════════════════════════════════════════════════════════════════
# Stage 2 : Image Python de production (catalog-ui)
# ═══════════════════════════════════════════════════════════════════
FROM python:3.11-slim AS production

# Métadonnées de l'image
LABEL maintainer="NAS Catalog Team"
LABEL description="Interface web du Catalogue Multi-NAS (Flask + Elasticsearch)"
LABEL version="2.0"

# Variables d'environnement configurables via docker-compose / .env
ENV ES_URL="http://elasticsearch:9200" \
    ES_INDEX="nas_catalog" \
    FLASK_ENV="production" \
    PORT="5000" \
    # Gunicorn
    GUNICORN_WORKERS="2" \
    GUNICORN_TIMEOUT="120" \
    # Python
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# ───────────────────────────────────────────────
# Dépendances système
# - poppler-utils : requis par pdf2image (chantier 4 - thumbnails PDF)
# - ffmpeg        : requis pour les thumbnails vidéo (chantier 4)
# - curl          : requis pour le healthcheck
# ───────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils \
        ffmpeg \
        curl \
    && rm -rf /var/lib/apt/lists/*

# ───────────────────────────────────────────────
# Dépendances Python (couche cachée séparément)
# ───────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ───────────────────────────────────────────────
# Code applicatif
# ───────────────────────────────────────────────
COPY app.py .
COPY templates/ templates/

# Copier le build frontend (vient du stage 1)
# En cas de chantier 2 non encore réalisé, la copie est conditionnelle
COPY --from=frontend-builder /frontend/dist/ static/dist/

# ───────────────────────────────────────────────
# Utilisateur non-root (sécurité)
# ───────────────────────────────────────────────
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid appgroup --shell /bin/bash --create-home appuser && \
    # Créer les dossiers de données et donner les droits
    mkdir -p /app/static/dist /reports/snapshots /reports/alerts /reports/thumbnails && \
    chown -R appuser:appgroup /app /reports

USER appuser

# ───────────────────────────────────────────────
# Port et healthcheck
# ───────────────────────────────────────────────
EXPOSE 5000

# Healthcheck : polling sur /api/stats (disponible dès le démarrage Flask)
# Interval : 30s, timeout : 10s, retries : 3, start_period : 15s
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -sf http://localhost:5000/api/stats || exit 1

# ───────────────────────────────────────────────
# Démarrage
# En production : gunicorn (multi-workers, robuste)
# En développement : python app.py (rechargement auto)
# ───────────────────────────────────────────────
CMD if [ "$FLASK_ENV" = "development" ]; then \
        python app.py; \
    else \
        gunicorn \
            --bind 0.0.0.0:${PORT} \
            --workers ${GUNICORN_WORKERS} \
            --timeout ${GUNICORN_TIMEOUT} \
            --access-logfile - \
            --error-logfile - \
            app:app; \
    fi
