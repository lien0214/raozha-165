# GPU 映像：模型不放進映像，執行時掛載到 /models（RAOZHA_ASR_MODEL_PATH=/models/breeze-26）
FROM nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PYTHON=3.12 UV_PYTHON_INSTALL_DIR=/opt/python
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
EXPOSE 8100
CMD ["uv", "run", "--no-sync", "uvicorn", "raozha_asr.main:app", "--host", "0.0.0.0", "--port", "8100"]
