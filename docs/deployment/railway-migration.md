# Attendix — Hướng dẫn Chuyển đổi sang Tài khoản Railway Mới

Tài liệu này phục vụ chuyển đổi hệ thống **Attendix** từ tài khoản Railway cũ (`https://campuscheck-production.up.railway.app/`) sang **tài khoản Railway mới** với tên miền `*.up.railway.app` mới, bảo toàn tối đa dữ liệu và không làm hỏng project cũ.

---

## 1. Kiểm toán Hệ thống & Phạm vi Dữ liệu

### 1.1. Cấu hình Build & Runtime hiện tại (commit `832b304`, nhánh `codex/railway-production`)
- **Builder:** `Dockerfile` (multi-stage: `node:22-bookworm-slim` build React/Vite -> `python:3.12-slim-bookworm` chạy FastAPI + tải và xác thực SHA-256 đủ 4 model ONNX: `YuNet`, `SFace`, `MiniFASNetV2`, `MiniFASNetV1SE`).
- **Start command (`railway.json`):** `python -m backend.app.production` (lắng nghe `0.0.0.0:$PORT`, mặc định `8080`, 1 Uvicorn worker, `numReplicas: 1`, `overlapSeconds: 0`, `drainingSeconds: 65`).
- **Health check (`railway.json`):** `GET /api/health` (timeout `180s`).

### 1.2. Dữ liệu nằm trên Volume Railway cũ (`/data`) vs Dịch vụ ngoài
| Thành phần | Vị trí lưu trữ | Ghi chú khi chuyển đổi |
| :--- | :--- | :--- |
| **Cơ sở dữ liệu SQLite** (tài khoản, lớp, môn, sinh viên, embedding khuôn mặt mã hóa, phiên & lịch sử điểm danh, audit log) | Volume `/data/attendance.sqlite3` | **Bắt buộc gắn Persistent Volume `/data` trên Railway mới** — không để trên ổ đĩa tạm của container. |
| **Kho ảnh khuôn mặt mã hóa (AES-256-GCM)** | Volume `/data/attendance.sqlite3.face-images/` | Giải mã bằng chính `FACE_DATA_KEY` đã dùng lúc mã hóa. |
| **Bản snapshot mã hóa tự động khi khởi động** | Volume `/data/backups/<UTC-id>/backup.enc` + `manifest.json` | Đã mã hóa AES-256-GCM (HKDF từ `FACE_DATA_KEY`), chứa cả SQLite + ảnh mã hóa. |
| **Mô hình AI (YuNet, SFace, MiniFASNetV2, V1SE)** | Trong Docker image (`/app/ai_engine/models`) | Tự động tải và kiểm tra SHA-256 khi build image mới, không cần chép tay. |
| **Dịch vụ bên ngoài** | Google Public STUN (`stun.l.google.com:19302`) và tùy chọn Cloudflare Realtime TURN | Không có database/S3 bên ngoài; nếu có Cloudflare TURN thì nhập lại biến môi trường ở Railway mới. |

### 1.3. Kiểm toán Các vị trí phụ thuộc URL / Tên miền
Toàn bộ mã nguồn runtime trên `codex/railway-production` (`832b304`) **KHÔNG viết cứng `campuscheck-production.up.railway.app`**:
- **Frontend API:** gọi đường dẫn tương đối `/api/...` (tự động bám domain mới).
- **WebSocket Remote Vision:** `buildRemoteWsUrl()` tự động tạo `wss://<window.location.host>/api/remote-vision/ws`.
- **QR Code & Camera điện thoại:** `buildPairingJoinUrl()` tự động tạo `https://<window.location.origin>/remote-camera/join#token=...`.
- **Backend Host / CORS / Cookie / WebSocket Origin:** `backend/app/production_config.py` đọc `PUBLIC_HOSTNAME` hoặc tự động lấy `RAILWAY_PUBLIC_DOMAIN` do Railway cấp, sau đó thiết lập `CORS_ORIGINS=https://<domain-mới>`, `REMOTE_VISION_ALLOWED_ORIGINS=https://<domain-mới>`, `ADMIN_COOKIE_SECURE=1` và `TrustedHostMiddleware`.

---

## 2. Biến Môi trường (Railway Variables) cho Project Mới

Không đưa bí mật vào Git. Thiết lập trực tiếp trong **Railway Service → Variables**:

| Biến môi trường | Giá trị trên Railway mới | Bắt buộc |
| :--- | :--- | :---: |
| `DATABASE_PATH` | `/data/attendance.sqlite3` | Có |
| `FACE_DATA_KEY` | **Nếu chuyển dữ liệu từ Railway cũ:** dùng đúng khóa 64 ký tự hex của Railway cũ (bản sao offline DPAPI đang nằm trong `.local-backups/railway-20261118-210851-ef1d12/cloud-private/`). **Nếu khởi tạo trắng:** sinh khóa 64 hex mới hoàn toàn. | Có |
| `ADMIN_USERNAME` | Tên đăng nhập Admin (ví dụ `campus-admin` hoặc tên mới khi khởi tạo trắng) | Có |
| `ADMIN_PASSWORD_HASH` | Hash `scrypt:...` hợp lệ (dùng để bootstrap khi DB mới chưa có admin; nếu khôi phục DB cũ thì tài khoản trong DB cũ giữ nguyên) | Có |
| `PUBLIC_HOSTNAME` | Để **không tạo biến này** để tự dùng `RAILWAY_PUBLIC_DOMAIN`, HOẶC điền đúng hostname mới dạng `attendix-xxx.up.railway.app` (không có `https://`) | Khuyến nghị |
| `ADMIN_COOKIE_SECURE` | `1` | Có (sẵn trong Dockerfile) |
| `AI_CPU_THREADS` | `1` | Có (sẵn trong Dockerfile) |
| `LIVENESS_ENABLED` | `true` | Khuyến nghị |
| `LIVENESS_MODE` | `enforced` | Khuyến nghị |
| `PASSIVE_LIVENESS_ENABLED` | `true` | Khuyến nghị |
| `ACTIVE_LIVENESS_ENABLED` | `true` | Khuyến nghị |
| `REMOTE_VISION_ENABLED` | `true` | Khuyến nghị |
| `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` | *(Tùy chọn)* Cloudflare Realtime TURN Key ID (free tier 1.000 GB/tháng) | Tùy chọn |
| `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` | *(Tùy chọn)* Cloudflare Realtime TURN API Token | Tùy chọn |

