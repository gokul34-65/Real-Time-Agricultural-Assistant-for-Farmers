FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements_api.txt .
RUN pip install --no-cache-dir -r requirements_api.txt

COPY app.py .
COPY rag_pipeline_ollama.py .

RUN mkdir -p knowledge_base

EXPOSE 8000

CMD ["python", "app.py"]
