# ===== stage1：构建前端静态产物 =====
FROM node:20-alpine AS web-build
WORKDIR /web
COPY web/package*.json ./
RUN npm install --no-audit --no-fund
COPY web/ ./
# vite outDir=../app/static，相对 /web 即 /app/static
RUN npm run build

# ===== stage2：Python 运行时（单进程同时托管 API 与静态前端） =====
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai \
    DATA_ROOT=/data \
    APP_PORT=8080

WORKDIR /app

# sqlite3 CLI 供运维/恢复演练使用；业务快照走 Python sqlite3 .backup API
RUN apt-get update \
    && apt-get install -y --no-install-recommends sqlite3 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY seeds/ ./seeds/
COPY --from=web-build /app/static/ ./app/static/

# 非 root 运行，uid/gid 1000 与宿主机 data 目录属主对齐
RUN groupadd -g 1000 appgroup \
    && useradd -u 1000 -g 1000 -m -s /bin/sh appuser \
    && mkdir -p /data \
    && chown -R 1000:1000 /data /app

USER 1000:1000
EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
