<#
.SYNOPSIS
  Deploy Attendix to Google Cloud Run in parallel with Railway (zero Railway impact).
.DESCRIPTION
  Provisions an isolated GCS bucket for /data persistence, dedicated Secret Manager keys
  (brand-new FACE_DATA_KEY and ADMIN_PASSWORD_HASH — never reusing Railway secrets),
  builds the container via Cloud Build, deploys Cloud Run (max-instances=1, 2 vCPU, 2 GiB),
  and pins PUBLIC_HOSTNAME to the assigned *.run.app domain.
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [string]$ProjectId,

  [string]$Region = "asia-southeast1",
  [string]$ServiceName = "attendix-cloudrun",
  [string]$AdminUsername = "attendix-cr-admin",
  [string]$BudgetAlertEmail = ""
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
  throw "Google Cloud CLI (gcloud) chua duoc cai dat. Hay cai dat tu https://cloud.google.com/sdk/docs/install va chay 'gcloud auth login'."
}

Write-Host "==> 1. Kiem tra dang nhap Google Cloud va Billing cho project '$ProjectId'..." -ForegroundColor Cyan
$activeAccount = (gcloud auth list --filter="status:ACTIVE" --format="value(account)") | Select-Object -First 1
if (-not $activeAccount) {
  throw "Chua dang nhap gcloud. Hay chay: gcloud auth login"
}
gcloud config set project $ProjectId | Out-Null
$billingEnabled = (gcloud beta billing projects describe $ProjectId --format="value(billingEnabled)" 2>$null)
if ($billingEnabled -ne "True") {
  throw "Project '$ProjectId' chua bat Billing (bat buoc cho Cloud Run & Cloud Build). Hay bat Billing trong Google Cloud Console roi chay lai."
}

Write-Host "==> 2. Bat cac API can thiet..." -ForegroundColor Cyan
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com storage.googleapis.com --project $ProjectId

$arRepo = "attendix"
$bucketName = "$($ProjectId.ToLower())-attendix-cloudrun-data"
$saName = "attendix-cloudrun-sa"
$saEmail = "$saName@$ProjectId.iam.gserviceaccount.com"

Write-Host "==> 3. Tao Artifact Registry repo, Service Account va GCS Bucket rieng '$bucketName'..." -ForegroundColor Cyan
gcloud artifacts repositories describe $arRepo --location=$Region --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  gcloud artifacts repositories create $arRepo --repository-format=docker --location=$Region --project=$ProjectId
}

gcloud iam service-accounts describe $saEmail --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  gcloud iam service-accounts create $saName --display-name="Attendix Cloud Run Runtime" --project=$ProjectId
}

gcloud storage buckets describe "gs://$bucketName" --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  gcloud storage buckets create "gs://$bucketName" --location=$Region --uniform-bucket-level-access --public-access-prevention --project=$ProjectId
  gcloud storage buckets update "gs://$bucketName" --versioning --project=$ProjectId
}
gcloud storage buckets add-iam-policy-binding "gs://$bucketName" --member="serviceAccount:$saEmail" --role="roles/storage.objectAdmin" | Out-Null

Write-Host "==> 4. Tao secrets rieng tren Secret Manager (khong dung chung khoa Railway)..." -ForegroundColor Cyan
$faceKeySecret = "attendix-cloudrun-face-data-key"
$adminHashSecret = "attendix-cloudrun-admin-password-hash"

gcloud secrets describe $faceKeySecret --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  $newKey = python -c "import secrets; print(secrets.token_hex(32), end='')"
  $newKey | gcloud secrets create $faceKeySecret --data-file=- --replication-policy="automatic" --project=$ProjectId
}
gcloud secrets add-iam-policy-binding $faceKeySecret --member="serviceAccount:$saEmail" --role="roles/secretmanager.secretAccessor" --project=$ProjectId | Out-Null

