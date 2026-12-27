FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser && mkdir -p uploads chroma_db && chown -R appuser /app
USER appuser

EXPOSE 5000

# One worker: the background scheduler and Chroma's on-disk store live in this process.
# Threads handle concurrent requests. Never use `flask run` (the dev server) here.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", "--timeout", "120", "server:app"]
