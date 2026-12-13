# CampusCheck Design System

Tài liệu đặc tả hệ thống thiết kế (Design System) theo phong cách **Modern EdTech SaaS** — sạch sẽ, chuyên nghiệp, tối giản và mang tính học thuật cho dự án CampusCheck.

- **Nguồn token tập trung:** `frontend/src/styles/tokens.css`
- **Style component tái sử dụng:** `frontend/src/styles/components.css`
- **Showcase môi trường phát triển (DEV-only):** `/__dev/design-system` (chỉ tồn tại khi `import.meta.env.DEV === true`, tự động loại bỏ khỏi production bundle).

---

## 1. Bảng màu (Color Tokens)

Không hardcode mã màu hex trực tiếp trong component. Luôn dùng CSS custom properties định nghĩa tại `frontend/src/styles/tokens.css`.

### Màu thương hiệu & bề mặt

| Token | Giá trị | Mục đích sử dụng |
|---|---|---|
| `--color-primary` | `#2563EB` | Nút chính, liên kết, trạng thái đang chọn, focus ring |
| `--color-primary-hover` | `#1D4ED8` | Trạng thái hover của nút/liên kết chính |
| `--color-primary-light` | `#EFF6FF` | Nền nhẹ cho badge thông tin, icon tile, trạng thái active |
| `--color-sidebar` | `#122039` | Nền Sidebar điều hướng (Phase 02) và thanh tiêu đề tối |
| `--color-bg` | `#F4F7FB` | Nền trang tổng thể (canvas) |
| `--color-surface` | `#FFFFFF` | Nền thẻ (Card), bảng, modal, input |
| `--color-muted` | `#F1F5F9` | Nền phụ, trạng thái disabled, skeleton, nút ghost hover |
| `--color-border` | `#E2E8F0` | Đường viền card, bảng, đường phân cách |
| `--color-border-strong` | `#CBD5E1` | Đường viền input/select/nút secondary |
| `--color-text-primary` | `#0F172A` | Tiêu đề, nội dung chính (tương phản 17.9:1 trên `#FFFFFF`) |
| `--color-text-secondary` | `#64748B` | Chú thích, nhãn phụ, metadata (tương phản 4.76:1 trên `#FFFFFF`) |
| `--color-text-muted-strong` | `#475569` | Nội dung phụ cần độ tương phản cao hơn trên nền `#F4F7FB`/`#F1F5F9` |

### Màu ngữ nghĩa (Semantic Colors)

Mỗi trạng thái có đầy đủ bộ 4 token: màu chuẩn, nền nhẹ (`-bg`), viền (`-border`) và màu chữ đạt chuẩn WCAG AA (`-text`).

| Nhóm | Màu chính | Nền nhẹ (`-bg`) | Viền (`-border`) | Chữ (`-text`) | Ứng dụng trong CampusCheck |
|---|---|---|---|---|---|
| **Success** | `#16A34A` | `#F0FDF4` | `#BBF7D0` | `#15803D` | Có mặt, Đã duyệt, Đã lưu, API/AI sẵn sàng |
| **Warning** | `#F59E0B` | `#FFFBEB` | `#FDE68A` | `#92400E` | Đi muộn, Chờ duyệt, Tạm dừng, Đang kết nối lại |
| **Danger** | `#DC2626` | `#FEF2F2` | `#FECACA` | `#B91C1C` | Vắng mặt, Từ chối, Thất bại, Xóa dữ liệu, Lỗi |
| **Info** | `#2563EB` | `#EFF6FF` | `#BFDBFE` | `#1D4ED8` | Vắng có phép, Đang điểm danh, Thông tin hệ thống |

---

## 2. Kiểu chữ (Typography)

- **Font chính:** `Be Vietnam Pro` (nạp cục bộ từ `@fontsource/be-vietnam-pro`, subset `vietnamese` + `latin`, weights `400`, `500`, `600`, `700`).
- **Fallback:** `system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`.
- **Hiển thị số liệu:** Dùng `font-variant-numeric: tabular-nums` cho KPI, bộ đếm điểm danh, phân trang.

| Cấp độ | Token kích thước | Giá trị | Weight | Line-height |
|---|---|---|---|---|
| Heading 1 | `--text-h1` | `28px` (`1.75rem`) | `600` | `1.25` |
| Heading 2 | `--text-h2` | `24px` (`1.5rem`) | `600` | `1.30` |
| Heading 3 | `--text-h3` | `18px` (`1.125rem`) | `600` | `1.35` |
| Body | `--text-body` | `14px` (`0.875rem`) | `400` | `1.50` |
| Caption | `--text-caption` | `12px` (`0.75rem`) | `400` | `1.40` |

---

## 3. Khoảng cách, Bo góc & Chiều sâu