gcloud secrets describe $adminHashSecret --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  $adminPass = Read-Host -Prompt "Nhap mat khau Admin MOI cho moi truong Cloud Run (toi thieu 12 ky tu, KHONG dung lai mat khau Railway)" -AsSecureString
  $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($adminPass)
  try {
    $plainPass = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
  } finally {
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
  }
  if ($plainPass.Length -lt 12) { throw "Mat khau Admin phai co it nhat 12 ky tu." }
  $env:ATTENDIX_TMP_ADMIN_PASS = $plainPass
  $scryptHash = python -c "import os; from backend.app.security import hash_password; print(hash_password(os.environ['ATTENDIX_TMP_ADMIN_PASS']), end='')"
  Remove-Item Env:ATTENDIX_TMP_ADMIN_PASS -ErrorAction SilentlyContinue
  $scryptHash | gcloud secrets create $adminHashSecret --data-file=- --replication-policy="automatic" --project=$ProjectId
}
gcloud secrets add-iam-policy-binding $adminHashSecret --member="serviceAccount:$saEmail" --role="roles/secretmanager.secretAccessor" --project=$ProjectId | Out-Null

Write-Host "==> 5. Build Docker image bang Cloud Build..." -ForegroundColor Cyan
$tag = (git rev-parse --short HEAD)
$imageUri = "$Region-docker.pkg.dev/$ProjectId/$arRepo/attendix-app:$tag"
gcloud builds submit --config=cloudbuild.yaml --substitutions="_REGION=$Region,_AR_REPO=$arRepo,_IMAGE_NAME=attendix-app,_TAG=$tag" --project=$ProjectId

Write-Host "==> 6. Deploy lan 1 len Cloud Run (max-instances=1, 2 vCPU, 2 GiB, GCS FUSE /data)..." -ForegroundColor Cyan
gcloud run deploy $ServiceName `
  --project=$ProjectId `
  --region=$Region `
  --image=$imageUri `
  --service-account=$saEmail `
  --execution-environment=gen2 `
  --cpu=2 --memory=2Gi `
  --min-instances=0 --max-instances=1 `
  --concurrency=20 --timeout=3600 `
  --session-affinity --cpu-boost --no-cpu-throttling `
  --allow-unauthenticated `
  --add-volume="name=attendix-data,type=cloud-storage,bucket=$bucketName,mount-options=implicit-dirs" `
  --add-volume-mount="volume=attendix-data,mount-path=/data" `
  --set-env-vars="DATA_VOLUME_MOUNT_PATH=/data,DATABASE_PATH=/data/attendance.sqlite3,STORAGE_LOCK_MODE=cloud_run_single_instance,CLOUD_RUN_ALLOW_ASSIGNED_HOST=1,ADMIN_USERNAME=$AdminUsername,ADMIN_COOKIE_SECURE=1,AI_CPU_THREADS=2,LIVENESS_ENABLED=true,LIVENESS_MODE=enforced,PASSIVE_LIVENESS_ENABLED=true,ACTIVE_LIVENESS_ENABLED=true,REMOTE_VISION_ENABLED=true" `
  --set-secrets="FACE_DATA_KEY=${faceKeySecret}:latest,ADMIN_PASSWORD_HASH=${adminHashSecret}:latest"

$serviceUrl = (gcloud run services describe $ServiceName --region=$Region --project=$ProjectId --format="value(status.url)")
$assignedHost = ([Uri]$serviceUrl).Host

Write-Host "==> 7. Khoa PUBLIC_HOSTNAME=$assignedHost (tat bootstrap mode)..." -ForegroundColor Cyan
gcloud run services update $ServiceName `
  --project=$ProjectId `
  --region=$Region `
  --update-env-vars="PUBLIC_HOSTNAME=$assignedHost,CLOUD_RUN_ALLOW_ASSIGNED_HOST=0"

Write-Host ""
Write-Host "HOAN TAT TRIET DE TREN CLOUD RUN!" -ForegroundColor Green
Write-Host "Cloud Run URL : $serviceUrl"
Write-Host "Health check  : $serviceUrl/api/health"
Write-Host "Liveness check: $serviceUrl/api/liveness/public-status"
Write-Host "GCS Bucket    : gs://$bucketName (tach biet hoan toan voi Railway)"
Write-Host "Luu y         : Thiet lap Budget Alert trong Google Cloud Billing Console (vi du: 5 USD/thang)."
