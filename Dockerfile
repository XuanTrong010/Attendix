FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/attendance.sqlite3 \
    FRONTEND_DIST=/app/frontend/dist \
    FACE_DETECTOR_PATH=/app/ai_engine/models/face_detection_yunet_2023mar.onnx \
    FACE_RECOGNIZER_PATH=/app/ai_engine/models/face_recognition_sface_2021dec.onnx \
    FACE_PAD_V2_PATH=/app/ai_engine/models/MiniFASNetV2.onnx \
    FACE_PAD_V1SE_PATH=/app/ai_engine/models/MiniFASNetV1SE.onnx \
    ADMIN_COOKIE_SECURE=1 AI_CPU_THREADS=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt /tmp/backend-requirements.txt
COPY ai_engine/requirements.txt /tmp/ai-requirements.txt
RUN pip install --no-cache-dir -r /tmp/backend-requirements.txt -r /tmp/ai-requirements.txt
COPY backend/app/ backend/app/
COPY ai_engine/*.py ai_engine/
RUN python -m ai_engine.fetch_models --directory /app/ai_engine/models
COPY --from=frontend /build/frontend/dist /app/frontend/dist
# Railway supplies the mounted /data volume and PORT at runtime, never at build time.
EXPOSE 8080
CMD ["python", "-m", "backend.app.production"]
