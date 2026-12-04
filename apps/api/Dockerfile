# build context = repo 根目錄（docker build -f apps/api/Dockerfile .），因為要一起打包 apps/common 與 apps/agent
FROM python:3.15-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /repo/apps/api
COPY apps/common /repo/apps/common
COPY apps/agent /repo/apps/agent
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/api/src ./src
RUN uv sync --frozen --no-dev
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "raozha_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
