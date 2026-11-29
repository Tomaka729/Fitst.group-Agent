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

# Optional build-time proxy: host-local proxy addresses such as 127.0.0.1 are
# not reachable from the build container. Pass --build-arg BUILD_PROXY=http://host.docker.internal:51773
# when the host requires a proxy. With no build arg the proxy is cleared, which
# is the correct default for a normal network.
ARG BUILD_PROXY=
ENV http_proxy=${BUILD_PROXY} https_proxy=${BUILD_PROXY} \
    HTTP_PROXY=${BUILD_PROXY} HTTPS_PROXY=${BUILD_PROXY}

# Optional pip mirror. Default is the official index; pass e.g.
# --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple to speed up builds.
ARG PIP_INDEX_URL=https://pypi.org/simple

# tzdata for logs, g++ for the pybind11 C++ statistics extension.
# Use a Debian mirror that is reachable both with and without a build proxy.
RUN sed -i 's|http://deb.debian.org|https://mirrors.aliyun.com|g; s|http://security.debian.org|https://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends tzdata g++ \
    && ln -snf "/usr/share/zoneinfo/${TZ}" /etc/localtime \
    && echo "${TZ}" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependency layer + C++ extension. Build the extension before copying app code
# so it stays cached when only Python files change.
COPY requirements.txt pyproject.toml setup.py statistics.cpp ./
RUN python -m pip install --no-cache-dir --index-url "${PIP_INDEX_URL}" -r requirements.txt \
    && python setup.py build_ext --inplace

# Proxy is only needed at build time; do not bake it into the final image.
ENV http_proxy= https_proxy= HTTP_PROXY= HTTPS_PROXY=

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
