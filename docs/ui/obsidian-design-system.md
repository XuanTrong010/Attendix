# Attendix — Obsidian Design System

Tài liệu đặc tả hệ thống thiết kế **Obsidian** (Premium Dark AI SaaS — Graphite Black + Indigo Accent, tối giản phong cách Linear/Vercel) áp dụng thống nhất trên toàn bộ giao diện **Attendix – AI Attendance System**.

---

## 1. Triết lý & Kiến trúc Bề mặt (Surface Hierarchy)

Theme Obsidian sử dụng hệ màu tối trung tính **Graphite/Zinc** có phân cấp độ sâu rõ ràng qua 4 lớp bề mặt và đường viền mảnh `1px` thay cho bóng đổ dày:

| Vai trò | CSS Token | Mã màu | Công dụng |
| :--- | :--- | :--- | :--- |
| Main App Background | `--color-bg` | `#101114` | Nền chính toàn ứng dụng, tránh trắng lóe (`<html data-theme="obsidian">`) |
| Sidebar & Header | `--color-sidebar`, `--color-header` | `#151619` | Khung điều hướng trái & thanh đầu trang cố định `56px` |
| Primary Card / Surface | `--color-surface` | `#1C1E23` | Thẻ nội dung, bảng dữ liệu, khung form đăng nhập |
| Elevated Surface | `--color-surface-elevated`, `--color-muted` | `#24262C` | Header bảng (`thead`), popover âm thanh, menu tài khoản, toast, nút phụ |
| Hover Surface | `--color-surface-hover` | `#272930` | Trạng thái hover dòng bảng, mục danh sách, nút phụ |
| Camera Stage | `--color-camera-bg` | `#090D14` | Khung video camera điểm danh 16:9 tạo độ sâu nổi bật luồng nhận diện |
| Modal Backdrop | `--color-overlay` | `rgba(0, 0, 0, 0.65)` | Lớp phủ phía sau hộp thoại và ngăn kéo mobile |

---

## 2. Bảng màu Thương hiệu, Chữ & Trạng thái (WCAG 2.2 AA)

### Brand & Accent (Indigo)
| Token | Mã màu | Ghi chú tương phản |
| :--- | :--- | :--- |
| `--color-primary` | `#818CF8` | Điểm nhấn chính, nút hành động chính, focus ring |
| `--color-primary-hover` | `#A5B4FC` | Trạng thái hover nút chính |
| `--color-primary-active` | `#6366F1` | Trạng thái nhấn (active) & nhận diện logo SVG |
| `--color-primary-foreground` | `#101114` | Chữ tối trên nền `#818CF8` đạt tỷ lệ **`6.79:1`** (WCAG AA+) |
| `--color-primary-soft` | `#292B42` | Nền mục menu đang chọn, tab hoạt động, badge thương hiệu |
| `--color-primary-border` | `#434670` | Viền mềm cho vùng nhấn Indigo |

### Borders & Typography
| Token | Mã màu | Ghi chú |
| :--- | :--- | :--- |
| `--color-border` | `#303239` | Viền mảnh mặc định cho card, input, table |
| `--color-border-hover` / `--color-border-strong` | `#454750` | Viền hover/focus phụ |
| `--color-text-primary` | `#F4F4F5` | Tiêu đề, chữ chính (`>15:1` trên `#101114` / `#1C1E23`) |
| `--color-text-secondary` | `#A1A1AA` | Nhãn phụ, mô tả (`>6.5:1` trên `#1C1E23`) |
| `--color-text-muted` | `#85858F` | Dữ liệu phụ, placeholder (`>4.6:1` trên `#1C1E23`) |
| `--color-text-disabled` | `#62626C` | Thành phần vô hiệu hóa |

### Semantic Status
| Nhóm | Foreground (`--color-*`) | Soft Surface (`--color-*-soft`) | Soft Border (`--color-*-border`) |
| :--- | :--- | :--- | :--- |
| **Success (Có mặt / Đã lưu)** | `#4ADE80` | `#153326` | `#1F4F3A` |
| **Warning (Đi muộn / Chờ duyệt)** | `#FBBF24` | `#382D19` | `#574421` |
| **Danger (Vắng mặt / Lỗi)** | `#F87171` | `#391F26` | `#5B2B36` |
| **Info (Lớp học / Thông tin)** | `#38BDF8` | `#163244` | `#224E6A` |

---

## 3. Quy tắc Thành phần & Chống White Flash

- **Zero White Flash:** `frontend/index.html` khai báo `<html lang="vi" data-theme="obsidian" style="color-scheme: dark; background-color: #101114">`, `<meta name="color-scheme" content="dark" />`, `<meta name="theme-color" content="#101114" />` và `<body style="background-color: #101114; color: #F4F4F5">`.
- **Form Controls:** Input, `<select>` và textarea dùng nền lõm `--color-bg` (`#101114`) đặt trên card `--color-surface` (`#1C1E23`) với viền `#303239`, focus ring `#818CF8` và icon chevron SVG màu `#A1A1AA`.
- **Switch & Slider:** Nút gạt bật/tắt sử dụng track `#24262C` (tắt) / `#818CF8` (bật) và núm `#F4F4F5` (tắt) / `#101114` (bật).
- **Compact Dark DataTable:** `thead th` dùng nền `#24262C`, nội dung dòng `#1C1E23`, hover `#272930`, số liệu dùng `font-variant-numeric: tabular-nums`.
- **Live Attendance & Canvas Overlay:** Khung camera `#090D14`, bounding box nhận diện dùng `#4ADE80` (đã khớp) và `#FBBF24` (chưa rõ), thanh âm thanh popover dùng nền `#24262C` (`z-index: var(--z-dropdown)`).
- **Native Dark Scrollbar & Selection:** `color-scheme: dark`, `::selection` (`#292B42` / `#F4F4F5`), `scrollbar-color: #303239 transparent`.
