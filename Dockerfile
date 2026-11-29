FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY triage/ triage/
COPY scripts/ scripts/
# Trained artifacts (classifier + retrieval index) are built with `python -m scripts.train`
# before `docker compose up`, and mounted in, so the image stays small.

ENV OLLAMA_URL=http://ollama:11434
EXPOSE 8000
CMD ["uvicorn", "triage.api:app", "--host", "0.0.0.0", "--port", "8000"]
