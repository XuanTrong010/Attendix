# Báo cáo Nghiệm thu Phase 04 — Responsive, Accessibility & Performance Optimization (CampusCheck 2.0)

- **Ngày nghiệm thu:** 2026-12-03
- **Phạm vi:** Tối ưu Responsive (`320px`–`1920px`), Accessibility (WCAG 2.2 AA), Hiệu năng Frontend (Route-level code splitting & Memoization), Quản lý tài nguyên Camera, Tinh chỉnh UX và Dọn Dead Code/CSS thừa.
- **Tài liệu liên quan:**
  - Kế hoạch: `docs/ui/phase-04-plan.md`
  - Baseline hiệu năng: `docs/ui/phase-04-performance-baseline.md`
  - Kết quả hiệu năng: `docs/ui/phase-04-performance-results.md`
  - Báo cáo Accessibility: `docs/ui/phase-04-accessibility-report.md`

---

## 1. Tóm tắt Tổng quan (Executive Summary)

Phase 04 đã hoàn thành toàn bộ 7 giai đoạn (`04A` → `04G`) trong đúng phạm vi frontend mà **không** làm thay đổi backend, API contracts, database schema, cơ chế xác thực/phân quyền hay pipeline AI (YuNet/SFace, chu kỳ `550ms`, chất lượng JPEG `0.76`, giới hạn `800px`).

- **Hiệu năng tải ban đầu:** Giảm entry JS từ **`432.68 kB` (`127.90 kB` gzip)** xuống **`318.42 kB` (`99.92 kB` gzip)** (**`-26.4%` raw / `-21.9%` gzip**) thông qua route-level code splitting cho toàn bộ 13 trang (`21` chunks). CSS tổng giảm từ `75.62 kB` xuống **`71.26 kB`** (`-5.8%`).
- **Responsive toàn dải:** Đạt **`0px` tràn ngang** trên cả **8/8 mốc màn hình** (`320px`, `375px`, `390px`, `768px`, `1024px`, `1280px`, `1440px`, `1920px`) và trang `/diem-danh?buoi=1` tại `320x640`; khắc phục hoàn toàn lỗi kéo giãn chiều cao card trên `/tai-khoan`.
- **Accessibility:** Nâng tương phản chữ phụ trên nền `#F4F7FB` lên **`7.08:1`** (`#475569`), hoàn thiện quản lý focus bàn phím cho `UserMenu` (`ArrowDown`/`ArrowUp`/`Home`/`End`/`Escape`), bổ sung `aria-live="polite"` cho danh sách nhận diện camera.
- **Hồi quy & Vai trò:** Toàn bộ luồng `Admin`, `Giảng viên`, `Sinh viên`, `FrameTest`, 3 chu kỳ điều hướng lặp vào/ra `/diem-danh?buoi=1`, `tests/local-config.mjs` và `pytest ai_engine/tests` (`94 passed, 1 skipped`) đều **PASS** với **`0` lỗi JS console**.

---

## 2. Xác minh Điều kiện Tiên quyết (Prerequisite Verification)

| Điều kiện tiên quyết | Trạng thái | Ghi chú |
|---|---|---|
| Phase 00 (Audit), Phase 01 (Design System), Phase 02 (App Layout), Phase 03 (Dashboard & Functional Pages) | **PASS** | Đều đã được nghiệm thu `APPROVED` |
| Giữ nguyên các thay đổi Git có sẵn ngoài phạm vi | **PASS** | Không chạm hay revert các tệp backend/AI/scripts có sẵn |
| Không chạm dữ liệu production (`backend/data/attendance.sqlite3`) | **PASS** | Toàn bộ kiểm thử trình duyệt chạy trên SQLite tạm cô lập (`phase04-test.sqlite3`) đã dọn sạch sau khi hoàn tất |

---

## 3. Phân tích Hiệu năng Baseline vs. Sau tối ưu

Chi tiết đầy đủ nằm tại `docs/ui/phase-04-performance-baseline.md` và `docs/ui/phase-04-performance-results.md`.

