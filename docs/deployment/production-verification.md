# Kết quả Kiểm chứng Hậu Triển khai Production (Phase 05G) — CampusCheck 2.0

- **Ngày triển khai & kiểm chứng:** 2026-12-03
- **Production URL:** `https://campuscheck-production.up.railway.app/`
- **Commit đã triển khai:** `7f1868ef9a833567b145434de3a8f988addab1e4` trên nhánh `codex/railway-production` (fast-forward từ mốc đã biết tốt `a1b835c5364b330c8a166c0080256b840480e0c3`, `51` tệp thay đổi — `100%` frontend + docs + `release-manifest.json`, `0` thay đổi backend/AI/DB/config).
- **Trạng thái kiểm chứng:** **ĐÃ TRIỂN KHAI & ĐẠT TOÀN BỘ SMOKE TEST CÔNG KHAI KHÔNG PHÁ HỦY**; các hạng mục cần đăng nhập tài khoản quản trị/giảng viên thật và camera phần cứng được giữ nguyên trạng thái `NOT VERIFIED` để chủ hệ thống tự xác minh bằng thông tin đăng nhập được cấp phép (không chạm dữ liệu production thật).

---

## Bảng Kết quả Kiểm chứng Hậu Triển khai (Thực tế)

| STT | Hạng mục kiểm chứng | Kỳ vọng | Trạng thái | Bằng chứng thực tế |
|---:|---|---|---|---|
| 1 | `GET /api/health` | HTTP `200`, database OK | **PASS** | `HTTP 200` · `{"status":"ok","database":"ok"}` |
| 2 | `GET /api/auth/status` | HTTP `200`, admin configured | **PASS** | `HTTP 200` · `{"configured":true}` |
| 3 | Production URL `/` & Phiên bản bundle mới | Phục vụ bundle CampusCheck 2.0 mới + đầy đủ security headers | **PASS** | `HTTP 200` · `index-5Le5DCau.js` (`317,225` bytes, `HAS_DEV=False`) + `index-DrNdCKAJ.css` (`71,264` bytes, `Be Vietnam Pro`) · `theme-color=#F4F7FB` (thay thế hoàn toàn bản cũ `index-CtvazjBM.js` / `index-BHiI-Omn.css`) |
| 4 | Security Headers (HSTS, CSP, Frame, Permissions) | Đầy đủ header bảo mật production, `0` lỗi CSP | **PASS** | `Strict-Transport-Security: max-age=31536000`, `Content-Security-Policy: default-src 'self'...`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Permissions-Policy: camera=(self), microphone=(), geolocation=()` · `0` lỗi CSP trên trình duyệt |
| 5 | Chặn đường dẫn nhạy cảm & DEV Showcase | `/docs`, `/openapi.json`, `/.env`, `/backend/data/...` trả `404`; `/__dev/design-system` không mở DevShowcase | **PASS** | `/docs` `404`, `/openapi.json` `404`, `/.env` `404`, `/backend/data/attendance.sqlite3` `404`, `/api/auth/session` `401`, `/__dev/design-system` hiển thị màn hình Đăng nhập (`hasDevShowcase: false`) |
| 6 | SPA Fallback & Hiển thị Login Desktop (`1440×900`) / Mobile (`375×812`) | Tải mượt không lỗi 404/JS, `0px` tràn ngang di động | **PASS** | `/lop-hoc` trả `200` (SPA fallback Login), màn hình Login CampusCheck 2.0 hiển thị sắc nét (`API hoạt động` / `API OK`), `375×812` đạt `0px` tràn ngang (`width: 375`), `0` lỗi JS console |
| 7 | Kiểm tra Startup & Runtime Logs trực tiếp trên Railway Dashboard | Không cảnh báo bất thường trong log Railway | **NOT VERIFIED** | Môi trường không cài `railway` CLI; cần xem nhanh tab Logs trên Railway Dashboard |
| 8 | Đăng nhập Admin & Giảng viên thật, Dashboard, dữ liệu hiện có còn nguyên vẹn | Cookie `Secure; HttpOnly; SameSite`, số liệu cũ giữ nguyên, `0` lỗi API | **NOT VERIFIED** | Không sử dụng thông tin đăng nhập production từ môi trường agent; chủ hệ thống đăng nhập xác minh không phá hủy |
| 9 | Hành vi quyền Camera, Live Attendance & FrameTest trên HTTPS production | Hỏi quyền camera, bật/tắt sạch, xác nhận thủ công sẵn sàng | **NOT VERIFIED** | Cần thử trực tiếp bằng webcam thiết bị thật |
| 10 | Xác minh trình duyệt thật (Chrome, Edge, Firefox, Safari, iOS, Android) & Lighthouse | `<select className="ds-select">` hiển thị 1 dòng gọn, chạy Lighthouse | **NOT VERIFIED** | Cần kiểm tra trực tiếp trên trình duyệt người dùng |
