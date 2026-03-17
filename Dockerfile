FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 6380

# Volume for AOF persistence across container restarts
VOLUME ["/app/data"]

ENV PYROCACHE_AOF_PATH=/app/data/pyrocache.aof
ENV PYROCACHE_HOST=0.0.0.0

CMD ["python", "server.py"]
