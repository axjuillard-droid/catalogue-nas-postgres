FROM python:3.11-slim

WORKDIR /app

# Dépendances d'abord (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code applicatif
COPY app.py .
COPY templates/ templates/

# Port Flask
EXPOSE 5000

# Utilise gunicorn en prod, Flask dev sinon
CMD ["python", "app.py"]