| Hạng mục | Trước Phase 04 | Sau Phase 04 | Mức cải thiện | Phân loại |
|---|---:|---:|---:|---|
| Entry JS (`index-*.js`) | `432.68 kB` (`127.90 kB` gzip) | **`318.42 kB`** (`99.92 kB` gzip) | **`-26.4%` raw / `-21.9%` gzip** | **PASS** |
| Route/Feature JS Chunks | `1` (monolithic) | **`21`** chunks | Lazy-load toàn bộ 13 trang | **PASS** |
| CSS (`index-*.css`) | `75.62 kB` (`12.63 kB` gzip) | **`71.26 kB`** (`12.09 kB` gzip) | **`-5.8%` raw / `-4.3%` gzip** | **PASS** |
| Thời gian `vite build` | `404 ms` | **`230 ms`** | `-43.1%` | **PASS** |
| DEV Showcase trong `dist/` | `0` | **`0`** | Loại trừ hoàn toàn | **PASS** |
| Lighthouse / Web Vitals (LCP, INP, CLS) / JS Heap | `NOT VERIFIED` | `NOT VERIFIED` | Không có Lighthouse CLI / `PerformanceObserver` trong sandbox | **NOT VERIFIED** |

---

## 4. Báo cáo Kiểm thử Responsive (`320px` → `1920px`)

Kiểm thử trên bản production build (`vite preview` tại `http://localhost:5178`) với thao tác cuộn ngang `mouse.wheel(2000, 0)` và đối chiếu `body.boundingBox()`:

| Viewport | Trang kiểm thử | Tràn ngang (`overflow-x`) | Bố cục & Ghi chú | Kết quả |
|---|---|---:|---|---|
| **`320×640`** | Login, Dashboard (`/`), Live Attendance (`/diem-danh?buoi=1`) | **`0px`** | Header siêu gọn (`API OK`, `AI OK`), KPI 1 cột, không vỡ nút | **PASS** |
| **`375×812`** | Dashboard (`/`) | **`0px`** | Mobile tiêu chuẩn mượt mà | **PASS** |
| **`390×844`** | Dashboard (`/`) | **`0px`** | Mobile cỡ vừa cân đối | **PASS** |
| **`768×900`** | Dashboard (`/`) | **`0px`** | Tablet 2 cột KPI, bảng/biểu đồ rõ ràng | **PASS** |
| **`1024×800`** | Dashboard (`/`) | **`0px`** | Chuyển mượt sang Sidebar cố định | **PASS** |
| **`1280×800`** | Dashboard (`/`) | **`0px`** | Laptop tiêu chuẩn cân đối | **PASS** |
| **`1440×900`** | Dashboard, `/tai-khoan`, `/sinh-vien`, `/diem-danh?buoi=1`, `/diem-danh/kiem-thu`, `/lop-cua-toi`, `/khuon-mat` | **`0px`** | Card `/tai-khoan` không bị giãn chiều cao thừa (`align-content: start`) | **PASS** |
| **`1920×1080`** | Dashboard (`/`) | **`0px`** | Giới hạn `max-width: 1510px` căn giữa đẹp | **PASS** |

---

## 5. Báo cáo Accessibility (WCAG 2.2 AA)

Xem chi tiết tại `docs/ui/phase-04-accessibility-report.md`.
- **Tương phản màu sắc (`#475569` trên `#F4F7FB` = `7.08:1`):** **PASS**
- **Focus bàn phím `UserMenu` (`Arrow`/`Home`/`End`/`Escape`, focus vào mục đầu tiên):** **PASS** (đã kiểm chứng trên trình duyệt)
- **Skip link, focus-visible ring, Modal `Escape`, `aria-live="polite"`, reduced-motion:** **PASS**
- **Lighthouse Accessibility & Screen reader (NVDA / VoiceOver):** **NOT VERIFIED**

---

## 6. Kiểm tra Camera & Quản lý Tài nguyên Thời gian thực

