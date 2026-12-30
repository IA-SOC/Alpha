# Backend, agent and local MCP servers in one image. The MCP servers stay as
# subprocesses of the API, same as on a laptop.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CASE_DATABASE_PATH=/data/cases.sqlite3 \
    CONTEXT_DB_PATH=/data/context.sqlite3

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The app user only writes to /data, where compose mounts the volume.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin soc \
    && mkdir /data \
    && chown soc:soc /data
USER soc

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=4)"]

# One worker on purpose: the investigation queue and its locks live in the process.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
