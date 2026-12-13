# Báo cáo Rà soát Bảo mật & Quyền riêng tư (Phase 05C) — CampusCheck 2.0

- **Ngày rà soát:** 2026-12-03
- **Phạm vi:** Kiểm tra không phá hủy trên mã nguồn frontend (Phase 01–04), backend FastAPI, cấu hình Railway production (`production.py`, `production_static.py`, `Dockerfile`), dependencies và đối chiếu với [SECURITY_AUDIT.md](../../SECURITY_AUDIT.md).
- **Nguyên tắc:** Không tiết lộ mật khẩu, token, khóa mã hóa, URL cơ sở dữ liệu nội bộ hay dữ liệu sinh trắc học; không quét xâm nhập lên môi trường production đang chạy.

---

## 1. Kết quả Rà soát các Kiểm soát Bảo mật (Security Controls)

| Hạng mục | Kiểm chứng thực tế | Phân loại |
|---|---|---|
| **Xác thực & Quản lý phiên** | Mật khẩu băm `scrypt(n=2^17, r=8, p=1)`; so sánh constant-time (`hmac.compare_digest`); cookie phiên `campuscheck_session` là `HttpOnly`, `SameSite`, và `Secure=1` trên production; thời hạn 8 giờ; đổi mật khẩu/vô hiệu hóa tài khoản tăng `credentials_version` thu hồi ngay phiên cũ. | **PASS** |
| **Phân quyền phía máy chủ (RBAC & Object-level)** | `require_admin`, `require_roster_manager`, `require_face_owner` kiểm tra ở mọi endpoint; mọi giảng viên (kể cả legacy) đều bị giới hạn chặt theo bảng `TeacherClass` (`security_remediation_tests` 8/8 PASS). Đã tái xác minh trên trình duyệt: Giảng viên bị chặn `/tai-khoan`, `/duyet-khuon-mat`, `/diem-danh/kiem-thu` và không thấy lớp `IT24B`. | **PASS** |
| **CORS & Bảo vệ CSRF / Origin** | `ApiProtection` + `CORSMiddleware` chỉ cho phép `CORS_ORIGINS` khớp chính xác; production ép origin HTTPS khớp `PUBLIC_HOSTNAME`/`RAILWAY_PUBLIC_DOMAIN` và chặn `Host` lạ qua `TrustedHostMiddleware`. | **PASS** |
| **Phòng chống XSS & CSP** | Kiểm toán tĩnh toàn bộ `frontend/src/`: **`0`** `dangerouslySetInnerHTML`, `innerHTML`, `outerHTML`, `eval`, `new Function`. Production (`backend/app/production.py`) gửi `Content-Security-Policy` (`default-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Strict-Transport-Security`. | **PASS** |
| **Kiểm tra đầu vào & Tải tệp** | Ảnh khuôn mặt giới hạn 1–5 ảnh, định dạng thật JPEG/PNG/WEBP, bóc EXIF, tối đa 5 MiB / 25 MP, tiền kiểm YuNet/SFace; Excel `.xlsx` dùng `defusedxml`, tối đa 2 MiB / 1.000 dòng; FrameTest tối đa 10 MiB; Live frame tối đa 2 MiB. | **PASS** |
| **Biến môi trường & Thông tin nhạy cảm** | `frontend/src/` và `frontend/dist/`: **`0`** biến `VITE_*` chứa khóa/bí mật, **`0`** hardcode credential, **`0`** source map, **`0`** đường dẫn `localhost`. `scripts.prepare_release` tự quét giá trị bí mật cấu hình và từ chối đóng gói nếu phát hiện rò rỉ (`PASS: 151 files`). | **PASS** |
| **Bộ nhớ trình duyệt (Browser Storage)** | `localStorage` chỉ lưu duy nhất trạng thái giao diện `campuscheck.sidebar.collapsed` (`'1'`/`'0'`). **Không** lưu token, mật khẩu, PII sinh viên hay dữ liệu khuôn mặt trong `localStorage`, `sessionStorage`, `indexedDB` hay `document.cookie`. | **PASS** |
| **Log ứng dụng & Lỗi Production** | `uvicorn.access` bị tắt (`access_log=False`) tránh lộ đường dẫn ảnh; `/docs`, `/redoc`, `/openapi.json` bị gỡ khỏi router production; `ProductionStaticFiles` chặn `.env`, dotfiles, `backend/`, `data/`, `backups/`, `docs/`. | **PASS** |
| **Lỗ hổng Dependencies** | `npm audit` (frontend): **`0` lỗ hổng** (`critical: 0, high: 0, moderate: 0, low: 0`). Python dependencies trong `backend/requirements.txt` & `ai_engine/requirements.txt` không bị thay đổi ở Phase 01–05; quét CVE tự động Python (`pip-audit`) chưa cài trong `.venv`. | **PASS (Frontend) / NOT VERIFIED (`pip-audit`)** |
| **HTTPS & Secure Context cho Camera** | Production chuyển hướng HTTP → HTTPS (`307`), bật HSTS và `Permissions-Policy: camera=(self), microphone=(), geolocation=()`. `live-camera.js` kiểm tra ngữ cảnh an toàn và cho phép chuyển sang xác nhận thủ công khi không có camera. | **PASS** |
| **Quy trình Xác nhận Điểm danh** | Kết quả nhận diện AI **không bao giờ** tự ghi đè/tự chốt bản ghi điểm danh chính thức mà bỏ qua xác nhận của giảng viên/quản trị viên (`test_face_security.py` xác minh). | **PASS** |

---

## 2. Bảo vệ Quyền riêng tư Dữ liệu Sinh viên & Sinh trắc học

- **Ảnh khuôn mặt & Embedding:** Được mã hóa AES-256-GCM bằng `FACE_DATA_KEY` tách biệt; không có API xuất vector embedding; sinh viên có quyền rút đồng ý và xóa dữ liệu (`DELETE`), đồng thời vẫn giữ quyền điểm danh thủ công.
- **Lưu trữ cơ sở dữ liệu:** Ảnh/embedding được mã hóa, nhưng **toàn bộ tệp SQLite không mã hóa ở mức file** (theo đúng mô tả minh bạch trong `DEPLOYMENT.md`); cần bảo vệ ở mức volume/tài khoản hosting.
- **Tái sử dụng dữ liệu trong kiểm thử Phase 01–05:** 100% kiểm thử UI/trình duyệt và ảnh chụp tài liệu chỉ dùng dữ liệu tổng hợp (`Sinh viên Mẫu A/B/C/D`, `TEST001`–`TEST004`, `@example.com`), không dùng dữ liệu hay ảnh khuôn mặt sinh viên thật.

---

## 3. Các Giới hạn & Rủi ro Mở Kế thừa từ `SECURITY_AUDIT.md` (Không thuộc phạm vi sửa UI Phase 01–05)

Các hạng mục dưới đây đã được ghi nhận từ kiểm toán bảo mật ngày 20/11/2026 trong [SECURITY_AUDIT.md](../../SECURITY_AUDIT.md) và **vẫn giữ nguyên** (cần phê duyệt/triển khai riêng nếu mở rộng sang dữ liệu sinh trắc học thật trên Internet):
1. **Chưa có PAD/Liveness chống giả mạo ảnh/video được đánh giá** (H-03) — bắt buộc giữ cơ chế giảng viên đối chiếu trực tiếp và xác nhận thủ công.
2. **Chưa cấu hình off-volume backup tự động & chính sách thời hạn lưu trữ chính thức** được đơn vị phê duyệt (H-04).
3. **Chưa có MFA/step-up cho tài khoản Admin** (M-06); bộ đếm rate-limit nằm trên RAM (M-04, phù hợp mô hình 1 replica hiện tại); container Docker hiện chạy user mặc định của base image (L-01).
4. **Kết luận phạm vi dữ liệu thật:** Bản CampusCheck 2.0 UI redesign không làm tăng diện tấn công và giữ nguyên mọi lớp bảo vệ hiện có; tuy nhiên, **vẫn chỉ khuyến nghị vận hành thử nghiệm có giám sát / dữ liệu tổng hợp** trên cloud cho tới khi hoàn tất các hạng mục quản trị sinh trắc học nêu trên.