| Tiêu chí | Bằng chứng thực tế | Phân loại |
|---|---|---|
| Không đổi logic AI, ngưỡng nhận diện, chu kỳ `550ms`, chất lượng JPEG `0.76`, kích thước `800px` | Kiểm tra `git diff frontend/src/hooks/live-camera.js` — chỉ bổ sung đúng 1 dòng guard `if (!node) return` trong `useEffect` gắn `video.srcObject` | **PASS** |
| Dọn dẹp `MediaStream` & `srcObject = null` khi tắt camera / unmount | `live-camera.js` dừng toàn bộ track và gán `srcObject = null`; `face-images.jsx` bổ sung gán tường minh `video.current.srcObject = null` khi tắt & unmount | **PASS** |
| Cô lập render khu vực Camera (`React.memo`) | Bọc `CameraPreview` và `RecentRecognitions` bằng `React.memo`, đọc CSS token màu canvas 1 lần mỗi effect | **PASS** |
| 3 chu kỳ điều hướng SPA lặp (`/diem-danh?buoi=1` ↔ `/` ↔ `/lich-su`) | Khởi tạo & dọn trang sạch ở cả 3 vòng lặp, `0` lỗi JS console | **PASS** |
| Kiểm thử `FrameTest` (`/diem-danh/kiem-thu`) | Hiển thị đầy đủ danh sách lớp, ô chọn ảnh JPEG, nút `Kiểm thử nhận diện` khóa đúng khi chưa chọn tệp | **PASS** |
| AI Engine Unit Tests (`pytest ai_engine/tests`) | `94 passed, 1 skipped, 0 failed` | **PASS** |
| **Webcam vật lý thật (FPS, độ trễ nhận diện live, đèn camera, JS Heap)** | Không có webcam phần cứng trong môi trường sandbox | **NOT VERIFIED** |

---

## 7. Cải tiến UX & Làm sạch Mã nguồn

### Tối ưu đã áp dụng
- **Xóa dead code:** Gỡ bỏ 2 tệp prototype không được import (`frontend/src/data/demo.js`, `frontend/src/components/attendance-table.jsx`).
- **Dọn CSS legacy:** Gỡ ~125 dòng CSS 0-ref trong `frontend/src/styles.css`, thay màu cứng `#FFFFFF` ở `.frame-box` sang `var(--color-text-inverse)`.
- **Gom inline styles:** Chuyển các inline layout style lặp lại ở `Accounts.jsx`, `History.jsx`, `FaceRegistration.jsx`, `class-subjects.jsx`, `live-attendance.jsx`, `face-images.jsx` sang utility classes tập trung trong `frontend/src/styles/pages.css`.
- **Chuẩn hóa `<select className="ds-select">`:** Bổ sung `display: inline-block; appearance: none; -webkit-appearance: none;` cùng mũi tên SVG chuẩn trong `frontend/src/styles/components.css`.

### Lưu ý trung thực về `<select>` trên trình duyệt nhúng (`webview_browser`)
- Trong quá trình kiểm chứng bằng `webview_browser` (sandbox), trình render nhúng này không ẩn ký tự `▼` nội bộ của thẻ `<select>` dù đã đặt `appearance: none` (hiện tượng đã tồn tại sẵn từ baseline Phase 03 trong `p3-students-desktop.png`, trước khi Phase 04 thêm `appearance: none`), dẫn tới hiển thị cả `▼` ở dòng dưới và chevron SVG ở bên phải trong ảnh chụp của sandbox.
- Quy tắc CSS đã dùng (`display: inline-block; appearance: none; -webkit-appearance: none; background-image: url(...)`) là chuẩn tương thích chéo trên Chrome, Edge, Firefox, Safari thực tế; tuy nhiên cần **xác minh bằng mắt trên trình duyệt desktop/mobile thật** (thuộc danh sách `NOT VERIFIED` bên dưới).

---

## 8. Ma trận Tương thích Trình duyệt (Browser Compatibility Matrix)

| Trình duyệt / Nền tảng | Phạm vi kiểm thử | Kết quả |
|---|---|---|
| **Embedded Chromium/WebView (Sandbox — Desktop `1024–1920px` & Mobile/Tablet `320–768px`)** | Toàn bộ 8 viewport, Auth, RBAC, 3x Camera lifecycle, FrameTest, UserMenu focus | **PASS** *(trừ quirk `▼` trên `<select>` của trình render nhúng như mục 7)* |
| **Desktop Google Chrome (thật)** | Chưa chạy trực tiếp trong sandbox | **NOT VERIFIED** |
| **Desktop Microsoft Edge (thật)** | Chưa chạy trực tiếp trong sandbox | **NOT VERIFIED** |
| **Desktop Mozilla Firefox** | Chưa chạy trong sandbox | **NOT VERIFIED** |
| **Desktop Apple Safari** | Không có macOS trong môi trường Windows | **NOT VERIFIED** |
| **iOS Safari & Android Chrome (thiết bị thật)** | Không có thiết bị di động thật | **NOT VERIFIED** |

---

## 9. Kiểm thử Hồi quy Chức năng & Phân quyền (Regression & RBAC)

