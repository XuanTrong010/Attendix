# Báo cáo Kiểm tra Nghiệm thu Độc lập — Phase 03: Dashboard & Functional Pages (CampusCheck)

- **Ngày kiểm toán:** 2026-12-03
- **Phạm vi:** Kiểm tra nghiệm thu độc lập toàn bộ Phase 03 (Phase 03A → 03E), đối chiếu Code Review, Regression Testing, Camera & AI Verification, Browser Verification và Integration Verification.
- **Kết luận cuối cùng:** **APPROVED — Đủ điều kiện chuyển sang Phase 04** *(không có lỗi `FAIL`; các hạng mục phụ thuộc phần cứng camera thật hoặc công cụ chưa cài đặt được ghi nhận minh bạch là `NOT VERIFIED` và chuyển kiểm chứng ở Phase 05)*.

---

## 1. Code Review & Kiểm toán Git Diff

### 1.1. Tổng quan thay đổi mã nguồn
- **Phạm vi `git diff --stat -- frontend/ docs/ui/` (tích lũy Phase 01 → Phase 03 trên 25 file theo dõi + các file mới):** `4.241` dòng thêm, `2.021` dòng xóa (riêng đợt Phase 03 chạm vào 15 file trang/component + tạo mới `frontend/src/styles/pages.css` và tài liệu `docs/ui/phase-03-plan.md`, `docs/ui/phase-03-acceptance.md`).
- **Giải thích quy mô thay đổi lớn (~4.500 dòng thêm / ~1.360–2.020 dòng xóa):**
  - Toàn bộ 13 trang/nhóm trang nghiệp vụ (`Dashboard`, `Attendance`, `LiveAttendance`, `AttendanceSelection`, `FrameTest`, `Students`, `StudentProfile`, `StudentImport`, `StudentTransfer`, `FaceImages`, `Classes`, `AcademicCatalog`/`Subjects`, `ClassRoster`, `ClassSubjects`, `History`, `FaceRegistration`/`FaceReviewQueue`, `Accounts`/`RegistrationApprovals`/`ClassRequests`/`StudentClass`) được chuyển đổi từ JSX/CSS viết dồn nhiều dòng gọn thành JSX chuẩn hóa sử dụng component Phase 01 (`Card`, `CardHeader`, `CardBody`, `StatCard`, `FilterBar`, `SearchInput`, `Select`, `Table`, `StatusBadge`, `Badge`, `StudentAvatar`, `AttendanceStatusBadge`, `AttendanceSummaryCard`, `CameraStatusIndicator`, `ConfirmDialog`, `Alert`, `Tabs`, `Skeleton*`, `Toast`).
  - `frontend/src/styles.css` đã dọn sạch thêm **77 dòng CSS cũ** (`.hero`, `.orbit`, `.scanner`, `.dashboard-metrics`, `.attendance-bars`, `.recent-sessions`, `.toolbar`).
  - `frontend/src/components/management.jsx` đã **xóa bản `Pagination` trùng lặp** và re-export trực tiếp từ `./ui/index.js`.
- **Kiểm tra phạm vi & cô lập:**
  - `git diff -- frontend/src/hooks/ frontend/src/api.js`: **0 dòng thay đổi** (`live-camera.js`, `remote.js`, `api.js` nguyên vẹn 100%).
  - `backend/`, `ai_engine/`, `shared/`, `scripts/`: **0 thay đổi** trong suốt Phase 01–03.
  - **Dependencies mới:** **0**.

### 1.2. Phát hiện về trùng lặp, hardcoded CSS & dead code
1. **Hardcoded hex colors trong Phase 03:**
   - `frontend/src/styles/pages.css`: **0 mã hex hardcode** (100% dùng Design Tokens từ `tokens.css`).
   - `frontend/src/components/live-attendance.jsx` (dòng 124, 131, 133): giữ 4 hằng màu `#16A34A`, `#F59E0B`, `#122039`, `#FFFFFF` cho **Canvas 2D API** (`context.strokeStyle`/`fillStyle`) vì Canvas 2D không nhận trực tiếp chuỗi `var(--*)` và tránh gọi `getComputedStyle()` ở mỗi frame camera.
