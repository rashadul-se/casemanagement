FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 APP_ENV=production
RUN useradd -m app && mkdir /data && chown app /data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER app
CMD gunicorn app:app --preload -b 0.0.0.0:${PORT:-10000} -w 2 --threads 4 --access-logfile -
