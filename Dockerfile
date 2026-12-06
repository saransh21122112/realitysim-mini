FROM node:22-slim AS interface
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# Python 3.13: the optional Turso driver (libSQL) has no build for 3.14 yet. That driver also has no prebuilt Linux ARM version,
# so it is off by default: build with  --build-arg WITH_TURSO=1 --platform linux/amd64  to include it.
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt requirements-turso.txt ./
ARG WITH_TURSO=0
RUN pip install -r requirements.txt && { [ "$WITH_TURSO" = "0" ] || pip install --only-binary :all: -r requirements-turso.txt; }
COPY backend backend
COPY --from=interface /ui/dist frontend/dist
COPY simulation_engine simulation_engine
COPY domains domains
RUN useradd -m sim && mkdir -p data && chown sim data
USER sim
EXPOSE 8000
# /api/health answers without signing in and says only ok or degraded
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
