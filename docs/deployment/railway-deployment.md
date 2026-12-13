# Hướng dẫn Triển khai Production trên Railway — Attendix (trước đây là CampusCheck)

- **Ngày cập nhật:** 2026-12-04
- **Lưu ý thương hiệu & định danh kỹ thuật:** Ứng dụng đã đổi thương hiệu công khai từ **CampusCheck** sang **Attendix** (`Attendix – AI Attendance System`), nhưng **giữ nguyên toàn bộ** định danh kỹ thuật Railway, GitHub repo `XuanTrong010/CampusCheck`, domain `https://campuscheck-production.up.railway.app/`, biến môi trường, cookie phiên và volume `/data` để bảo toàn tuyệt đối dữ liệu và phiên người dùng.
- **Môi trường Production hiện hành (đã xác minh từ `DEPLOYMENT.md` & `railway.json`):**
  - **URL:** `https://campuscheck-production.up.railway.app/`
  - **Railway Project ID:** `c974f85a-f641-405f-bd11-1cf7ab2b528e`
  - **Environment:** `production` (`a9757df5-c97b-4fea-808f-ad3e703e54d2`)
  - **Service:** `campuscheck` (`64ac0db8-e1ad-430b-8714-34d3f4322e70`) — 1 replica, 1 vCPU, 1 GB RAM, sleep-on-idle bật
  - **Persistent Volume:** `campuscheck-data` (`38cdd632-1190-4584-b176-d53829e36eb8`, `500 MB`, mount tại `/data`)
  - **Nguồn triển khai GitHub:** Private repository `XuanTrong010/CampusCheck`, nhánh **`codex/railway-production`** *(lưu ý: push lên nhánh này có thể tự động kích hoạt Railway build/deploy)*
  - **Phiên bản production đã biết tốt gần nhất:** Commit `a1b835c5364b330c8a166c0080256b840480e0c3`, Deployment ID `557e8d11-78f9-4814-9f8b-c7adffb11519` (`SUCCESS`, 20/11/2026).

---

## 1. Kiến trúc Đóng gói & Vận hành (Verified Configuration)

- **Build (`Dockerfile` multi-stage):**
  1. Stage `frontend` (`node:22-bookworm-slim`): chạy `npm ci` (đồng bộ `frontend/package-lock.json`) và `npm run build` (tạo bản build `frontend/dist` đã code-splitting, không chứa DEV Showcase hay source map).
  2. Stage `runtime` (`python:3.12-slim-bookworm`): cài `backend/requirements.txt` và `ai_engine/requirements.txt`, tải & kiểm tra SHA-256 hai trọng số ONNX YuNet/SFace bằng `python -m ai_engine.fetch_models --directory /app/ai_engine/models`, sao chép `frontend/dist` vào `/app/frontend/dist`.
- **Start Command (`railway.json`):** `python -m backend.app.production` (1 Uvicorn worker duy nhất, bind `0.0.0.0:$PORT`, `access_log=False`, `timeout_graceful_shutdown=60`).
- **Health Check (`railway.json`):** `GET /api/health`, timeout `180s`, `restartPolicyType: ON_FAILURE` (tối đa 3 lần), `numReplicas: 1`, `overlapSeconds: 0`, `drainingSeconds: 65`.
- **Same-origin SPA + API:** FastAPI phục vụ cả `/api/*` và tài sản tĩnh từ `ProductionStaticFiles` (cho phép `.html/.js/.css/.svg/.ico/.woff/.woff2/.png/.jpg/.jpeg/.webp`, tự động SPA fallback về `index.html`, chặn toàn bộ dotfiles và thư mục riêng tư).

---

## 2. Biến Môi trường Bắt buộc trên Railway Service (Không ghi giá trị bí mật)

Giữ nguyên toàn bộ biến môi trường hiện có trên service `campuscheck`; **không** đặt bí mật trong Git, `.env` đẩy lên mạng hoặc tiền tố `VITE_*`:

