# Etapa 1: constrói a console
FROM node:24-alpine AS console
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
COPY api/lynx_api/estatico /api/lynx_api/estatico
RUN npm run construir

# Etapa 2: API, que também serve a console
FROM python:3.12-slim
WORKDIR /app
# DejaVu: fonte com acento e boa cobertura para o PDF dos relatórios.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 lynx
COPY api/ ./
COPY --from=console /api/lynx_api/estatico/console ./lynx_api/estatico/console
RUN pip install --no-cache-dir .
USER lynx
EXPOSE 8700
CMD ["uvicorn", "lynx_api.app:app", "--host", "0.0.0.0", "--port", "8700", "--proxy-headers"]
