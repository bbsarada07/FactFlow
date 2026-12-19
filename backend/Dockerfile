# FactFlow API (FastAPI). Built and run by deploy/oracle/docker-compose.yml.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface

# tesseract: screenshot text when Gemini is unavailable; libglib: OpenCV (QR codes in images)
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
# CPU-only PyTorch for the knowledge-base embeddings (no GPU on the server)
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# Download the embedding model at build time, so the first fact check does not wait for it
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .
RUN useradd --uid 10001 --create-home app && chown -R app:app /app
USER app

EXPOSE 8000
# Only the website container reaches this port (no published ports), so the forwarded visitor address can be trusted.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
