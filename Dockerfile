FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 APP_ENV=production
RUN useradd -m app && mkdir /data && chown app /data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER app
CMD gunicorn app:app -b 0.0.0.0:${PORT:-10000} -k gthread -w ${WEB_CONCURRENCY:-3} --threads 16 --keep-alive 5 --timeout 30 --max-requests 5000 --max-requests-jitter 500 --access-logfile -
