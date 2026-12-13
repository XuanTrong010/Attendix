# Báo cáo Triển khai & Nghiệm thu Phase 02 — App Layout, Sidebar, Header & Login (CampusCheck)

- **Ngày hoàn tất:** 2026-12-02
- **Phạm vi:** Phase 02 — Chuyển đổi App Shell, Sidebar tối (`#122039`) có thu gọn/mở rộng, Mobile Navigation Drawer, Header/Breadcrumb/UserMenu và giao diện Đăng nhập/Xác thực chia 2 cột.
- **Kết luận nghiệm thu:** **APPROVED — Đủ điều kiện chuyển Phase 03.**

---

## 1. Tóm tắt điều hành (Executive Summary)

Phase 02 đã nâng cấp hoàn chỉnh bộ khung ứng dụng (App Shell) và màn hình xác thực của CampusCheck theo phong cách **Modern EdTech SaaS**, tái sử dụng toàn bộ hệ thống Design Tokens và Reusable Components từ Phase 01:

- **Sidebar `#122039` chuyên nghiệp:** Phân nhóm nghiệp vụ rõ ràng theo đúng vai trò thực tế (`Quản trị viên`, `Giảng viên`, `Sinh viên`), hỗ trợ thu gọn (`72px`) / mở rộng (`252px`) trên desktop và lưu trạng thái vào `localStorage`.
- **Mobile Navigation Drawer:** Hộp thoại `<dialog>` trượt từ cạnh trái với nền tối `#122039`, hỗ trợ phím `Escape`, đóng tự động khi chuyển trang và trả focus về nút kích hoạt.
- **Header nhất quán:** Nút thu gọn sidebar (desktop) / mở drawer (tablet & mobile), `Breadcrumb` phân cấp theo nhóm, trạng thái thực tế của `API` và `AI`, cùng `UserMenu` (avatar initials, họ tên/vai trò thực từ `/api/auth/profile`, Đổi mật khẩu, Đăng xuất — không thêm search giả hay thông báo giả).
- **AuthLayout & Login mới:** Bố cục chia 2 cột trên desktop (panel thương hiệu `#122039` bên trái + thẻ biểu mẫu sạch bên phải), 1 cột ưu tiên biểu mẫu trên mobile, bổ sung nút Hiện/Ẩn mật khẩu, giữ nguyên 100% API xác thực, chuyển hướng và kiểm soát bảo mật.

---

## 2. Xác minh điều kiện tiên quyết Phase 01

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Báo cáo Audit Phase 00 | **PASS** | Đã rà soát đầy đủ cấu trúc 16 routes và 3 vai trò người dùng |
| Báo cáo & Nghiệm thu Phase 01 | **PASS** | `docs/ui/phase-01-report.md` — trạng thái **APPROVED** |
| Baseline `npm.cmd run build` | **PASS** | 189ms trước khi bắt đầu Phase 02 |
| Baseline `node tests/local-config.mjs` | **PASS** | Loopback, `/api` proxy, chặn host lạ và tệp riêng tư |
| `CLAUDE.md` | Không tồn tại | Tuân thủ đầy đủ `docs/architecture.md` và `docs/ui/*` |

---

## 3. Kế hoạch triển khai đã thực hiện

1. Tạo cấu hình điều hướng và phân nhóm tuyến đường tập trung (`navigation.js`) chỉ chứa các route tồn tại thực tế.
2. Xây dựng bộ layout module hóa tại `frontend/src/components/layout/` (`Sidebar`, `SidebarGroup`, `SidebarItem`, `MobileNavigation`, `Header`, `ServiceStatus`, `UserMenu`, `AppLayout`, `MainContent`, `AuthLayout`).
3. Nâng cấp `AuthForm` và `PasswordEditor` trong `admin-area.jsx` (thêm Hiện/Ẩn mật khẩu, `Alert`, `StatusBadge`, trạng thái `loading`).
4. Tạo stylesheet `frontend/src/styles/layout.css` dùng 100% token từ `tokens.css`, dọn bỏ các rule layout cũ trùng lặp trong `styles.css`.
5. Kết nối `App.jsx` với `AppLayout` và `AuthForm` giữ nguyên toàn bộ route bảo vệ, quyền vai trò và DEV showcase.

---

## 4. Thay đổi kiến trúc & bố cục