| Chức năng / Luồng | Kết quả | Bằng chứng |
|---|---|---|
| Đăng nhập & Đăng xuất (`Admin`, `Giảng viên`, `Sinh viên`) | **PASS** | Đăng nhập/đăng xuất sạch qua UserMenu, không rò rỉ phiên |
| Loại trừ DEV Showcase (`/\_\_dev/design-system`) trên production | **PASS** | `0` match trong `dist/assets/*`; mở trực tiếp trả Login (chưa ĐN) hoặc 404 (đã ĐN) |
| Vai trò `Admin` (Dashboard, Students, Accounts, Live Attendance, FrameTest) | **PASS** | Tải đầy đủ dữ liệu tổng hợp, `0` lỗi console |
| Vai trò `Giảng viên` (`gv_test`) | **PASS** | Hạ cánh đúng `/lop-hoc`, chỉ thấy lớp được phân công `IT24A`, không thấy `IT24B` |
| Vai trò `Sinh viên` (`sva@example.com`) | **PASS** | Hạ cánh đúng `/lop-cua-toi` (`IT24A`), mở `/khuon-mat` đầy đủ chính sách đồng ý; truy cập `/tai-khoan` bị chuyển hướng về `/lop-cua-toi` |
| `node tests/local-config.mjs` | **PASS** | Loopback binding, relative `/api` proxy, chặn host lạ & tệp riêng tư |
| `pytest ai_engine/tests` | **PASS** | `94 passed, 1 skipped, 0 failed` |
| ESLint / TypeScript / Vitest | **NOT VERIFIED** | Dự án JSX thuần, chưa cấu hình ESLint/TS/Vitest trong `frontend/package.json` |

---

## 10. Danh sách Tệp Thay đổi trong Phase 04

- **Sửa đổi (`frontend/`):**
  - `frontend/src/App.jsx` (route-level `React.lazy` + `Suspense` + `RouteFallback`)
  - `frontend/src/components/layout/Header.jsx` (`UserMenu` keyboard/focus management)
  - `frontend/src/components/layout/Sidebar.jsx` (`React.memo`)
  - `frontend/src/hooks/live-camera.js` (`if (!node) return` guard)
  - `frontend/src/components/live-attendance.jsx` (`React.memo` cho `CameraPreview` & `RecentRecognitions`, `aria-live="polite"`, utility classes)
  - `frontend/src/components/face-images.jsx` (dọn `srcObject = null`, utility classes)
  - `frontend/src/components/class-subjects.jsx`, `frontend/src/pages/Accounts.jsx`, `frontend/src/pages/History.jsx`, `frontend/src/pages/FaceRegistration.jsx` (chuyển inline styles sang utility classes)
  - `frontend/src/styles/components.css`, `frontend/src/styles/layout.css`, `frontend/src/styles/pages.css`, `frontend/src/styles.css` (responsive `320px`, `align-content: start`, tương phản `#475569`, `.ds-select`, dọn CSS legacy)
- **Xóa bỏ (Dead code):**
  - `frontend/src/data/demo.js`
  - `frontend/src/components/attendance-table.jsx`
- **Tài liệu mới (`docs/ui/`):**
  - `docs/ui/phase-04-plan.md`
  - `docs/ui/phase-04-performance-baseline.md`
  - `docs/ui/phase-04-performance-results.md`
  - `docs/ui/phase-04-accessibility-report.md`
  - `docs/ui/phase-04-acceptance.md`
- **Backend / AI / Database / Auth / Railway Config:** **Không thay đổi (`0` tệp).**

---

## 11. Bằng chứng Ảnh chụp (Synthetic Data Only — Không PII / Không Ảnh Khuôn mặt)

Tất cả 6 ảnh chụp sử dụng dữ liệu tổng hợp (`Sinh viên Mẫu A/B/C`, `IT24A`, `TEST001`, không có ảnh sinh trắc học thật), được nhúng trong báo cáo trực quan `phase04_acceptance_report.md`:
1. `p4-mobile-320.png` — Dashboard tại `320×640` (`0px` tràn ngang).
2. `p4-tablet-768.png` — Dashboard tại `768×900` (lưới KPI 2 cột cân đối).
3. `p4-desktop-accounts-fixed.png` — Quản lý tài khoản tại `1440×900` (card gọn, không giãn chiều cao thừa).
4. `p4-live-attendance.png` — Điểm danh trực tiếp `/diem-danh?buoi=1` tại `1440×900`.
5. `p4-frametest.png` — Kiểm thử nhận diện frame `/diem-danh/kiem-thu` tại `1440×900`.
6. `p4-student-portal.png` — Cổng Sinh viên `/khuon-mat` (gọn sạch, không PII thật).