| Tên biến | Mục đích & Yêu cầu |
|---|---|
| `DATABASE_PATH` | `/data/attendance.sqlite3` (bắt buộc nằm trên volume `/data`) |
| `FACE_DATA_KEY` | Khóa AES-256-GCM 64 ký tự hex của đúng instance cloud (**tuyệt đối không thay đổi** khi đã có dữ liệu) |
| `PUBLIC_HOSTNAME` | `campuscheck-production.up.railway.app` (hoặc dùng `RAILWAY_PUBLIC_DOMAIN` do Railway cấp) |
| `ADMIN_USERNAME` | Tên đăng nhập quản trị ban đầu (chỉ dùng cho khởi tạo ban đầu) |
| `ADMIN_PASSWORD_HASH` | Hash `scrypt` quản trị ban đầu (không ghi đè mật khẩu tài khoản đã có) |
| `ATTENDANCE_UTC_OFFSET_MINUTES` | Múi giờ hiển thị buổi học (mặc định `420` cho UTC+7) |
| `RAILWAY_VOLUME_MOUNT_PATH` | Tự động cấp bởi Railway khi mount `/data` |
| `PORT` | Tự động cấp bởi Railway (mặc định `8080`) |

---

## 3. Quy trình Triển khai Thủ công An toàn (Chỉ chạy sau khi có Phê duyệt Release Gate)

> [!CAUTION]
> Môi trường làm việc hiện tại **không có** `railway` CLI, `gh` CLI hay `docker` CLI, nên không tự động thực thi triển khai. Chỉ thực hiện các bước sau khi người phụ trách đã phê duyệt Release Gate và kiểm tra hạn mức credit Railway Trial.

1. **Xác minh kiểm thử cuối cùng trên máy phát triển:**
   ```powershell
   Push-Location frontend
   npm ci
   npm run build
   node tests/local-config.mjs
   Pop-Location
   .\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
   .\.venv\Scripts\python.exe -B -m backend.tests.face_photo_update_tests
   .\.venv\Scripts\python.exe -B -m backend.tests.security_remediation_tests
   .\.venv\Scripts\python.exe -m pytest ai_engine/tests -ra
   ```
2. **Đóng gói bộ mã nguồn sạch bằng allowlist (`scripts.prepare_release`):**
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.prepare_release --output .\release-candidate-v2
   ```
   Xác minh đầu ra báo `PASS` và `release-manifest.json` không chứa `.env`, SQLite, ảnh, khóa hay model laptop.
3. **Đưa gói mã nguồn sạch lên nhánh triển khai `codex/railway-production`:**
   - Kiểm tra commit hiện tại trên `origin/codex/railway-production` khớp với mốc đã biết tốt `a1b835c5364b330c8a166c0080256b840480e0c3` (không force-push `main`).
   - Commit các tệp từ thư mục release vào nhánh `codex/railway-production` và push lên `origin`.
4. **Theo dõi build & startup trên Railway Dashboard:**
   - Giữ nguyên service `campuscheck`, volume `/data` và toàn bộ Variables.
   - Theo dõi log build (Stage Node 22 `npm ci && npm run build` → Stage Python 3.12 `fetch_models` SHA-256).
   - Theo dõi startup log: `production_lifespan` khóa volume → `assert_restoration_ready` → `inspect_face_storage` → tạo snapshot mã hóa `/data/backups/<UTC-id>/` → nạp YuNet/SFace → `GET /api/health` trả HTTP `200`.
5. **Chạy kiểm tra hậu triển khai không phá hủy:** thực hiện toàn bộ checklist trong [production-verification.md](production-verification.md).
6. **Lưu ý sau redeploy:** Phiên đăng nhập lưu trong RAM nên mọi người dùng đang đăng nhập sẽ cần đăng nhập lại; không tăng `numReplicas > 1` với kiến trúc SQLite + session trên RAM.
