FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium
COPY app.py ./
COPY handlers ./handlers
RUN mkdir -p /data/ai-sites
ENV PYTHONUNBUFFERED=1
EXPOSE 7070
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7070", "--limit-concurrency", "50"]
