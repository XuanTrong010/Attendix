# Báo cáo Kết quả Hiệu năng (Performance Results) — Sau Phase 04

- **Ngày đo:** 2026-12-03
- **Cấu hình build:** `vite v8.3.8` (`npm.cmd run build` trong `frontend/`), áp dụng route-level code splitting (`React.lazy` + `Suspense`), memoization có chọn lọc và dọn CSS/dead code.
- **Loại số liệu:** Số liệu build và kiểm thử cục bộ (Lab / Build metrics); **không** phải số liệu người dùng thực (RUM). Mọi hạng mục chưa đo được do giới hạn công cụ môi trường đều được ghi nhận trung thực là `NOT VERIFIED`.

---

## 1. So sánh Production Bundle Trước & Sau Phase 04

| Chỉ số | Baseline (Trước Phase 04) | Sau Phase 04 | Thay đổi | Đánh giá |
|---|---:|---:|---:|---|
| **Thời gian build (`vite build`)** | `404 ms` | **`230 ms`** | `-43.1%` | **PASS** |
| **Entry HTML (`dist/index.html`)** | `0.58 kB` (`0.36 kB` gzip) | `0.58 kB` (`0.36 kB` gzip) | `0%` | **PASS** |
| **Entry JS ban đầu (`dist/assets/index-*.js`)** | `432.68 kB` (`127.90 kB` gzip) | **`318.42 kB`** (**`99.92 kB`** gzip) | **`-114.26 kB` (`-26.4%` raw) / `-27.98 kB` (`-21.9%` gzip)** | **PASS** |
| **Số lượng JS chunks** | `1` (monolithic) | **`21`** (`1` entry + `15` route/feature chunks + `5` icon chunks) | Chia nhỏ theo route | **PASS** |
| **Tổng JS toàn bộ chunks (khi duyệt hết 13 trang)** | `432.68 kB` | `442.87 kB` (`442,865` bytes) | `+10.19 kB` (+2.4% overhead chia chunk) | Hợp lý (mỗi vai trò chỉ tải các trang được phép) |
| **CSS tổng (`dist/assets/index-*.css`)** | `75.62 kB` (`12.63 kB` gzip) | **`71.26 kB`** (**`12.09 kB`** gzip) | **`-4.36 kB` (`-5.8%` raw) / `-0.54 kB` (`-4.3%` gzip)** | **PASS** |
| **DEV Showcase trong `dist/`** | `0` | **`0`** | Không đổi | **PASS** |

---

## 2. Chi tiết Route-Level Chunks sau Code Splitting

| Chunk | Raw Size | Gzip Size | Ghi chú tải lười (Lazy Load) |
|---|---:|---:|---|
| `index-*.js` (Core Shell, Router, Design System, Auth) | `318.42 kB` | `99.92 kB` | Tải ban đầu cho mọi phiên |
| `Accounts-*.js` (Tài khoản, Duyệt ĐK, Yêu cầu lớp, Lớp của tôi) | `20.48 kB` | `5.82 kB` | Chỉ tải khi vào route liên quan |
| `live-attendance-*.js` (Camera Live Attendance & Canvas) | `17.88 kB` | `6.91 kB` | Chỉ tải khi mở phiên điểm danh |
| `Classes-*.js` (Quản lý lớp, Danh sách lớp, Môn theo lớp) | `16.41 kB` | `4.87 kB` | Chỉ tải khi vào `/lop-hoc` |
| `face-images-*.js` (Chụp/quản lý ảnh khuôn mặt) | `12.40 kB` | `4.74 kB` | Chỉ tải khi quản lý ảnh khuôn mặt |
| `FaceRegistration-*.js` (Cổng ĐK & Hàng đợi duyệt khuôn mặt) | `10.18 kB` | `3.76 kB` | Chỉ tải khi vào `/khuon-mat` hoặc `/duyet-khuon-mat` |
| `Dashboard-*.js` (Trang Tổng quan) | `7.61 kB` | `2.78 kB` | Chỉ tải khi vào `/` |
| `Students-*.js` (Quản lý sinh viên) | `6.84 kB` | `2.63 kB` | Chỉ tải khi vào `/sinh-vien` |
| `student-transfer-*.js` (Chuyển lớp sinh viên) | `5.84 kB` | `2.46 kB` | Chia tách thành phần phụ |
| `attendance-*.js` (Design System Attendance widgets) | `5.06 kB` | `2.01 kB` | Dùng chung cho Dashboard/Attendance |
| `Attendance-*.js` (Trang Điểm danh) | `4.52 kB` | `2.18 kB` | Chỉ tải khi vào `/diem-danh` |
| `FrameTest-*.js` (Kiểm thử nhận diện frame) | `3.94 kB` | `1.90 kB` | Chỉ tải khi Admin vào `/diem-danh/kiem-thu` |
| `History-*.js` (Lịch sử điểm danh) | `3.58 kB` | `1.50 kB` | Chỉ tải khi vào `/lich-su` |
| `academic-catalog-*.js` (Môn học / Ngành / Khóa) | `3.34 kB` | `1.51 kB` | Chỉ tải khi vào `/mon-hoc` |
| `management-*.js` & `attendance-selection-*.js` | `5.00 kB` | `2.25 kB` | Chia sẻ giữa các trang quản trị |

