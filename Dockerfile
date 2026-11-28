# One image: FastAPI serves the API and the built SPA (ADR-0006).

FROM node:26-slim AS frontend
WORKDIR /frontend
RUN npm install --global pnpm@12.15.0
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm exec vite build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1 UV_PROJECT_ENVIRONMENT=/app/.venv
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/ ./
COPY --from=frontend /frontend/dist ./static

# Non-root; /data is the volume with the SQLite file.
RUN useradd --system --uid 10001 fullscope && mkdir /data && chown fullscope /data
USER fullscope
ENV PATH=/app/.venv/bin:$PATH FULLSCOPE_DATA_DIR=/data FULLSCOPE_STATIC_DIR=/app/static
EXPOSE 8080
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn fullscope.main:app --host 0.0.0.0 --port 8080"]
