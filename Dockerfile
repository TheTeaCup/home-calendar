FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --home-dir /data calendar \
    && install -d -o calendar -m 700 /data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY app.py board.py ecowitt.py flights.py ./
COPY templates/ templates/
COPY static/ static/
COPY deploy/gunicorn.conf.py deploy/
ENV HOUSE_DATA=/data PYTHONDONTWRITEBYTECODE=1
USER calendar
CMD ["gunicorn","-c","deploy/gunicorn.conf.py","--bind","0.0.0.0:18743","app:app"]
