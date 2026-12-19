# Everything in one container, for hosts whose free plan gives you just one.
# Build it from the project root: docker build -f deploy/Dockerfile .
# For your own machine or server, use docker-compose.yml instead. This image believes the
# visitor address it's given, so only run it behind a host's own proxy, as Render does.

FROM node:22-alpine AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 STATIC_DIR=/srv/static
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/alembic.ini .
COPY backend/migrations migrations
COPY backend/app app
COPY deploy/start.sh .
COPY --from=frontend /app/dist static
RUN useradd --create-home jobpulse
USER jobpulse
CMD ["bash", "start.sh"]