### Thang khoảng cách (Spacing Scale)
`--space-1` (`4px`), `--space-2` (`8px`), `--space-3` (`12px`), `--space-4` (`16px`), `--space-6` (`24px`), `--space-8` (`32px`), `--space-12` (`48px`), `--space-16` (`64px`).

### Bo góc (Border Radius)
- `--radius-sm`: `6px` (skeleton, swatch, nút phụ nhỏ)
- `--radius-md`: `8px` (button, input, select, alert, ô tóm tắt)
- `--radius-lg`: `12px` (card, modal, toast, khung camera)
- `--radius-full`: `9999px` (badge, avatar, switch, thanh tiến trình)

### Shadow, Border, Z-index & Motion
- **Shadow:** `--shadow-xs` (card tĩnh), `--shadow-sm` (card hover), `--shadow-md` (toast), `--shadow-lg` (modal/popover). Không dùng shadow nặng hoặc hiệu ứng glassmorphism.
- **Border width:** `--border-width-thin` (`1px`), `--border-width-medium` (`2px`).
- **Focus ring:** `--focus-ring-color` (`#2563EB`), `--focus-ring-width` (`2px`), `--focus-ring-offset` (`2px`), `--focus-ring-shadow` (`0 0 0 3px rgb(37 99 235 / 20%)`).
- **Z-index:** `--z-base: 0`, `--z-sticky: 20`, `--z-dropdown: 30`, `--z-drawer: 40`, `--z-modal: 50`, `--z-toast: 60`.
- **Transitions:** `--duration-fast: 150ms`, `--duration-normal: 200ms`, `--duration-slow: 250ms` với `--ease-standard`. Tự động giảm về `0ms` và tắt animation khi người dùng bật `prefers-reduced-motion: reduce`.

---

## 4. Hướng dẫn Accessibility (a11y)

1. **Tương phản màu:** Mọi cặp chữ/nền đều tối thiểu đạt WCAG AA (≥ 4.5:1 cho text thường, ≥ 3:1 cho text lớn và thành phần giao diện).
2. **Điều hướng bàn phím:**
   - Mọi phần tử tương tác đều có `:focus-visible` rõ nét.
   - `Modal` / `ConfirmDialog` dùng thẻ `<dialog>` gốc, hỗ trợ `Esc` để đóng (khi không `busy`), trả focus về phần tử mở trước đó.
   - `Tabs` hỗ trợ phím `ArrowLeft`, `ArrowRight`, `Home`, `End`.
   - `Table` / `DataTable` bọc trong vùng cuộn `role="region"` có `tabIndex={0}` và `<caption>` ẩn cho screen reader.
3. **Ngữ nghĩa ARIA:**
   - Form controls gắn `label`/`htmlFor`, `aria-invalid`, `aria-describedby` trỏ tới thông báo lỗi/gợi ý.
   - `ToastProvider` dùng `aria-live="polite"`; thông báo lỗi dùng `role="alert"`; trạng thái tải/camera dùng `role="status"` và `aria-busy`.
4. **Biểu tượng:** Dùng `lucide-react` nhất quán, gắn `aria-hidden="true"` cho icon trang trí và bắt buộc có `aria-label` cho `IconButton`. Không dùng emoji thay icon chức năng.

---

## 5. Hướng dẫn Responsive

Các mốc kiểm thử chuẩn: **`375px`** (Mobile), **`768px`** (Tablet), **`1024px`** (Laptop), **`1440px`** (Desktop).

- Dưới `768px`: padding card/modal thu gọn từ `24px` về `16px`; `FilterBar` tự xếp 1 cột; font input/select nâng lên `16px` để tránh zoom tự động trên iOS.
- Bảng dữ liệu luôn nằm trong `.ds-table-scroll` (`overflow-x: auto`) để không phá vỡ bố cục trang và không ẩn mất cột dữ liệu quan trọng trên màn hình nhỏ.

---

## 6. Quy ước đặt tên

- **CSS tokens:** `--color-*`, `--text-*`, `--space-*`, `--radius-*`, `--shadow-*`, `--z-*`, `--duration-*`.
- **Class component Design System:** Tiền tố `.ds-*` (ví dụ `.ds-btn--primary`, `.ds-card`, `.ds-badge--success`) giúp tách bạch rõ với các class layout cũ trong giai đoạn chuyển tiếp.
- **Import chuẩn cho Phase 02+:**
  - UI cơ bản/layout/feedback: `import { Button, DataTable, Modal, useToast } from '../components/ui/index.js'` (hoặc `../components/ui.jsx`).
  - Thành phần điểm danh: `import { AttendanceStatusBadge, AttendanceSummaryCard, CameraStatusIndicator, StudentAvatar } from '../components/attendance/index.jsx'`.
