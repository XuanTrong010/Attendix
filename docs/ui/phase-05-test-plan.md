# Kế hoạch & Ma trận Kiểm thử Hồi quy Phase 05 — CampusCheck 2.0

- **Ngày thực hiện:** 2026-12-03
- **Môi trường kiểm thử:** Bản production build (`vite build` + `vite preview` trên `http://127.0.0.1:5179`) kết nối backend FastAPI cô lập (`http://127.0.0.1:8019`, SQLite tạm `phase05-test.sqlite3` chứa dữ liệu tổng hợp không PII, đã xóa sạch sau kiểm thử) + các bộ kiểm thử tự động backend/AI/scripts.
- **Phân tách rõ loại kiểm thử:** Unit tests, Integration tests, Mock/Synthetic tests, Embedded Browser tests và Real Hardware/Camera tests (không đánh đồng dữ liệu tổng hợp với webcam/chân dung thật).

---

## 1. Ma trận Kiểm thử Tự động (Automated Checks)

| STT | Loại kiểm thử | Lệnh thực thi thực tế | Exit Code | Kết quả thực tế | Phân loại |
|---:|---|---|---:|---|---|
| 1 | Frontend Production Build | `Set-Location frontend; npm.cmd run build` | `0` | `1.782` modules, `246ms`, `index-*.js` `318.42 kB` (`99.92 kB` gzip), `index-*.css` `71.26 kB` (`12.09 kB` gzip), `21` chunks | **PASS** |
| 2 | Frontend Security / Proxy Config | `node tests/local-config.mjs` (trong `frontend/`) | `0` | Loopback binding, relative `/api` proxy, chặn host lạ & tệp riêng tư | **PASS** |
| 3 | Frontend Dependency Audit | `npm.cmd audit --json` (trong `frontend/`) | `0` | `0` lỗ hổng (`critical: 0, high: 0, moderate: 0, low: 0`) | **PASS** |
| 4 | Release Packaging & Secret Scan | `python -m scripts.prepare_release --output <tmp>` | `0` | Đóng gói `151` tệp nguồn sạch, `0` bí mật/dữ liệu/model rò rỉ | **PASS** |
| 5 | Local Process Scripts Test | `powershell -File scripts/tests/Local.Process.Tests.ps1` | `0` | PID identity, executable identity, cleanup & cancelled startup | **PASS** |
| 6 | Backend Integration + Production ASGI | `python -m unittest discover -s backend/tests -v` | `0` | `36` tests: **`35 passed, 1 skipped`** (skip ảnh chân dung người thật chưa cấu hình); gồm `3/3` bài `test_production.py` | **PASS** |
| 7 | Backend Face Photo Lifecycle (1–5 ảnh) | `python -B -m backend.tests.face_photo_update_tests` | `0` | **`14/14` passed** (`26.68s`) — upload 1–5, MIME/blur/race/delete/restore tombstone | **PASS** |
| 8 | Backend Security Remediation Suite | `python -B -m backend.tests.security_remediation_tests` | `0` | **`8/8` passed** (`32.11s`) — ACL, GCM tamper, retention, restore rebase, parallel AI revoke | **PASS** |
| 9 | AI Engine Unit & Integration Tests | `python -m pytest ai_engine/tests -ra` | `0` | **`93 passed, 1 skipped`** (`1.20s`; skip portrait fixture người thật) | **PASS** |
| 10 | Lint / TypeScript / Component Unit Tests | Không có script trong `frontend/package.json` | — | Dự án dùng JSX thuần, không cài ESLint/TS/Vitest | **NOT VERIFIED** |

---

## 2. Ma trận Kiểm thử Chức năng & Phân quyền (Functional & RBAC Matrix)

