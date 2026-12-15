FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV DATABASE_PATH=/app/data/tg_finder.db
ENV PYTHONUNBUFFERED=1
RUN mkdir -p /app/data
EXPOSE 8000
CMD ["sh", "-c", "(sleep 30; while true; do echo 'Collector started'; if [ \"$ENABLE_V7\" = 1 ]; then python keyword_discovery.py; python collector_v7.py && python resource_health.py; else python collector.py; fi; echo 'Collector finished'; sleep 1800; done) & (sleep 60; while true; do python backup.py; sleep 86400; done) & if [ -n \"$BOT_TOKEN\" ]; then python supervisor.py python bot.py & fi; exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
# Enable collector deployment