2. **Inline styles (`style={{ ... }}`) cần tối ưu thêm ở Phase 04:**
   - Phát hiện một số inline style bố cục nhẹ (`display: 'flex'`, `gap: 6`, `margin: 0`) trong `Accounts.jsx`, `History.jsx`, `FaceRegistration.jsx`, `class-subjects.jsx`, `live-attendance.jsx`, `face-images.jsx` (chỉ có 2 vị trí inline style động bắt buộc là `width: ${width}%` trên thanh tiến trình Dashboard và tọa độ bounding box trên `FrameTest.jsx`). Có thể gom về utility class trong Phase 04.
3. **Dead legacy files (đã tồn tại từ trước Phase 00):**
   - `frontend/src/data/demo.js` và `frontend/src/components/attendance-table.jsx` vẫn chưa được import ở đâu; cố ý không xóa ở Phase 03 để giữ phạm vi sạch, đề xuất dọn dẹp ở Phase 04 nếu được phê duyệt.
4. **Lỗi thực tế phát hiện và đã sửa ngay trong đợt kiểm toán này:**
   - **Tràn ngang `34px` trên `/diem-danh?buoi=2` tại mốc mobile `375x812`:** Nguyên nhân gốc được xác định chính xác đến từng pixel (`393.79px - 360px = 34px`): thẻ `<label className="sr-only">` (`position: absolute`) bên trong `<Select showLabel={false} />` ở cột cuối bảng kết quả thoát ra khỏi clip của `.ds-table-scroll` do `.ds-field` và `.ds-table-scroll` thiếu `position: relative`.
   - **Khắc phục:** Bổ sung `position: relative` cho `.ds-field` và `.ds-table-scroll` trong `frontend/src/styles/components.css`, cùng `grid-template-columns: minmax(0, 1fr)` cho các single-column grid trong `pages.css` / `styles.css`. Tái kiểm chứng trình duyệt xác nhận **`0px` horizontal overflow** (`body.x` giữ nguyên `0`).

---

## 2. Kết quả Regression Testing (Chức năng hiện có)

> **Phân biệt môi trường kiểm thử:** Toàn bộ kiểm thử trình duyệt chạy trên **backend cô lập tạm thời** (`127.0.0.1:8017` với SQLite tạm trong thư mục scratch, nạp dữ liệu tổng hợp không chứa PII/ảnh khuôn mặt thật qua HTTP API thực tế, đã dừng và xóa sạch sau khi test). **Backend & database production (`backend/data/attendance.sqlite3`) không bị chạm tới.**

