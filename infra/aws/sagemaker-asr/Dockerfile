FROM nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3-pip && rm -rf /var/lib/apt/lists/* \
 && pip3 install --no-cache-dir --break-system-packages "faster-whisper>=1.2" fastapi "uvicorn[standard]" numpy
COPY breeze-26 /opt/ml/breeze-26
COPY server.py /app/server.py
WORKDIR /app
EXPOSE 8080
# SageMaker 會用 `docker run <image> serve` 啟動：忽略參數
ENTRYPOINT ["sh", "-c", "exec uvicorn server:app --host 0.0.0.0 --port 8080", "--"]