- **Tách hoàn toàn luồng chưa đăng nhập khỏi App Shell:** Khi chưa có phiên hợp lệ (`!role`), ứng dụng render trực tiếp `AuthLayout` thay vì đặt form đăng nhập lệch bên trong khung sidebar rỗng.
- **Tách trạng thái tải/lỗi phiên (`cc-session-screen`):** Hiển thị thẻ căn giữa gọn gàng với logo CampusCheck và nút Thử lại khi mất kết nối `/api/auth/session`.
- **Cô lập `ServiceStatus` bằng `React.memo`:** Polling 45 giây của `/api/health` và `/api/health/ai` không gây re-render lên toàn bộ `AppLayout`.
- **Cấu trúc Sidebar phân nhóm theo vai trò:**
  - `admin`: *Tổng quan* (1), *Đào tạo* (3: Lớp sinh hoạt, Môn học, Sinh viên), *Điểm danh* (2: Điểm danh, Lịch sử điểm danh), *Quản trị & phê duyệt* (4: Tài khoản, Duyệt tài khoản, Duyệt khuôn mặt, Yêu cầu vào lớp).
  - `teacher`: *Tổng quan* (1), *Đào tạo* (2), *Điểm danh* (2), *Yêu cầu lớp* (1).
  - `student`: *Không gian sinh viên* (2: Lớp của tôi, Đăng ký khuôn mặt).

---

## 5. Component tái sử dụng từ Phase 01

- `Button`, `IconButton`, `buttonClass`
- `Input`
- `Card`
- `Avatar`, `StatusBadge`, `Breadcrumb`
- `Modal`, `Alert`, `Loading`, `EmptyState`, `ErrorState`, `ToastProvider`

---

## 6. Danh sách Component tạo mới & chỉnh sửa

### Tạo mới
- `frontend/src/components/layout/navigation.js` — Định nghĩa route, vai trò, phân nhóm sidebar và breadcrumb.
- `frontend/src/components/layout/Sidebar.jsx` — `Sidebar`, `SidebarGroup`, `SidebarItem`, `MobileNavigation`.
- `frontend/src/components/layout/Header.jsx` — `Header`, `ServiceStatus`, `UserMenu`.
- `frontend/src/components/layout/AppLayout.jsx` — `AppLayout`, `MainContent` (kèm lưu trạng thái thu gọn `localStorage`).
- `frontend/src/components/layout/AuthLayout.jsx` — Split-screen desktop & single-column mobile cho nhóm trang xác thực.
- `frontend/src/components/layout/index.js` — Barrel export.
- `frontend/src/styles/layout.css` — CSS cho toàn bộ shell, sidebar, header, drawer và auth layout (0 màu hex hardcode trong CSS rules).

### Chỉnh sửa
- `frontend/src/App.jsx` — Dùng `AppLayout` cho trang đã xác thực, `cc-session-screen` cho trạng thái phiên, `AuthForm` cho trang chưa đăng nhập; giữ nguyên toàn bộ routes, quyền và DEV showcase.
- `frontend/src/components/admin-area.jsx` — Nâng cấp `AuthForm` & `PasswordEditor` (Show/Hide mật khẩu, `AuthLayout`, tab chuyển chế độ theo route thật, `Alert`/`StatusBadge`/`Button loading`); giữ nguyên `useSession` và mọi API.
- `frontend/src/styles.css` — Import `./styles/layout.css`, xóa ~152 dòng CSS shell/sidebar/topbar/profile cũ đã được thay thế.
- `frontend/src/pages/DevShowcase.jsx` — Đổi 1 class icon `.brand-mark` → `.cc-brand-mark` sau khi dọn CSS cũ.

---

## 7. Danh sách tệp thay đổi (11 file code + 1 file báo cáo)

- **Tạo mới (8):** `frontend/src/components/layout/{navigation.js,Sidebar.jsx,Header.jsx,AppLayout.jsx,AuthLayout.jsx,index.js}`, `frontend/src/styles/layout.css`, `docs/ui/phase-02-report.md`.
- **Chỉnh sửa (4):** `frontend/src/App.jsx`, `frontend/src/components/admin-area.jsx`, `frontend/src/styles.css`, `frontend/src/pages/DevShowcase.jsx`.
- **Không thay đổi:** `backend/`, `ai_engine/`, `shared/`, `scripts/`, `frontend/src/api.js`, `frontend/src/hooks/`, các trang chức năng (`Dashboard`, `Attendance`, `Students`, `Classes`, `History`, `Accounts`, `FaceRegistration`, `FrameTest`).

---

## 8. Dependencies thêm mới

**0 dependency mới.** Tiếp tục tái sử dụng `react`, `react-router-dom`, `lucide-react`, `tailwindcss` và `@fontsource/be-vietnam-pro`.

---

## 9. So sánh Trước & Sau (Before vs After)

