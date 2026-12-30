# Attendix — Triển khai Song Song trên Google Cloud Run

Tài liệu này mô tả cấu hình triển khai Attendix lên **Google Cloud Run** để chạy **song song, cô lập hoàn toàn** với website Railway hiện tại (`https://campuscheck-production.up.railway.app/`).

## 1. Ma trận Cô lập Railway vs Cloud Run

| Thành phần | Railway Production (Giữ nguyên) | Google Cloud Run (Môi trường mới) | Mức độ cô lập |
| :--- | :--- | :--- | :---: |
| **Nhánh Git** | `codex/railway-production` | `deploy/cloud-run` | 100% riêng (push Cloud Run **không** kích hoạt Railway) |
| **Tên miền HTTPS** | `campuscheck-production.up.railway.app` | `https://attendix-cloudrun-<hash>-<region>.a.run.app` | 100% riêng |
| **Cơ sở dữ liệu SQLite** | Railway Volume `/data/attendance.sqlite3` | GCS Bucket riêng (`gs://<project>-attendix-cloudrun-data`) mount tại `/data` | 100% riêng (không ghi chung) |
| **Ảnh khuôn mặt mã hóa** | Railway Volume `/data/attendance.sqlite3.face-images` | GCS Bucket riêng `/data/attendance.sqlite3.face-images` | 100% riêng (không sao chép sinh trắc thật) |
| **Secrets (`FACE_DATA_KEY`, `ADMIN_PASSWORD_HASH`)** | Railway Variables | Google Cloud Secret Manager (sinh khóa mới hoàn toàn) | 100% riêng |
| **CORS / WebSocket / QR Code** | Tự động theo `PUBLIC_HOSTNAME` Railway | Tự động theo `PUBLIC_HOSTNAME` Cloud Run (`*.run.app`) | Tự động theo từng môi trường |
| **Tác vụ nền (`retention_worker`)** | Chạy trên `/data` của Railway | Chạy trên `/data` của Cloud Run | 100% riêng |

## 2. Yêu cầu Kiến trúc bắt buộc trên Cloud Run

- **Bắt buộc `--max-instances=1` và `--session-affinity`:** Attendix dùng SQLite + phiên đăng nhập RAM + phòng signaling WebSocket Remote Vision + bộ theo dõi Strict Liveness V2 trong RAM. Giới hạn `max-instances=1` đảm bảo không có 2 container ghi đồng thời vào cùng file SQLite trên Cloud Storage FUSE.
- **Tài nguyên khuyến nghị cho AI (YuNet + SFace + MiniFASNetV2 + MiniFASNetV1SE):** `2 vCPU`, `2 GiB RAM`, `timeout=3600s` (hỗ trợ phiên WebSocket Remote Vision kéo dài), `--cpu-boost` (giảm thời gian cold start khi nạp 4 model ONNX).
- **SQLite trên Cloud Storage FUSE:** Khi đặt `STORAGE_LOCK_MODE=cloud_run_single_instance`, ứng dụng tự động dùng `PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; PRAGMA busy_timeout=5000;` để mỗi giao dịch ghi xuống GCS FUSE nguyên vẹn, không phụ thuộc `-wal`/`-shm` vốn không tương thích FUSE.

## 3. Các bước Triển khai (Khi đã có tài khoản Google Cloud)

### Bước A — Cài đặt Google Cloud CLI và Đăng nhập
1. Cài đặt Google Cloud SDK tại: https://cloud.google.com/sdk/docs/install (hoặc `winget install Google.CloudSDK` trên Windows).
2. Đăng nhập và chọn project có Billing hợp lệ:
   ```powershell
   gcloud auth login
   gcloud projects list
   gcloud config set project <YOUR_PROJECT_ID>
   ```

### Bước B — Chạy script triển khai tự động (Windows PowerShell hoặc Cloud Shell)
Đảm bảo đang đứng ở nhánh `deploy/cloud-run`:
```powershell
git checkout deploy/cloud-run
.\deploy\cloud-run\deploy.ps1 -ProjectId "<YOUR_PROJECT_ID>" -Region "asia-southeast1"
```
(Hoặc trên Linux / macOS / Google Cloud Shell):
```bash
git checkout deploy/cloud-run
./deploy/cloud-run/deploy.sh "<YOUR_PROJECT_ID>" "asia-southeast1"
```
Script sẽ tự động:
1. Kiểm tra đăng nhập `gcloud` & Billing.
2. Tạo Bucket GCS riêng (bật uniform access, chặn public, bật versioning).
3. Sinh mới `FACE_DATA_KEY` (64 hex) và `ADMIN_PASSWORD_HASH` (scrypt) trực tiếp vào **Google Cloud Secret Manager** (không ghi vào Git).
4. Build container bằng **Cloud Build** (`cloudbuild.yaml` + `Dockerfile`).
5. Deploy lên Cloud Run (`max-instances=1`, `2 vCPU`, `2 GiB`, GCS FUSE `/data`, `LIVENESS_MODE=enforced`).
6. Tự động khóa `PUBLIC_HOSTNAME` về đúng tên miền `*.run.app` vừa được cấp.

### Bước C — Thiết lập Cảnh báo Ngân sách (Budget Alert)
Cloud Run **KHÔNG chắc chắn miễn phí 100%** khi có lưu lượng thực tế hoặc dùng `--no-cpu-throttling` / GCS FUSE / Cloud Build:
- **Cloud Run Free Tier (mỗi tháng):** 2 triệu request, 180.000 vCPU-giây, 360.000 GiB-giây (chỉ áp dụng ở một số vùng Tier 1 như `us-central1`, `us-east1`, `us-west1`; vùng `asia-southeast1` có thể tính phí thấp tùy chính sách bảng giá tại thời điểm chạy).
- **Ước tính chi phí phát sinh (với `min-instances=0`, `max-instances=1`, `2 vCPU`, `2 GiB`):**
  - Khi không có người dùng (scale to zero): ~\$0 cho compute Cloud Run; chi phí lưu trữ GCS Bucket (~50 MB) + Artifact Registry (~1 GB image) + 2 secret trên Secret Manager thường dưới **\$0.20–\$1.00/tháng**.
  - Khi chạy điểm danh liên tục (~2 giờ/ngày × 20 ngày = 40 giờ/tháng): khoảng **\$2–\$8/tháng** (có thể giảm về ~\$0 trong hạn mức Free Tier nếu chọn `--region=us-central1`).
- **Bắt buộc tạo Budget Alert** trong **Google Cloud Console → Billing → Budgets & alerts** (ví dụ ngưỡng **\$5/tháng**, cảnh báo email ở 50% / 90% / 100%).

## 4. Xác minh Sau Triển khai
1. `GET <CLOUD_RUN_URL>/api/health` -> `200 {"status":"ok","database":"ok"}`.
2. `GET <CLOUD_RUN_URL>/api/liveness/public-status` -> `mode: "enforced"`, `pad_model_ready: true`.
3. Đăng nhập tài khoản Admin Cloud Run, tạo 1 lớp/sinh viên thử nghiệm (ẩn danh), khởi động lại revision (`gcloud run services update ...`) rồi kiểm tra dữ liệu vẫn còn nguyên trong `/data`.
4. Kiểm tra lại https://campuscheck-production.up.railway.app/api/health và xác nhận dữ liệu Railway **không thay đổi**.
