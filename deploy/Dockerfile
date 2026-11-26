# AetherGuard Core + PWA in un'unica immagine (amd64 / arm64 per Raspberry Pi 5).
# Build dalla root del repo:  docker build -f deploy/Dockerfile -t aetherguard .
# Con Laya (modello decisionale locale, ~2 GB in più):  --build-arg WITH_LAYA=1

FROM node:22-slim AS app
WORKDIR /app
COPY app/package.json app/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app/ ./
RUN npm run build

FROM python:3.14-slim
ARG WITH_LAYA=0
ENV PYTHONUNBUFFERED=1 USE_TF=0
WORKDIR /srv/server
COPY server/pyproject.toml ./
COPY server/aetherguard ./aetherguard
RUN pip install --no-cache-dir . \
 && if [ "$WITH_LAYA" = "1" ]; then pip install --no-cache-dir ".[laya]"; fi
COPY --from=app /app/dist /srv/app/dist
VOLUME ["/srv/server/data"]
EXPOSE 8700
CMD ["aetherguard", "-c", "/srv/server/config.toml"]
