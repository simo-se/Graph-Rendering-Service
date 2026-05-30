# Usa un'immagine leggera di Python
FROM python:3.11-slim

# Installiamo solo le librerie necessarie per Matplotlib e la gestione PNG
RUN apt-get update && apt-get install -y \
    libpng-dev \
    libfreetype6-dev \
    --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Cartella di lavoro nel container
WORKDIR /app

# Copia e installa i requisiti
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia il codice e i certificati del database
COPY ./app ./app
COPY ./oracle_wallet ./oracle_wallet

# Esponiamo la porta 8000
EXPOSE 8000

# Comando per avviare l'API
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
