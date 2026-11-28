FROM node:22.23.4-alpine@sha256:fe4f6d74e20370acb04ad889077d14d0f64a9c8ea6a42bc60cddf1e844699914 AS frontend
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.12.15-slim-trixie@sha256:a0f57064cbdcd6285fa45f51237ab0b35ea8ebaed06a1f5973e89e19dfb86704
WORKDIR /app
ARG APP_VERSION=0.1.0
ARG APP_BUILD_SHA=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Kuala_Lumpur DB_TYPE=sqlite SQLITE_PATH=/data/lifecycle.db APP_VERSION=${APP_VERSION} APP_BUILD_SHA=${APP_BUILD_SHA}
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends nginx ca-certificates && rm -rf /var/lib/apt/lists/* && mkdir /data
COPY backend/requirements*.txt /app/backend/
RUN pip install --no-cache-dir -r backend/requirements-lock.txt && pip check
COPY backend /app/backend
COPY --from=frontend /frontend/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY docker-entrypoint.sh /entrypoint.sh
RUN rm -f /etc/nginx/sites-enabled/default && sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh
EXPOSE 80
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1/api/health', timeout=4)"
ENTRYPOINT ["/entrypoint.sh"]
