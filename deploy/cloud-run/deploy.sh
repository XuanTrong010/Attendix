#!/usr/bin/env bash
# Deploy Attendix to Google Cloud Run in parallel with Railway (zero Railway impact).
set -euo pipefail

PROJECT_ID="${1:?Usage: ./deploy/cloud-run/deploy.sh <PROJECT_ID> [REGION] [SERVICE_NAME]}"
REGION="${2:-asia-southeast1}"
SERVICE_NAME="${3:-attendix-cloudrun}"
ADMIN_USERNAME="${ADMIN_USERNAME:-attendix-cr-admin}"
AR_REPO="attendix"
BUCKET_NAME="$(echo "${PROJECT_ID}" | tr '[:upper:]' '[:lower:]')-attendix-cloudrun-data"
SA_NAME="attendix-cloudrun-sa"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
FACE_KEY_SECRET="attendix-cloudrun-face-data-key"
ADMIN_HASH_SECRET="attendix-cloudrun-admin-password-hash"

command -v gcloud >/dev/null 2>&1 || { echo "gcloud CLI is not installed."; exit 1; }
gcloud config set project "${PROJECT_ID}" >/dev/null

echo "==> 1. Enabling required Google Cloud APIs..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com storage.googleapis.com --project="${PROJECT_ID}"

echo "==> 2. Creating Artifact Registry repo, dedicated Service Account & private GCS Bucket (${BUCKET_NAME})..."
gcloud artifacts repositories describe "${AR_REPO}" --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud artifacts repositories create "${AR_REPO}" --repository-format=docker --location="${REGION}" --project="${PROJECT_ID}"

gcloud iam service-accounts describe "${SA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "${SA_NAME}" --display-name="Attendix Cloud Run Runtime" --project="${PROJECT_ID}"

gcloud storage buckets describe "gs://${BUCKET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1 || {
  gcloud storage buckets create "gs://${BUCKET_NAME}" --location="${REGION}" --uniform-bucket-level-access --public-access-prevention --project="${PROJECT_ID}"
  gcloud storage buckets update "gs://${BUCKET_NAME}" --versioning --project="${PROJECT_ID}"
}
gcloud storage buckets add-iam-policy-binding "gs://${BUCKET_NAME}" --member="serviceAccount:${SA_EMAIL}" --role="roles/storage.objectAdmin" >/dev/null

echo "==> 3. Provisioning isolated Secret Manager keys (separate from Railway)..."
if ! gcloud secrets describe "${FACE_KEY_SECRET}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  python3 -c "import secrets; print(secrets.token_hex(32), end='')" | \
    gcloud secrets create "${FACE_KEY_SECRET}" --data-file=- --replication-policy="automatic" --project="${PROJECT_ID}"
fi
gcloud secrets add-iam-policy-binding "${FACE_KEY_SECRET}" --member="serviceAccount:${SA_EMAIL}" --role="roles/secretmanager.secretAccessor" --project="${PROJECT_ID}" >/dev/null

if ! gcloud secrets describe "${ADMIN_HASH_SECRET}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  read -r -s -p "Enter NEW Cloud Run Admin password (min 12 chars, do NOT reuse Railway password): " ADMIN_PASS
  echo ""
  [ "${#ADMIN_PASS}" -ge 12 ] || { echo "Password must be at least 12 characters."; exit 1; }
  ATTENDIX_TMP_ADMIN_PASS="${ADMIN_PASS}" python3 -c "import os; from backend.app.security import hash_password; print(hash_password(os.environ['ATTENDIX_TMP_ADMIN_PASS']), end='')" | \
    gcloud secrets create "${ADMIN_HASH_SECRET}" --data-file=- --replication-policy="automatic" --project="${PROJECT_ID}"
  unset ADMIN_PASS
fi
gcloud secrets add-iam-policy-binding "${ADMIN_HASH_SECRET}" --member="serviceAccount:${SA_EMAIL}" --role="roles/secretmanager.secretAccessor" --project="${PROJECT_ID}" >/dev/null

echo "==> 4. Building Docker image via Cloud Build..."
TAG="$(git rev-parse --short HEAD)"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/attendix-app:${TAG}"
gcloud builds submit --config=cloudbuild.yaml --substitutions="_REGION=${REGION},_AR_REPO=${AR_REPO},_IMAGE_NAME=attendix-app,_TAG=${TAG}" --project="${PROJECT_ID}"

echo "==> 5. Deploying to Cloud Run (max-instances=1, 2 vCPU, 2 GiB, GCS FUSE /data)..."
gcloud run deploy "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --image="${IMAGE_URI}" \
  --service-account="${SA_EMAIL}" \
  --execution-environment=gen2 \
  --cpu=2 --memory=2Gi \
  --min-instances=0 --max-instances=1 \
  --concurrency=20 --timeout=3600 \
  --session-affinity --cpu-boost --no-cpu-throttling \
  --allow-unauthenticated \
  --add-volume="name=attendix-data,type=cloud-storage,bucket=${BUCKET_NAME},mount-options=implicit-dirs" \
  --add-volume-mount="volume=attendix-data,mount-path=/data" \
  --set-env-vars="DATA_VOLUME_MOUNT_PATH=/data,DATABASE_PATH=/data/attendance.sqlite3,STORAGE_LOCK_MODE=cloud_run_single_instance,CLOUD_RUN_ALLOW_ASSIGNED_HOST=1,ADMIN_USERNAME=${ADMIN_USERNAME},ADMIN_COOKIE_SECURE=1,AI_CPU_THREADS=2,LIVENESS_ENABLED=true,LIVENESS_MODE=enforced,PASSIVE_LIVENESS_ENABLED=true,ACTIVE_LIVENESS_ENABLED=true,REMOTE_VISION_ENABLED=true" \
  --set-secrets="FACE_DATA_KEY=${FACE_KEY_SECRET}:latest,ADMIN_PASSWORD_HASH=${ADMIN_HASH_SECRET}:latest"

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --region="${REGION}" --project="${PROJECT_ID}" --format='value(status.url)')"
ASSIGNED_HOST="$(echo "${SERVICE_URL}" | sed -E 's|^https?://||; s|/.*$||')"

echo "==> 6. Pinning PUBLIC_HOSTNAME=${ASSIGNED_HOST} and disabling bootstrap host mode..."
gcloud run services update "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --update-env-vars="PUBLIC_HOSTNAME=${ASSIGNED_HOST},CLOUD_RUN_ALLOW_ASSIGNED_HOST=0"

echo ""
echo "DEPLOYED SUCCESSFULLY!"
echo "Cloud Run URL : ${SERVICE_URL}"
echo "Health check  : ${SERVICE_URL}/api/health"
echo "Liveness check: ${SERVICE_URL}/api/liveness/public-status"
echo "GCS Bucket    : gs://${BUCKET_NAME} (isolated from Railway)"