| Hạng mục | Trước Phase 02 | Sau Phase 02 |
|---|---|---|
| **Màn hình Đăng nhập** | Card lệch trái nằm trong App Shell + Sidebar trống chỉ có 2 link | Split-screen hiện đại (Desktop: panel `#122039` + thẻ form căn giữa; Mobile: 1 cột ưu tiên form) |
| **Nhập mật khẩu** | Không có nút hiện/ẩn mật khẩu | Có nút Hiện/Ẩn mật khẩu (`Eye`/`EyeOff`, `aria-pressed`, `aria-label`) |
| **Sidebar Desktop** | Nền trắng `#FFFFFF`, 10 mục phẳng không phân nhóm, không thu gọn được | Nền tối `#122039`, 4 nhóm rõ ràng, thu gọn `72px` / mở rộng `252px` lưu `localStorage` |
| **Mobile Drawer** | Dùng chung `Modal` nền sáng | Drawer tối `#122039` chuyên biệt, nút đóng rõ nét, tự đóng khi điều hướng, hỗ trợ `Esc` |
| **Header & User Menu** | `<details>` đơn giản, không có avatar initials hay điều hướng mũi tên | Sticky header có nút toggle sidebar, `Breadcrumb` phân cấp, `Avatar` initials, `UserMenu` (`role="menu"`, phím mũi tên/`Esc`) |

---

## 10. Kết quả kiểm thử Responsive (Trình duyệt thực tế trên `http://localhost:5176`)

Kiểm thử thực tế với backend cô lập tạm thời (`127.0.0.1:8016`, SQLite tạm trong scratch, không chạm dữ liệu thật):

| Viewport | Kiểm tra | Kết quả |
|---|---|---|
| **`1440x900`** | Auth split-screen, Sidebar mở rộng (`252px`), Sidebar thu gọn (`72px`), UserMenu mở, không tràn ngang | **PASS** (đã phát hiện & sửa 1 thanh cuộn ngang nhỏ ở sidebar thu gọn `72px`, tái kiểm chứng sạch hoàn toàn) |
| **`1024x800`** | Sidebar (`252px`) + Header (`757x64`), không tràn ngang (`body: 1009px`) | **PASS** |
| **`768x900`** | Ẩn sidebar desktop, hiển thị nút mở mobile drawer, header gọn, không tràn ngang (`768x900`) | **PASS** |
| **`375x812`** | Login 1 cột (`375x749`), Header gọn (`API OK`/`AI OK`/Avatar), Mobile drawer (`296x812`), không tràn ngang | **PASS** |

---

## 11. Kết quả kiểm thử Accessibility & Console

- **Landmarks & ARIA:** `skip-link`, `<aside>`, `<nav aria-label="Điều hướng chính">`, `<header>`, `<main id="main" tabIndex={-1}>`, `Breadcrumb` (`aria-current="page"`), `UserMenu` (`aria-haspopup="menu"`, `aria-expanded`, `role="menu"`, `role="menuitem"`).
- **Điều hướng bàn phím:** `Escape` đóng `UserMenu`, đóng `PasswordEditor` modal, đóng `MobileNavigation` drawer và trả focus về nút kích hoạt; phím mũi tên chuyển mục trong `UserMenu`; Show/Hide mật khẩu cập nhật `aria-pressed` và `aria-label`.
- **Console errors:** **0 lỗi JS/React** trong toàn bộ kịch bản kiểm thử (chỉ có HTTP `401` kỳ vọng khi chưa đăng nhập và khi thử sai mật khẩu).

---

## 12. Kết quả kiểm thử Hồi quy Xác thực & Điều hướng

| Kịch bản | Kết quả | Bằng chứng thực tế |
|---|---|---|
| Truy cập `/sinh-vien` khi chưa đăng nhập | **PASS** | Chặn hiển thị nội dung bảo vệ, render `AuthLayout` (`Đăng nhập · CampusCheck`) |
| Đăng nhập sai mật khẩu | **PASS** | `POST /api/auth/login` trả `401`, hiển thị `[role="alert"]` `"Tên đăng nhập hoặc mật khẩu không đúng."` |
| Đăng nhập thành công (`phase02admin`) | **PASS** | Giữ đúng luồng return-to (`/sinh-vien`), chuyển trang `/`, `/lop-hoc`, `/diem-danh` mượt mà |
| Thu gọn & giữ trạng thái Sidebar sau reload | **PASS** | Thu gọn về `72px`, tải lại trang vẫn giữ `72px` nhờ `localStorage`, mở lại về `252px` |
| Chuyển trang & Active state + Breadcrumb | **PASS** | `Lớp sinh hoạt` → `/lop-hoc`, `Sinh viên` → `/sinh-vien` (`CampusCheck > Đào tạo > Sinh viên`) |
| Mở `Đổi mật khẩu` từ UserMenu | **PASS** | Mở `Modal` (`dialog[open]`), đóng bằng `Escape` |
| Mở Drawer mobile & điều hướng | **PASS** | Bấm `Điểm danh` trong drawer → điều hướng `/diem-danh` và tự đóng drawer |
| Đăng xuất & kiểm tra bảo vệ sau đăng xuất | **PASS** | Trở về màn hình đăng nhập; truy cập lại `/diem-danh` bị chặn |
| Kiểm thử giao diện vai trò `teacher` & `student` trực tiếp | **NOT VERIFIED** | Môi trường test cô lập chỉ khởi tạo tài khoản `admin`; cấu hình phân nhóm `teacher`/`student` đã đối chiếu khớp 100% route cũ trong `navigation.js` |

