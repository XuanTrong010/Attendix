# Báo cáo Kiểm toán Accessibility (WCAG 2.2 AA) — Phase 04

- **Ngày kiểm toán:** 2026-12-03
- **Tiêu chuẩn tham chiếu:** WCAG 2.2 Level AA
- **Phạm vi kiểm tra:** Hệ thống Design Tokens (`tokens.css`), Component UI (`components.css`, `ui/*`), App Layout (`Sidebar.jsx`, `Header.jsx`, `layout.css`), và toàn bộ 13 trang chức năng trên bản production build (`vite preview`).

---

## 1. Độ tương phản Màu sắc (Color Contrast — WCAG 1.4.3 & 1.4.11)

| Thành phần / Bối cảnh | Màu chữ / Viền | Màu nền | Tỷ lệ tương phản | Chuẩn AA | Kết quả |
|---|---|---|---:|---:|---|
| Chữ chính (`--color-text-primary`) | `#0F172A` | `#FFFFFF` / `#F4F7FB` | `17.85:1` / `16.65:1` | `>= 4.5:1` | **PASS** |
| **Chữ phụ nâng cấp Phase 04 (`--color-text-muted-strong`)** tại `.cc-page-header-text p`, `.ds-breadcrumb-link`, `.ds-breadcrumb-muted`, `.ds-pagination`, `.cc-rate-meta` | `#475569` | `#F4F7FB` | **`7.08:1`** (cũ `#64748B`: `4.42:1`) | `>= 4.5:1` | **PASS** (đạt cả mức AAA `7:1`) |
| Chữ phụ trên bề mặt thẻ trắng (`--color-text-secondary`) | `#64748B` | `#FFFFFF` | `4.76:1` | `>= 4.5:1` | **PASS** |
| Nút chính (`--color-primary` + `--color-text-inverse`) | `#FFFFFF` | `#2563EB` | `5.17:1` | `>= 4.5:1` | **PASS** |
| Nút chính hover (`--color-primary-hover`) | `#FFFFFF` | `#1D4ED8` | `6.70:1` | `>= 4.5:1` | **PASS** |
| Chữ trong Sidebar tối (`#FFFFFF` / `#CBD5E1`) | `#FFFFFF` / `#CBD5E1` | `#122039` | `16.25:1` / `10.91:1` | `>= 4.5:1` | **PASS** |
| Trạng thái Semantic (`Success` `#15803D`, `Warning` `#B45309`, `Danger` `#B91C1C`) trên nền nhạt tương ứng | Semantic text tokens | Semantic bg tokens | `>= 5.0:1` | `>= 4.5:1` | **PASS** |
| Trạng thái không phụ thuộc hoàn toàn vào màu sắc | Nhãn tiếng Việt + chấm/biểu tượng | Badge / Alert / Pill | Đầy đủ text + icon | WCAG 1.4.1 | **PASS** |

---

## 2. Điều hướng Bàn phím & Quản lý Focus (WCAG 2.1.1, 2.4.3, 2.4.7)

| Hạng mục | Thực hiện & Kiểm chứng | Kết quả |
|---|---|---|
| **Skip-to-content link (`.skip-link`)** | Có sẵn trong `AppLayout`, hiển thị rõ ràng khi nhận focus bàn phím đầu tiên và nhảy trực tiếp tới `#main-content`. | **PASS** |
| **Focus ring rõ ràng (`:focus-visible`)** | Áp dụng đồng nhất qua `--focus-ring-width` (`2px`), `--focus-ring-color` (`#2563EB`), `--focus-ring-offset` (`2px`) trên nút, link, input, select, tab. | **PASS** |
| **UserMenu keyboard navigation (Nâng cấp Phase 04B)** | Trong `frontend/src/components/layout/Header.jsx`: khi mở menu, focus tự động chuyển vào `[role="menuitem"]` đầu tiên; hỗ trợ đầy đủ `ArrowDown`, `ArrowUp`, `Home`, `End`, `Escape` và trả focus về nút kích hoạt sau khi đóng. Đã xác minh trực tiếp trên trình duyệt (`menuVisibleOpen: true`, focus vào `"Đổi mật khẩu"`, `Escape` đóng `menuVisibleAfterEscape: false`). | **PASS** |
| **Modal / Dialog & Mobile Drawer** | Hỗ trợ đóng bằng phím `Escape`, backdrop click, nút đóng có `aria-label` tiếng Việt, và native `<dialog>` trapping. | **PASS** |
| **Tabs (WAI-ARIA)** | `Tabs` sử dụng `role="tablist"`, `role="tab"`, `aria-selected` và điều hướng bàn phím chuẩn. | **PASS** |
| **Không bẫy bàn phím (No Keyboard Trap)** | Đã xác minh các luồng Login, UserMenu, Mobile Drawer, Modal không làm kẹt focus. | **PASS** |

---

## 3. Ngữ nghĩa HTML, ARIA & Chuyển động Giảm thiểu (WCAG 1.3.1, 4.1.2, 4.1.3)

| Hạng mục | Chi tiết kiểm tra | Kết quả |
|---|---|---|
| **Landmarks** | Đầy đủ `<aside>`/`<nav aria-label="...">`, `<header>`, `<main id="main-content">`. | **PASS** |
| **Cấu trúc Heading (`h1` → `h2` → `h3`)** | Mỗi trang có đúng 1 thẻ `<h1>` trong `PageHeader` hoặc tiêu đề trang chính, tiêu đề thẻ dùng `<h2>`/`<h3>` nhất quán. | **PASS** |
| **Form Labels & Errors** | Tất cả `Input`, `Select`, `Textarea`, `Checkbox`, `Radio` đều liên kết `<label htmlFor>` (hoặc `sr-only` + `aria-labelledby`), hỗ trợ `aria-invalid`, `aria-describedby` và thông báo lỗi `role="alert"`. | **PASS** |
| **Live Regions (Nâng cấp Phase 04B)** | `ToastProvider` dùng live region cho phản hồi thao tác; bổ sung `aria-live="polite"` cho vùng `.live-detections` trong `live-attendance.jsx` để công bố trạng thái nhận diện camera kịp thời. | **PASS** |
| **Reduced Motion (`prefers-reduced-motion: reduce`)** | Đã hỗ trợ tắt transition/animation trên toàn bộ `components.css` và `layout.css`. | **PASS** |
| **Touch Target Size (WCAG 2.5.8)** | Các nút bấm, icon button, control biểu mẫu đạt chiều cao tối thiểu `>= 36–40px` trên desktop và `40–44px` trên di động (`font-size: 16px` ở `< 640px` chống iOS auto-zoom). | **PASS** |

---

## 4. Hạng mục Chưa thể Xác minh trong Môi trường Sandbox (`NOT VERIFIED`)

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| **Điểm Lighthouse Accessibility / axe-core tự động** | **NOT VERIFIED** | Môi trường không cài `lighthouse` / `axe` CLI và không thêm dependency ngoài phạm vi. |
| **Kiểm thử trình đọc màn hình thực tế (NVDA / VoiceOver / TalkBack)** | **NOT VERIFIED** | Không thể chạy screen reader âm thanh trên môi trường headless; khuyến nghị kiểm thử thủ công với NVDA (Windows) hoặc VoiceOver (macOS/iOS) trước khi go-live. |