| Chức năng / Trang | Môi trường | Kết quả | Bằng chứng thực tế |
|---|---|---|---|
| **Dashboard (`/`)** | Backend cô lập | **PASS** | 5 KPI `StatCard` (4 SV, 2 lớp, 2 môn, 2 buổi, 66,7% → 75% chuyên cần), chuyển Tabs `Theo lớp sinh hoạt` / `Theo môn học`, bảng hoạt động gần đây hiển thị đủ `1 CM`, `1 ĐM`, `1 V` & `Đã lưu` |
| **Live Attendance (`/diem-danh`) & Luồng xác nhận điểm danh** | Backend cô lập | **PASS** | Chọn `IT24B` → `WEB101` → Mở buổi → `CameraStatusIndicator` (`Camera đang tắt`), `AttendanceSummaryCard`, bấm `Xác nhận thủ công` → đổi `Sinh viên Mẫu D` thành `Có mặt` → `Xác nhận và lưu` → `ConfirmDialog` → Toast `Lưu thành công` & chuyển trạng thái `Đã lưu` |
| **Quản lý Sinh viên (`/sinh-vien`)** | Backend cô lập | **PASS** | Hiển thị 4 SV mẫu + cột `Hồ sơ khuôn mặt` (`Chưa có ảnh`), lọc `TEST001` còn 1 dòng, bấm nút xóa từ khóa khôi phục 4 dòng, mở `Hồ sơ sinh viên` và đóng bằng `Escape` |
| **Quản lý Lớp & Danh mục / Môn học (`/lop-hoc`, `/mon-hoc`)** | Backend cô lập | **PASS** | 2 thẻ lớp `IT24A` (3 SV, 2 môn) & `IT24B` (1 SV, 1 môn); mở `Danh mục đào tạo`, chuyển 3 tab `Ngành học` / `Khóa tuyển sinh` / `Môn học` & đóng bằng `Escape` |
| **Lịch sử điểm danh (`/lich-su`)** | Backend cô lập | **PASS** | Hiển thị 2 buổi đã xác nhận (`IT24B`: 1/0/0/0; `IT24A`: 1/1/1/0) với 4 cột số liệu tô màu ngữ nghĩa và nút Chi tiết / Xuất CSV |
| **Duyệt khuôn mặt (`/duyet-khuon-mat`)** | Backend cô lập | **PASS** | `Card`, `FilterBar`, `Table` chuẩn hóa, `StatusBadge` (`Chưa gửi duyệt`, `Chưa phát hiện`), không còn `.panel`/`<select>` vỡ layout |
| **Quản lý tài khoản (`/tai-khoan`)** | Backend cô lập | **PASS** | Hiển thị `Giảng viên Mẫu` (`@gv_test`), badge `IT24A`, trạng thái `Hoạt động` và thẻ liên kết `Duyệt tài khoản` |
| **Đăng nhập / Đăng xuất & Phân quyền Admin / Giảng viên** | Backend cô lập | **PASS** | Đăng xuất `phase03admin` → đăng nhập `gv_test` → vào `/lop-hoc` chỉ thấy `IT24A` (không thấy `IT24B`), `/tai-khoan` ẩn khỏi sidebar và truy cập trực tiếp bị chuyển hướng về `/lop-hoc` |
| **FrameTest (`/diem-danh/kiem-thu`)** | Static + Build | **NOT VERIFIED** | Đã rà soát mã nguồn & biên dịch `vite build` sạch; chưa tải ảnh JPEG kiểm thử E2E trong đợt này |
| **Cổng Sinh viên (`/lop-cua-toi`, `/khuon-mat`)** | Static + Build | **NOT VERIFIED** | Đã rà soát mã nguồn & biên dịch sạch; chưa chạy E2E với tài khoản vai trò `student` |

---

## 3. Kiểm tra Camera & AI Verification

| Hạng mục | Phân loại | Bằng chứng / Ghi chú |
|---|---|---|
| **Không sửa đổi `live-camera.js` & thuật toán/ngưỡng AI** | **PASS** | `git diff -- frontend/src/hooks/live-camera.js` = **0 dòng**; `ai_engine/` = **0 dòng thay đổi** |
| **AI Engine Automated Unit Tests (`pytest ai_engine/tests`)** | **PASS** | Chạy trực tiếp trên `.venv`: **94 passed, 1 skipped, 0 failed** (bao gồm `test_enrollment`, `test_matching`, `test_pipeline`, `test_robustness`, `test_security_evaluation`) |
| **Camera initialization, cleanup & phòng chống memory leak (Static Audit)** | **PASS** | `useLiveCamera`: giữ `options.current` ref nên không tái tạo stream khi re-render; dọn `track.stop()`, `AbortController.abort()`, `clearTimeout`, `canvas.width = canvas.height = 0`, lắng nghe `pagehide`. `CameraPreview`: dọn `ResizeObserver.disconnect()`. `FaceImages`: dọn `URL.revokeObjectURL` và `stream.getTracks().forEach(t => t.stop())` |
| **Luồng xác nhận điểm danh & bảo toàn business rules** | **PASS** | Kiểm chứng E2E chuyển trạng thái `ready` → `review` → `saved` kèm `revision` optimistic lock và `ConfirmDialog` |
| **Camera phần cứng thực tế (getUserMedia), nhận diện live & đo FPS / độ trễ** | **NOT VERIFIED** | Môi trường trình duyệt headless không có webcam vật lý. **Không đánh đồng** kiểm thử xác nhận thủ công với kiểm thử camera & suy luận AI thời gian thực; cần kiểm thử trực tiếp trên máy có camera thật ở Phase 05 |