| Nhóm | Kịch bản kiểm thử | Loại kiểm thử | Kết quả | Bằng chứng |
|---|---|---|---|---|
| **Xác thực (Auth)** | Truy cập `/tai-khoan` khi chưa đăng nhập | Local Staging Browser | **PASS** | Hiển thị trang Đăng nhập, không rò rỉ dữ liệu |
| **Xác thực (Auth)** | Đăng nhập sai mật khẩu (`phase05admin` / `WrongPass!123`) | Local Staging Browser | **PASS** | HTTP `401`, hiển thị `[role="alert"]` `"Tên đăng nhập hoặc mật khẩu không đúng."` |
| **Xác thực (Auth)** | Đăng nhập đúng (`Admin`, `Giảng viên`, `Sinh viên`) | Local Staging Browser | **PASS** | Chuyển đúng không gian theo vai trò (`/`, `/lop-hoc`, `/lop-cua-toi`) |
| **Xác thực (Auth)** | Đăng xuất & truy cập lại route bảo vệ (`/lop-hoc`) | Local Staging Browser | **PASS** | `POST /api/auth/logout` `204`, phiên bị thu hồi, `/lop-hoc` trả `401` và hiện Login |
| **Xác thực (Auth)** | Hết hạn phiên / thu hồi phiên khi đổi mật khẩu hoặc vô hiệu hóa | Backend Integration (`test_face_security`, `security_remediation_tests`) | **PASS** | Phiên cũ lập tức bị từ chối `401` |
| **Admin** | Dashboard (`/`), Sinh viên (`/sinh-vien`), Lớp (`/lop-hoc`), Môn (`/mon-hoc`), Lịch sử (`/lich-su`), Duyệt khuôn mặt (`/duyet-khuon-mat`), Duyệt tài khoản (`/duyet-tai-khoan`), Tài khoản (`/tai-khoan`), FrameTest (`/diem-danh/kiem-thu`) | Local Staging Browser | **PASS** | Toàn bộ 9 màn hình tải dữ liệu API thật từ SQLite tạm, `0` lỗi JS console |
| **Giảng viên** | Phạm vi lớp được phân công (`/lop-hoc`) | Local Staging Browser | **PASS** | Chỉ hiển thị `IT24A`, ẩn hoàn toàn `IT24B` |
| **Giảng viên** | Chặn truy cập route chỉ dành cho Admin (`/tai-khoan`, `/duyet-khuon-mat`, `/diem-danh/kiem-thu`) | Local Staging Browser | **PASS** | Tự động chuyển hướng về `/lop-hoc`, không hiển thị nội dung trái phép |
| **Giảng viên** | Điểm danh (`/diem-danh?buoi=1`) & Lịch sử (`/lich-su`) | Local Staging Browser | **PASS** | Tải đầy đủ phiên `IT24A · Lập trình Web`, `3` sinh viên, bảng trạng thái và lịch sử |
| **Sinh viên** | Không gian sinh viên (`/lop-cua-toi`, `/khuon-mat`) & chặn `/tai-khoan` | Local Staging Browser (Phase 04G) | **PASS** | Hiển thị `IT24A`, form đăng ký khuôn mặt có chính sách đồng ý; `/tai-khoan` chuyển hướng về `/lop-cua-toi` |

---

## 3. Ma trận Kiểm thử Camera & AI (Phân tách rõ loại kiểm thử)

| Hạng mục | Loại kiểm thử | Kết quả | Ghi chú |
|---|---|---|---|
| Khởi tạo/tắt camera, guard `srcObject = null`, 3 chu kỳ mount/unmount `/diem-danh?buoi=1` | Static Code Audit + Local Staging Browser | **PASS** | `0` lỗi JS console; `live-camera.js` và `face-images.jsx` dọn sạch stream/tracks |
| Từ chối quyền camera / camera không khả dụng → dự phòng xác nhận thủ công | Code Audit (`live-camera.js`) + UI Fallback | **PASS** | Thông báo rõ tiếng Việt + giữ nút **Xác nhận thủ công** |
| Nhận diện mặt không có người (`NO_FACE`), đề xuất trùng, không tự lưu trước khi giảng viên xác nhận | Backend Integration (`test_face_security.py`) + AI Unit (`pytest ai_engine/tests`) | **PASS** | AI chỉ sinh đề xuất; bản ghi chính thức chỉ lưu sau `PUT /results` của giảng viên/admin |
| Hủy phiên/xóa ảnh trong lúc inference đang chạy & lỗi mạng | Backend Integration (`face_photo_update_tests`, `security_remediation_tests`) | **PASS** | Gate đồng bộ chặn ghi/phát hành kết quả muộn |
| **Camera vật lý thật (FPS, độ trễ live, nhận diện khuôn mặt thật, FAR/FRR/PAD)** | Real Hardware / Consented Portraits | **NOT VERIFIED** | Môi trường sandbox không có webcam vật lý và bộ chân dung được cấp phép |

---

## 4. Ma trận Kiểm thử Responsive & Trình duyệt

| Phạm vi | Kết quả | Ghi chú |
|---|---|---|
| `320×640`, `375×812`, `390×844`, `768×900`, `1024×800`, `1280×800`, `1440×900`, `1920×1080` (Embedded Chromium/WebView) | **PASS** | `0px` tràn ngang trên cả 8/8 mốc (Phase 04G + tái xác minh `375×812` & `1440×900` ở Phase 05B) |
| Trình duyệt thực tế (Desktop Chrome, Edge, Firefox, Safari; Mobile iOS Safari, Android Chrome) | **NOT VERIFIED** | Không khả dụng trực tiếp trong sandbox; cần smoke test nhanh (gồm hiển thị `<select className="ds-select">` ngoài WebView nhúng) |
