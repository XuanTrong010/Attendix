# Kế hoạch Triển khai Phase 04 — Responsive, Accessibility & Performance Optimization (CampusCheck 2.0)

- **Ngày lập kế hoạch:** 2026-12-03
- **Điều kiện tiên quyết:** Phase 00 (Audit), Phase 01 (Design System — APPROVED), Phase 02 (App Layout — APPROVED), Phase 03 (Dashboard & Functional Pages — APPROVED).
- **Mục tiêu:** Tối ưu responsive (`320px` → `1920px`), chuẩn hóa Accessibility (hướng tới WCAG 2.2 AA), tối ưu hiệu năng tải trang & runtime (route-level code splitting, memoization đúng chỗ), rà soát quản lý tài nguyên Camera/MediaStream, tinh chỉnh UX (`Select`, căn dọc card), và dọn sạch dead code/CSS thừa — **giữ nguyên 100% nhận diện thương hiệu, business logic, API, auth và pipeline AI**.

---

## Lộ trình các Subphase (04A → 04G)

### Phase 04A — Responsive Optimization (`320px`, `375px`, `390px`, `768px`, `1024px`, `1280px`, `1440px`, `1920px`)
- Khắc phục giãn chiều cao thừa của các Card trên trang ít nội dung (`align-content: start` trên `.main` và `.cc-page`).
- Tối ưu mốc màn hình siêu hẹp `320px`:
  - Thu gọn khoảng cách/padding header (`<= 360px`) để nút menu, tiêu đề rút gọn, `API OK`, `AI OK` và avatar không bao giờ tràn ngang.
  - Chuyển `.cc-kpi-grid` và `.cc-class-card-actions` sang 1 cột dưới `360px`; tinh chỉnh `.cc-auth-tabs` vừa khít `320px`.
  - Đảm bảo `.ds-dialog`, `.cc-mobile-drawer` và bảng `.ds-table-scroll` hoạt động mượt từ `320px` đến `1920px`.

### Phase 04B — Accessibility Optimization (WCAG 2.2 AA)
- Nâng độ tương phản chữ phụ trên nền `#F4F7FB` (từ `#64748B` `4.42:1` lên `#475569` `7.08:1` tại `.cc-page-header-text p`, `.ds-breadcrumb-link`, `.ds-pagination`, `.cc-rate-meta`).
- Bổ sung quản lý focus bàn phím đầy đủ cho `UserMenu` (mở bằng phím chuyển focus vào mục đầu tiên, hỗ trợ `ArrowDown`/`ArrowUp`/`Home`/`End`/`Escape`, trả focus về nút kích hoạt).
- Rà soát cấu trúc heading (`h1` → `h2` → `h3`), vùng `aria-live="polite"` cho thông báo camera/trạng thái nhận diện, và đảm bảo mọi trạng thái luôn kết hợp nhãn tiếng Việt + biểu tượng/chấm màu (không dựa hoàn toàn vào màu sắc).

### Phase 04C — Frontend Performance Optimization
- Áp dụng **Route-level Code Splitting (`React.lazy` + `Suspense`)** trong `frontend/src/App.jsx` cho toàn bộ 13 trang chức năng kèm `RouteFallback` skeleton nhẹ để giảm mạnh dung lượng JS tải ban đầu (nhất là màn hình Login và từng vai trò).
- Áp dụng `React.memo` có chọn lọc cho `CameraPreview`, `RecentRecognitions` (`live-attendance.jsx`) và `Sidebar` (`Sidebar.jsx`) để tránh re-render và vẽ lại canvas không cần thiết khi người dùng thao tác bảng điểm danh hoặc checkbox.
- Giữ nguyên cấu trúc debounce, phân trang và không lưu dữ liệu sinh viên/sinh trắc học vào bộ nhớ trình duyệt mới.

### Phase 04D — Camera & Real-Time Resource Hardening
- Giữ nguyên 100% logic AI, ngưỡng nhận diện, chu kỳ gửi frame (`550ms`), chất lượng JPEG (`0.76`), độ phân giải (`800px`) và API contracts.
- Thêm bảo vệ an toàn `if (!node) return` trong `useEffect` gắn `video.srcObject` tại `frontend/src/hooks/live-camera.js` để tránh lỗi khi unmount nhanh.
- Dọn `video.current.srcObject = null` tường minh khi tắt camera hoặc unmount `PhotoEditor` trong `frontend/src/components/face-images.jsx` giúp giải phóng `MediaStream` kịp thời.
- Đọc màu vẽ canvas từ CSS tokens một lần trong `CameraPreview` và cô lập bằng `React.memo` để tránh gián đoạn frame realtime.

### Phase 04E — UX Optimization
- Chuẩn hóa hiển thị `<select className="ds-select">` xuyên suốt các trình duyệt (Chrome, Edge, Firefox, Safari) với `appearance: none` và mũi tên SVG sắc nét, khắc phục lỗi mũi tên bị xuống dòng trên Chromium/WebView.
- Đồng bộ trải nghiệm loading skeleton, empty state, error state có retry và toast phản hồi.

### Phase 04F — Code Quality & Dead Code Cleanup
- Dọn các selector CSS legacy đã có `0` tham chiếu trong `frontend/src/styles.css` (`.page-heading`, `.class-grid`, `.class-card*`, `.class-summary`, `.real-class-card`, `.admin-login`, `.setup-note`, `.query-state`, `.success-state`, `.icon-tile--blue`, `.class-lineage`, `.class-actions`, `.avatar`).
- Gom các inline layout style lặp lại trong `Accounts.jsx`, `History.jsx`, `FaceRegistration.jsx`, `class-subjects.jsx`, `live-attendance.jsx`, `face-images.jsx` về các utility class gọn trong `pages.css`.
- Loại bỏ 2 tệp prototype chết không còn được import (`frontend/src/data/demo.js`, `frontend/src/components/attendance-table.jsx`).

### Phase 04G — Integrated Verification & Reporting
- Chạy `npm.cmd run build`, `node tests/local-config.mjs`, `pytest ai_engine/tests`.
- Đo lại bundle chunks, kiểm thử đa kích thước (`320px` → `1920px`), lặp điều hướng vào/ra `/diem-danh`, kiểm thử `FrameTest`, vai trò `admin`, `teacher`, và `student` trên backend cô lập tạm thời.
- Lập đầy đủ 4 báo cáo: `phase-04-performance-baseline.md`, `phase-04-performance-results.md`, `phase-04-accessibility-report.md`, `phase-04-acceptance.md`.
