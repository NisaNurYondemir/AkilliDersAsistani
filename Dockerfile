# İnternette yayın için tek kapsayıcı: web uygulaması derlenir, FastAPI hem onu hem API'yi yayınlar.
FROM node:22-slim AS web
WORKDIR /app
COPY app/package.json app/package-lock.json ./
RUN npm ci
COPY app/ ./
ENV EXPO_NO_TELEMETRY=1
RUN npx expo export -p web

FROM python:3.13-slim
WORKDIR /srv/server
COPY server/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server/ ./
COPY db/ /srv/db/
COPY --from=web /app/dist /srv/app/dist
ENV PYTHONUNBUFFERED=1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
