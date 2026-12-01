FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MAX_CACHED_AI_MODELS=1

WORKDIR /app

# Dependensi sistem minimal untuk Pillow dan psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Install PyTorch CPU terlebih dahulu agar pip tidak mengunduh wheel CUDA (~2.5 GB)
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r /app/backend/requirements.txt

# Salin backend dan hanya aset inferensi model (bukan dataset)
COPY backend /app/backend
COPY Model/braintumor/brain_tumor_model.pt Model/braintumor/brain_tumor_model_metadata.json Model/braintumor/predictor.py /app/Model/braintumor/
COPY Model/bonecancer/bone_cancer_model.pt Model/bonecancer/bone_cancer_model_metadata.json Model/bonecancer/predictor.py /app/Model/bonecancer/
COPY Model/lungpneumonia/pneumonia_model.pt Model/lungpneumonia/pneumonia_model_metadata.json Model/lungpneumonia/predictor.py /app/Model/lungpneumonia/

RUN mkdir -p /app/backend/uploads/images /app/backend/uploads/drafts

WORKDIR /app/backend

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
