FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY extractor.py .
COPY stage2_cloud_app ./stage2_cloud_app

EXPOSE 8080

CMD ["sh", "-c", "uvicorn stage2_cloud_app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