---

## 13. Kết quả Build, Lint & Automated Tests

| Kiểm tra | Phase 01 Baseline | Phase 02 Final | Kết quả |
|---|---|---|---|
| `npm.cmd run build` | PASS (189ms; JS `392.59 kB` / gzip `117.75 kB`; CSS `59.03 kB` / gzip `10.81 kB`) | PASS (203ms; JS `407.34 kB` / gzip `121.27 kB`; CSS `70.52 kB` / gzip `12.24 kB`) | **PASS** |
| `node tests/local-config.mjs` | PASS | PASS | **PASS** |
| DEV Showcase trong `dist/` | `0` match | `0` match | **PASS** |
| Lint / Type checking | Chưa cấu hình | Chưa cấu hình (JSX thuần, không cài ESLint/TS) | **NOT VERIFIED** |

---

## 14. Vấn đề & Giới hạn đã biết

1. Nội dung bên trong các trang chức năng (Dashboard hero gradient, bảng Sinh viên/Lịch sử/Khuôn mặt) được cố ý giữ nguyên theo giới hạn phạm vi Phase 02 và sẽ nâng cấp ở Phase 03.
2. Ở chế độ sidebar thu gọn `72px`, tooltip dùng thuộc tính `title` chuẩn trình duyệt kết hợp `aria-label` để không bị cắt bởi vùng cuộn `overflow-y: auto` của thanh điều hướng.
3. E2E trực tiếp cho tài khoản `teacher` và `student` chưa chạy do backend tạm chỉ tạo tài khoản `admin` (sẽ xác minh đầy đủ khi kiểm thử hồi quy đa vai trò ở Phase 05).

---

## 15. Bảng Kiểm tra Nghiệm thu Phase 02

| STT | Tiêu chí | Phân loại | Bằng chứng |
|---:|---|---|---|
| 1 | Xác minh điều kiện Phase 01 & baseline | **PASS** | Phase 01 APPROVED, baseline build & test PASS |
| 2 | AppLayout, Sidebar `#122039`, Header, Breadcrumb, UserMenu, MobileNavigation, AuthLayout | **PASS** | Tạo mới đầy đủ tại `frontend/src/components/layout/` |
| 3 | Sidebar Desktop thu gọn/mở rộng, lưu trạng thái, phân nhóm hợp lý | **PASS** | `252px` ↔ `72px`, persist qua reload, 0 thanh cuộn ngang thừa |
| 4 | Mobile Drawer hỗ trợ `Esc`, tự đóng khi điều hướng, trả focus | **PASS** | Đã kiểm chứng thực tế tại `375x812` |
| 5 | Header không thêm search/notification giả, hiển thị user & API/AI thật | **PASS** | `ServiceStatus` + `UserMenu` dùng dữ liệu thật từ `/api/auth/profile` |
| 6 | Login split-screen desktop & 1 cột mobile, Show/Hide mật khẩu, giữ nguyên API auth | **PASS** | Xác minh đăng nhập sai/đúng, toggle mật khẩu, đăng xuất |
| 7 | Responsive tại `375px`, `768px`, `1024px`, `1440px` | **PASS** | Không tràn ngang ở cả 4 kích thước |
| 8 | Accessibility, điều hướng bàn phím & `0` lỗi console | **PASS** | `0` lỗi JS, `Esc`/ARIA/focus ring hoạt động chuẩn |
| 9 | Không sửa backend, API, DB, Auth logic, AI hoặc trang chức năng | **PASS** | 0 thay đổi ngoài phạm vi Phase 02 |
| 10 | Build & Automated Test (`local-config.mjs`) | **PASS** | `vite build` 203ms & `local-config.mjs` PASS |
| 11 | Lint / Type checking | **NOT VERIFIED** | Dự án chưa cấu hình ESLint / TypeScript |
| 12 | 7 ảnh chụp bằng chứng trực quan | **PASS** | Đủ 7 ảnh desktop/tablet/mobile đã kiểm tra trực quan |

---

## 16. Mức độ sẵn sàng cho Phase 03

- **Kết luận cuối cùng:** **APPROVED — Đủ điều kiện chuyển Phase 03 (Dashboard & Các trang chức năng).**
- Dừng tại đây theo đúng quy trình, không tự động commit, push, deploy hay triển khai Phase 03.