---

## 4. Kiểm tra Trình duyệt (Browser Verification)

- **Nguyên nhân biểu tượng dấu X ở tác vụ `Phase 03E Full Regression Verifier` trước đó:** Log hệ thống ghi nhận subagent `b71a9c8c-8f9b-48b8-8fee-b5595e3741b7` bị hủy trực tiếp (`explicitly canceled by the user`) do kịch bản đơn dài. Đã chia thành 2 verifier song song gọn nhẹ (`e88560a2-...` và `afb9ebe1-...`) và hoàn tất **100%**.
- **Responsive Verification (`375px`, `768px`, `1024px`, `1440px`):**
  - Dashboard (`/`): **PASS** trên cả 4 mốc (`1440x900`, `1024x800`, `768x900`, `375x812` — `bodyXBefore = 0`, `bodyXAfter = 0`, `overflow: false`).
  - Live Attendance (`/diem-danh?buoi=2`): ban đầu phát hiện tràn ngang `34px` tại `375x812` → sau khi sửa `.ds-field`/`.ds-table-scroll` (`position: relative`), tái kiểm chứng **PASS (`0px` overflow)**.
- **Console Errors:** **0 lỗi JS/React** trên toàn bộ các trang và kịch bản kiểm thử (**PASS**).
- **Keyboard Navigation:** `Escape` đóng modal (`StudentProfile`, `AcademicCatalog`), `Tabs` chuyển đổi `aria-selected`, `SearchInput` xóa từ khóa (**PASS**).
- **Loading, Empty & Error States:** Đã tích hợp `SkeletonStatCard`, `SkeletonTable`, `SkeletonCard`, `EmptyState`, `ErrorState` có nút thử lại trên toàn bộ trang; trạng thái dữ liệu trống/lỗi của `DataTable` đã kiểm chứng ở Phase 01, trạng thái có dữ liệu và trạng thái trống (`Chưa có lượt nhận diện ổn định`) đã kiểm chứng trực quan trên ảnh chụp Phase 03 (**PASS**).
- **Bằng chứng trực quan (9 ảnh chụp):** Đã chụp và rà soát trực quan đủ 9 ảnh (Dashboard desktop/mobile, Live Attendance desktop/mobile đã sửa overflow, Students, Classes, History, Face Review, Accounts) — sử dụng **100% dữ liệu tổng hợp** (`Sinh viên Mẫu A..D`, `TEST001..TEST004`, `Giảng viên Mẫu`), **không chứa dữ liệu cá nhân thật hay ảnh khuôn mặt**.

---

## 5. Integration Verification

| Hạng mục | Kết quả | Bằng chứng thực tế |
|---|---|---|
| **Vite Production Build (`npm.cmd run build`)** | **PASS** | `194ms`; CSS `75.62 kB` (`12.63 kB` gzip), JS `432.68 kB` (`127.90 kB` gzip); nạp đúng font `Be Vietnam Pro` (`vietnamese` + `latin`) |
| **DEV Showcase loại trừ khỏi production (`dist/`)** | **PASS** | `Select-String "DevShowcase\|__dev/design-system\|ds-showcase"` trong `dist/assets/*` = **0** |
| **Frontend Config & Security Test (`node tests/local-config.mjs`)** | **PASS** | `loopback binding, localhost UI, relative /api proxy, foreign host rejection and private file protection` |
| **AI Engine Pytest Suite (`pytest ai_engine/tests`)** | **PASS** | `94 passed, 1 skipped, 0 failed` |
| **API Contracts không thay đổi** | **PASS** | Toàn bộ màn hình hoạt động đúng với backend FastAPI nguyên bản không sửa đổi |
| **ESLint / TypeScript checking** | **NOT VERIFIED** | Dự án dùng JSX thuần, chưa cấu hình ESLint / TypeScript trong `frontend/package.json` |
| **Backend & Database Production thực tế** | **NOT VERIFIED** | Cố ý không thao tác ghi/test trên `backend/data/attendance.sqlite3` để bảo vệ dữ liệu thật |