---

## 3. Quy trình Sao lưu & Chuyển Dữ liệu giữa 2 Tài khoản Railway

> **Lưu ý an toàn:** Không xóa project/volume Railway cũ cho đến khi đã xác minh đầy đủ dữ liệu và chức năng trên URL Railway mới.

1. **Sao lưu từ tài khoản Railway cũ:**
   - Mở Railway Dashboard cũ (`project c974f85a-f641-405f-bd11-1cf7ab2b528e`), kiểm tra Volume `campuscheck-data` (`/data`).
   - Lấy thư mục `/data/attendance.sqlite3` + `/data/attendance.sqlite3.face-images/` (hoặc snapshot mã hóa mới nhất trong `/data/backups/<UTC-id>/`).
   - Lưu tạm trên máy cá nhân ở thư mục private ngoài Git (ví dụ `.local-backups/migration-20261226/`) và kiểm tra toàn vẹn bằng `python -m backend.app.restore_backup --snapshot ...` (hoặc `PRAGMA quick_check`).
2. **Tạo Project & Volume trên tài khoản Railway mới:**
   - Đăng nhập tài khoản Railway mới -> **New Project → Deploy from GitHub Repo** -> chọn `XuanTrong010/CampusCheck`, nhánh **`codex/railway-production`**.
   - Trong Service mới:
     - **Volumes → Add Volume** -> Mount Path: **`/data`** (tối thiểu 500 MB).
     - **Settings → Networking → Generate Domain** -> nhận URL mới dạng `https://<ten-moi>.up.railway.app`.
     - **Settings → Deploy**: đảm bảo **1 replica**, Healthcheck Path `/api/health`.
     - **Variables**: nhập đầy đủ bảng biến môi trường ở Mục 2.
3. **Nạp dữ liệu vào Volume `/data` của Railway mới (nếu chuyển dữ liệu cũ):**
   - Trước khi mở truy cập rộng rãi, nạp `/data/attendance.sqlite3` và `/data/attendance.sqlite3.face-images/` vào đúng Volume `/data` của service mới (giữ nguyên `FACE_DATA_KEY` cũ), sau đó **Redeploy / Restart**.
   - Startup `production_lifespan` sẽ tự động kiểm tra khóa giải mã (`inspect_face_storage`) và tạo bản snapshot mã hóa mới trước khi mở traffic.

---

## 4. Danh sách Kiểm thử Nghiệm thu Sau Chuyển đổi

- [ ] `GET https://<url-moi>/api/health` -> `200 {"status":"ok","database":"ok"}`
- [ ] `GET https://<url-moi>/api/liveness/public-status` -> `mode: "enforced"`, `pad_model_ready: true`
- [ ] `GET https://<url-moi>/api/remote-vision/public-status` -> `enabled: true`
- [ ] Đăng nhập thành công đủ 3 vai trò: **Admin**, **Giảng viên**, **Sinh viên** (cookie `Secure`, `HttpOnly`, `SameSite=strict`)
- [ ] Đối chiếu số lượng lớp học, môn học, hồ sơ sinh viên, hồ sơ khuôn mặt đã duyệt và lịch sử điểm danh khớp trước/sau
- [ ] Thử điểm danh trực tiếp bằng webcam máy tính (kiểm tra nhận diện + Strict Liveness V2 + âm thanh xác nhận)
- [ ] Thử **Camera từ xa** (tạo QR Code -> xác nhận link QR trỏ đúng `<url-moi>`, quét bằng điện thoại, phê duyệt, truyền WebRTC `wss://<url-moi>/api/remote-vision/ws`)
- [ ] Kiểm tra giao diện trên máy tính và điện thoại (Academic Navy Light Mode & Obsidian Dark Mode)
- [ ] **Restart** container trên Railway mới -> tải lại trang xác nhận dữ liệu vẫn tồn tại nguyên vẹn

---

## 5. Danh sách Các nơi Cần Thay URL Cũ bằng URL Mới (Sau khi Nghiệm thu)

1. Link truy cập chia sẻ cho giảng viên / sinh viên / ban giám khảo / báo cáo đồ án (thay `https://campuscheck-production.up.railway.app/`).
2. Tài liệu nội bộ: `DEPLOYMENT.md` và `README.md` (nếu có trích dẫn link demo).
3. Bookmark trình duyệt, shortcut điện thoại hoặc mã QR in sẵn (nếu có).
4. Các biến `PUBLIC_HOSTNAME` / `CORS_ORIGINS` (nếu từng thiết lập thủ công ở dịch vụ ngoài).
