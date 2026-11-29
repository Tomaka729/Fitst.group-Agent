# Integrated ledger workbench: NiceGUI frontend + FastAPI backend in one image.
FROM python:3.12-slim

ARG TZ=Asia/Shanghai
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=${TZ} \
    HOME=/home/appuser \
    FINANCE_DB_PATH=/app/data/finance.db \
    BACKEND_BASE_URL=http://127.0.0.1:8001 \
    BACKEND_USE_STATS=1 \
    BACKEND_USE_CHAT=1 \
    BACKEND_USE_OCR=1

# tzdata for logs, g++ for the pybind11 C++ statistics extension.
# Host proxy variables are unset: a host-local proxy address is not reachable
# from inside a build container and would break package installation.
RUN env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
        apt-get update \
    && env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
        apt-get install -y --no-install-recommends tzdata g++ \
    && ln -snf "/usr/share/zoneinfo/${TZ}" /etc/localtime \
    && echo "${TZ}" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependency layer + C++ extension. Build the extension before copying app code
# so it stays cached when only Python files change.
COPY requirements.txt pyproject.toml setup.py statistics.cpp ./
RUN env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
        python -m pip install --no-cache-dir -r requirements.txt \
    && python setup.py build_ext --inplace

# Application modules: frontend, adapter, deterministic demo data,
# SQLite layer, backend services and the OCR/ASR module.
COPY app.py backend.py categories.py demo_data.py database_manager.py db_init.py run_all.py ./
COPY fastapi_backend ./fastapi_backend
COPY OCR ./OCR

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app /app/data
USER appuser

# finance.db lives here; mount a host volume to keep data across container rebuilds.
VOLUME ["/app/data"]

# 8080 = NiceGUI workbench, 8001 = FastAPI REST/OCR endpoints.
EXPOSE 8080 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/', timeout=3).read(1); urllib.request.urlopen('http://127.0.0.1:8001/', timeout=3).read(1)"

CMD ["python", "run_all.py"]
