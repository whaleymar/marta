# syntax=docker/dockerfile:1

# ---- build the frontend ---------------------------------------------------
FROM node:22-alpine AS frontend

# Nothing about the mount point enters the build: vite.config.js uses a relative
# base, so this bundle works at any path.  The backend picks the path at runtime.
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- runtime --------------------------------------------------------------
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
ENV PATH="/app/backend/.venv/bin:$PATH"

COPY backend/ ./
# main.py looks for the built frontend at <repo>/frontend/dist -- one level above
# the backend package -- and mounts it at "/" when it finds it.
COPY --from=frontend /build/dist /app/frontend/dist

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000
# --proxy-headers so the app sees the real scheme and client through Caddy.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*"]