---

## 6. Bảng Tổng hợp Nghiệm thu & Kết luận

| STT | Tiêu chí kiểm toán | Phân loại | Ghi chú / Bằng chứng |
|---:|---|---|---|
| 1 | Code Review, Git diff & phạm vi Phase 03 | **PASS** | 0 thay đổi backend/API/DB/Auth/AI/`live-camera.js`, 0 dependency mới, 0 hex hardcode trong `pages.css` |
| 2 | Tái sử dụng Design System Phase 01 & App Layout Phase 02 | **PASS** | Toàn bộ 13 nhóm trang dùng chung tokens & components chuẩn, xóa `Pagination` trùng lặp |
| 3 | Regression các trang Admin & Giảng viên (Backend cô lập) | **PASS** | Dashboard, Live Attendance (thủ công), Students, Classes, Catalog, History, Face Review, Accounts, Auth & Role |
| 4 | Regression `FrameTest` & Cổng Sinh viên (`/lop-cua-toi`, `/khuon-mat`) | **NOT VERIFIED** | Build & static audit sạch; chưa chạy E2E trình duyệt |
| 5 | Camera lifecycle, cleanup & AI unit tests | **PASS** | `live-camera.js` nguyên vẹn, cleanup đầy đủ, `pytest ai_engine/tests` 94 passed |
| 6 | Camera phần cứng thật & đo FPS / độ trễ AI live | **NOT VERIFIED** | Môi trường headless không có webcam vật lý |
| 7 | Khắc phục Browser Verifier dấu X & Responsive 4 mốc (`375`–`1440px`) | **PASS** | Đã chạy lại hoàn chỉnh; phát hiện & sửa lỗi tràn `34px` tại `375px` trên `/diem-danh` → tái kiểm chứng `0px` |
| 8 | Console errors & Keyboard navigation | **PASS** | `0` lỗi JS/React, `Esc`/Tabs/SearchInput hoạt động chuẩn |
| 9 | 8+ ảnh chụp bằng chứng không chứa PII / ảnh khuôn mặt | **PASS** | Đủ 9 ảnh sạch với dữ liệu tổng hợp |
| 10 | Build (`vite build`) & `tests/local-config.mjs` | **PASS** | Build `194ms`, `local-config.mjs` PASS, `0` DEV showcase trong `dist/` |
| 11 | Lint / Type checking & Production DB test | **NOT VERIFIED** | Chưa cài ESLint/TS; bảo vệ dữ liệu production |

### Vấn đề nhỏ đề xuất tối ưu tại Phase 04 (Responsive, Accessibility & Performance)
1. Thêm `align-content: start` trên `.main` / `.cc-page` để các card trên trang ít dữ liệu (như `/tai-khoan`) không bị kéo dãn chiều cao.
2. Áp dụng `React.lazy` + `Suspense` cho các page routes để chia nhỏ bundle JS `432.68 kB` (`127.90 kB` gzip).
3. Chuyển các inline style bố cục nhỏ (`display: flex`, `gap: 6`) sang utility class tập trung trong `pages.css` và xem xét dọn `data/demo.js` + `attendance-table.jsx`.

### Kết luận cuối cùng
- **Trạng thái nghiệm thu:** **APPROVED — Đủ điều kiện chuyển sang Phase 04 (Responsive, Accessibility & Performance).**
- Không tự động chuyển Phase 04, không commit, push hay deploy Railway.
