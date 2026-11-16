FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir Flask gunicorn
# Production defaults: code runner OFF (it is not a sandbox), secure cookies, India time for reminders.
ENV ENABLE_CODE_RUNNER=0 COOKIE_SECURE=1 TZ=Asia/Kolkata TRACKER_DB=/data/tracker.db SEED_DEMO=0
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "gunicorn -w 1 --threads 4 -b 0.0.0.0:${PORT:-8000} wsgi:application"]