**Tác động thực tế theo vai trò:**
- **Màn hình Đăng nhập (chưa đăng nhập):** Giảm ngay **`114.26 kB` raw / `27.98 kB` gzip** JS không cần thiết.
- **Vai trò Sinh viên:** Không còn phải tải mã nguồn của `Dashboard`, `LiveAttendance`, `FrameTest`, `Classes`, `Students`, `History`, `academic-catalog`.
- **Vai trò Giảng viên:** Không phải tải `FrameTest`, `Accounts`, `FaceRegistration`.

---

## 3. Tối ưu Runtime & Camera Resource Management

| Hạng mục | Tối ưu đã thực hiện | Kết quả |
|---|---|---|
| **Cô lập re-render khu vực Camera** | Bọc `CameraPreview` và `RecentRecognitions` bằng `React.memo` (`frontend/src/components/live-attendance.jsx`), truyền prop ổn định (`videoRef`, `stream`, `facing`, `result`) và đọc màu CSS token 1 lần mỗi effect thay vì mỗi lần render. | **PASS** — Thao tác sửa trạng thái `draft` ở bảng điểm danh hoặc checkbox đồng ý không còn kích hoạt render lại canvas camera |
| **Cô lập Sidebar** | Bọc `Sidebar` bằng `React.memo` (`frontend/src/components/layout/Sidebar.jsx`). | **PASS** — Tránh re-render toàn bộ menu điều hướng khi nội dung trang thay đổi |
| **An toàn vòng đời MediaStream** | Thêm guard `if (!node) return` trong `live-camera.js` khi gắn `video.srcObject`; xóa tường minh `video.current.srcObject = null` khi tắt camera và unmount trong `face-images.jsx`. | **PASS** — 3 chu kỳ điều hướng lặp vào/ra `/diem-danh?buoi=1` đạt `0` lỗi JS console |
| **Bảo toàn AI & Sampling** | Không sửa chu kỳ lấy mẫu (`550ms`), chất lượng JPEG (`0.76`), giới hạn kích thước khung (`800px`), ngưỡng nhận diện, `generation` counter hay backend API. | **PASS** — `pytest ai_engine/tests` đạt `94 passed, 1 skipped` |
| **Route Suspense Fallback** | Thêm `<Suspense fallback={<RouteFallback />}>` dùng `SkeletonCard` + `SkeletonTable` sẵn có từ Design System Phase 01. | **PASS** — Chuyển trang mượt, không màn hình trắng |
| **Dọn Dead Code & CSS thừa** | Xóa 2 tệp prototype không dùng (`frontend/src/data/demo.js`, `frontend/src/components/attendance-table.jsx`), dọn ~125 dòng CSS legacy 0-ref trong `styles.css`. | **PASS** — Giảm CSS `-5.8%`, dễ bảo trì hơn |

---

## 4. Hạng mục Chưa thể Đo tự động trong Môi trường Sandbox (`NOT VERIFIED`)

| Chỉ số | Trạng thái | Lý do & Khuyến nghị |
|---|---|---|
| **Lighthouse Performance Score (CLI)** | **NOT VERIFIED** | Môi trường không cài `lighthouse` CLI; dự án không cài thêm dependency mới ngoài phạm vi. Chạy Lighthouse trong Chrome DevTools trên máy thật trước khi phát hành. |
| **Core Web Vitals (LCP, INP, CLS)** | **NOT VERIFIED** | Trình duyệt sandbox `webview_browser` chặn `page.evaluate` (không truy vấn được `PerformanceObserver`). Cần đo thực tế bằng Chrome DevTools Performance / Lighthouse. |
| **Camera FPS & Độ trễ AI trực tiếp trên webcam vật lý** | **NOT VERIFIED** | Môi trường kiểm thử không có thiết bị camera phần cứng. Cần thử trực tiếp với webcam thật trong 3–5 phút và kiểm tra đèn camera tắt ngay sau khi rời `/diem-danh`. |
| **JS Heap Memory Profiling** | **NOT VERIFIED** | Không có profiler heap tự động; cần chụp Heap Snapshot trước/sau khi mở và đóng camera trên trình duyệt thật. |
