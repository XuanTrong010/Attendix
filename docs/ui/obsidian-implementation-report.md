# Attendix — Báo cáo Triển khai Theme Obsidian

## 1. Phạm vi thay đổi

Toàn bộ giao diện **Attendix** được chuyển đổi sang theme tối **Obsidian** tập trung tại tầng CSS token, stylesheet thành phần, shell đầu trang và cấu hình HTML gốc — không thay đổi kiến trúc backend, schema CSDL, API contract, phân quyền RBAC hay pipeline AI nhận diện khuôn mặt.

### Danh sách tệp nguồn đã cập nhật
1. `frontend/index.html`
   - Thêm `data-theme="obsidian"`, `color-scheme: dark`, `theme-color="#101114"` và inline background `#101114` / text `#F4F4F5` để triệt tiêu hiện tượng lóe trắng (white flash) khi tải trang.
2. `frontend/src/styles/tokens.css`
   - Thay toàn bộ bộ biến màu sang hệ **Obsidian Graphite + Indigo** (`#101114`, `#151619`, `#1C1E23`, `#24262C`, `#272930`, `#090D14`, `#818CF8`, `#101114` primary foreground, semantic dark tints, dark shadows, `::selection` và dark scrollbar).
3. `frontend/src/styles/components.css`
   - Cập nhật tương phản chữ nút chính & nút cảnh báo (`--color-primary-foreground: #101114`), nút phụ nâng bề mặt (`--color-surface-elevated` / `--color-surface-hover`), ô nhập lõm (`--color-bg`), chevron SVG màu `#A1A1AA` cho `<select>`, núm `Switch`, `DataTable` tối gọn (`thead` `#24262C`), `Dialog` backdrop (`--color-overlay`) và `Toast` nền `#24262C`.
4. `frontend/src/styles/layout.css`
   - Đồng bộ Sidebar (`#151619`), mục đang chọn (`#292B42` / `#818CF8`), Header `56px` (`#151619`), ngăn kéo mobile, `UserMenu` popover (`#24262C`) và thanh tab trang Đăng nhập/Đăng ký tối.
5. `frontend/src/styles/pages.css`
   - Nâng nền popover âm thanh `.cc-audio-popover` và tiêu đề nhóm danh sách `.cc-roster-group-head` lên `#24262C`; cập nhật hover dòng sinh viên `.cc-roster-row:hover` sang `--color-surface-hover`.
6. `frontend/src/styles.css`
   - Chuyển khung xem trước camera `.live-preview` sang nền sâu `--color-camera-bg` (`#090D14`) kết hợp viền mảnh `--color-border`.
7. `frontend/src/components/live-attendance.jsx`
   - Cập nhật màu fallback của canvas overlay sang bảng màu Obsidian (`#4ADE80`, `#FBBF24`, `#151619`, `#F4F4F5`).

---

## 2. Bảo toàn tính năng hiện có

- **Thương hiệu Attendix:** Logo SVG `#6366F1`, favicon, tiêu đề động (`<Trang> | Attendix`), mô tả và khẩu hiệu giữ nguyên 100%.
- **Live Attendance 70/30:** Khung camera lớn bên trái (~69–70%), bảng danh sách 2 nhóm **Đã điểm danh / Chưa điểm danh** bên phải (~30–31%) cuộn độc lập, cập nhật tức thời theo dữ liệu buổi học.
- **Ẩn nhãn API/AI khi khỏe mạnh:** `0` `.cc-service-pill` xuất hiện khi hệ thống hoạt động bình thường; giữ nguyên polling và cảnh báo khi mất kết nối.
- **Modern Success Chime & Audio Controls:** Giữ nguyên âm thanh Web Audio API hai nốt (`880 Hz` → `1318 Hz`), chống trùng lặp, thanh âm lượng 0–100%, nút nghe thử và lưu `localStorage` (`campuscheck:attendance-sound`).
- **Tương thích nội bộ:** Không thay đổi `campuscheck_session`, `localStorage` keys, biến môi trường, API endpoints, AI inference (`550ms`, JPEG `0.76`, `800px`), CSDL hay dịch vụ Railway.

---

## 3. So sánh kích thước Bundle Production (Vite)

| Tài nguyên | Trước Obsidian (`e71ef191`) | Sau Obsidian | Chênh lệch |
| :--- | :---: | :---: | :---: |
| `dist/index.html` | `1.07 kB` (gzip `0.50 kB`) | `1.25 kB` (gzip `0.55 kB`) | `+0.18 kB` |
| `dist/assets/index-*.css` | `80.17 kB` (gzip `13.25 kB`) | `80.92 kB` (gzip `13.33 kB`) | `+0.75 kB` (`+0.08 kB` gzip) |
| `dist/assets/index-*.js` | `320.94 kB` (gzip `100.72 kB`) | `320.94 kB` (gzip `100.72 kB`) | `0.00 kB` |
| `dist/assets/live-attendance-*.js` | `29.35 kB` (gzip `10.10 kB`) | `29.35 kB` (gzip `10.10 kB`) | `0.00 kB` |
| Thời gian build Vite | ~`280 ms` | `272 ms` | Không ảnh hưởng hiệu năng |