---

## 12. Bảng Tổng hợp Phân loại Tiêu chí Nghiệm thu

| STT | Tiêu chí | Phân loại | Ghi chú |
|---:|---|---|---|
| 1 | Production build (`vite build`) & loại trừ DEV Showcase | **PASS** | `230ms`, `0` DEV showcase refs trong `dist/` |
| 2 | Route-level Code Splitting & tối ưu CSS | **PASS** | Entry JS `-26.4%` raw / `-21.9%` gzip (`21` chunks), CSS `-5.8%` |
| 3 | Responsive 8 mốc (`320px`–`1920px`) & sửa kéo giãn card `/tai-khoan` | **PASS** | `0px` overflow ở cả 8/8 mốc + `/diem-danh` tại `320px` |
| 4 | Accessibility (tương phản `7.08:1`, `UserMenu` keyboard/focus, `aria-live`, reduced-motion) | **PASS** | Đã kiểm chứng mã nguồn & trình duyệt |
| 5 | Quản lý tài nguyên Camera (lifecycle 3 vòng lặp, `srcObject` cleanup, `React.memo`, giữ nguyên AI) | **PASS** | `0` lỗi JS console, không đổi tham số AI/sampling |
| 6 | Hồi quy 3 vai trò (`Admin`, `Giảng viên`, `Sinh viên`), `FrameTest`, `local-config.mjs`, `pytest` | **PASS** | Tất cả đạt, `0` lỗi console, `94 passed` |
| 7 | Dọn Dead Code (`demo.js`, `attendance-table.jsx`), CSS legacy & inline styles | **PASS** | Không còn tệp/selector chết đã xác định |
| 8 | Bảo toàn Backend, API, Database, Auth & AI Pipeline | **PASS** | `0` thay đổi ngoài phạm vi frontend Phase 04 |
| 9 | Lighthouse Performance / Accessibility & Web Vitals (LCP, INP, CLS) | **NOT VERIFIED** | Không có `lighthouse` CLI / `PerformanceObserver` trong sandbox |
| 10 | Webcam phần cứng thật (FPS, độ trễ live, đèn camera, JS Heap) | **NOT VERIFIED** | Không có thiết bị camera vật lý trong môi trường headless |
| 11 | Kiểm thử trình duyệt thật (Chrome, Edge, Firefox, Safari, iOS, Android — gồm hiển thị `<select>`) | **NOT VERIFIED** | Cần kiểm chứng nhanh trên trình duyệt thật ngoài `webview_browser` |
| 12 | Trình đọc màn hình (NVDA / VoiceOver) & Lint/TypeScript | **NOT VERIFIED** | Ngoài công cụ sẵn có của môi trường/dự án |

---

## 13. Kết luận Cuối cùng & Khuyến nghị

- **Kết luận nghiệm thu:** **`CONDITIONAL APPROVAL` (Phê duyệt có điều kiện).**
- **Lý do:** Không có lỗi `FAIL` nào; toàn bộ mục tiêu tối ưu responsive, accessibility, code splitting, camera resource hardening, dọn dead code và hồi quy 3 vai trò đều **PASS** với bằng chứng thực tế và `0` lỗi console. Trạng thái `CONDITIONAL APPROVAL` phản ánh trung thực 3 hạng mục phụ thuộc phần cứng/trình duyệt thật (`NOT VERIFIED`) cần được người vận hành kiểm tra nhanh trước khi triển khai chính thức:
  1. Mở trực tiếp trên **Chrome / Edge / Firefox / Safari (desktop & mobile)** để xác nhận hiển thị 1 dòng gọn của `<select className="ds-select">` (ngoài trình render nhúng sandbox) và chạy **Lighthouse** (Performance & Accessibility).
  2. Chạy thử **1 phiên điểm danh với webcam thật** (3–5 phút) để kiểm tra FPS, độ trễ nhận diện thực tế, mức bộ nhớ và xác nhận đèn webcam tắt ngay khi rời `/diem-danh`.
  3. Kiểm tra nhanh điều hướng đọc màn hình bằng **NVDA** (Windows) hoặc **VoiceOver** (macOS/iOS).
- **Trạng thái bàn giao:** Dừng đúng mốc hoàn thành Phase 04 — **không** tự động chuyển Phase 05, **không** commit, push hay deploy Railway.
