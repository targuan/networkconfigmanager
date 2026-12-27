FROM node:22-alpine AS frontend-build
WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm install

COPY frontend/ .
RUN npm run build -- --configuration production

FROM python:3.12-slim AS backend-static
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/backend

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
RUN DJANGO_USE_SQLITE=1 python manage.py collectstatic --noinput

FROM nginx:1.27-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend-build /app/frontend/dist/networkconfigmanager-ui/browser /usr/share/nginx/html
COPY --from=backend-static /app/backend/staticfiles /usr/share/nginx/static
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
