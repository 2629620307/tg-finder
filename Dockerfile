FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV DATABASE_PATH=/app/data/tg_finder.db
ENV PYTHONUNBUFFERED=1
RUN mkdir -p /app/data
EXPOSE 8000
CMD ["sh", "-c", "(sleep 30; while true; do echo 'Collector started'; python collector.py; echo 'Collector finished'; sleep 1800; done) & exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
# Enable collector deployment
