# Attendix — Biên bản Nghiệm thu Theme Obsidian

**Ngày nghiệm thu:** 2026-12-04  
**Môi trường kiểm thử cục bộ:** Vite production preview (`http://127.0.0.1:5182`) kết nối backend cô lập (`http://127.0.0.1:8022`, CSDL tạm dữ liệu giả lập không chứa PII sinh viên thật).

---

## 1. Kết quả kiểm thử tự động

| Hạng mục | Lệnh thực thi | Kết quả |
| :--- | :--- | :---: |
| Production Build | `npm.cmd run build` (Vite `8.3.8`) | **PASS** (`272ms`, `0` lỗi) |
| Kiểm thử cấu hình cục bộ | `node tests/local-config.mjs` | **PASS** |
| Kiểm thử âm thanh điểm danh | `node tests/attendance-sound.mjs` (TC01–TC16) | **PASS** |
| Kiểm thử AI Engine | `pytest ai_engine/tests -q` | **PASS** (`100%`) |

---

## 2. Kiểm thử trực quan & hồi quy chức năng trên trình duyệt

| Tiêu chí | Kết quả | Chi tiết xác minh |
| :--- | :---: | :--- |
| Zero White Flash & Đồng nhất bề mặt tối | **PASS** | Toàn bộ 12 màn hình kiểm thử (Login, Dashboard, Live Attendance, Students, Classes, Subjects, History, Face Approval, Accounts, FrameTest, Mobile 375px, Lecturer) hiển thị đồng nhất bề mặt Graphite `#101114`/`#151619`/`#1C1E23`/`#24262C`, `0` thẻ trắng/input trắng ngoài ý muốn |
| Tương phản chữ & nút (AA) | **PASS** | Chữ `#101114` trên nút `#818CF8` (`6.79:1`), chữ `#F4F4F5` / `#A1A1AA` rõ nét trên các thẻ tối và bảng dữ liệu |
| Đăng nhập hợp lệ & không hợp lệ | **PASS** | Sai mật khẩu trả `401` + cảnh báo tối rõ ràng; đăng nhập Admin & Giảng viên thành công |
| Live Attendance 70/30 & Roster | **PASS** | Bố cục đo được `740.3px` (`69%`) camera vs `332.7px` (`31%`) danh sách 2 nhóm (`5` đã điểm danh / `3` chưa điểm danh), `0` `.cc-service-pill` |
| Modern Success Chime & Audio Popover | **PASS** | Popover `#24262C` hiển thị rõ trên khung camera, bật/tắt & nút **Nghe thử âm thanh** chạy `0` lỗi POST/PUT |
| Luồng xác nhận điểm danh (`buoi=2`) | **PASS** | Xác nhận thủ công `TEST001` có mặt và lưu kết quả (`POST /api/attendance/sessions/2/results` -> `200`), danh sách cập nhật từ `0` lên `1` đã điểm danh và xuất hiện ở Lịch sử |
| Phân quyền Giảng viên (RBAC) | **PASS** | Tài khoản `gv_test` chỉ thấy lớp `IT24A` (không thấy `IT24B`); truy cập trực tiếp `/tai-khoan`, `/duyet-khuon-mat`, `/diem-danh/kiem-thu` đều bị chặn/chuyển hướng về `/lop-hoc` |
| Lỗi Console / JS | **PASS** | `0` lỗi console, `0` lỗi runtime JS không bắt được |

---

## 3. Ma trận Responsive (8 mốc độ rộng — `0px` tràn ngang)

Kiểm thử đồng thời trên cả **Dashboard (`/`)** và **Live Attendance (`/diem-danh?buoi=1`)**:

| Độ rộng | Dashboard (`/`) | Live Attendance (`/diem-danh?buoi=1`) | Trạng thái |
| :---: | :---: | :---: | :---: |
| `320px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `375px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `390px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `768px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `1024px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `1280px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `1440px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |
| `1920px` | `scrollDelta = 0px` | `scrollDelta = 0px` | **PASS** |

---

## 4. Ghi nhận giới hạn xác minh & lưu ý tồn đọng nhỏ (không chặn triển khai)

- **Camera vật lý & FPS nhận diện thực tế:** `NOT VERIFIED` (môi trường kiểm thử không có webcam thật; pipeline nhận diện và mã nguồn `live-camera.js` không thay đổi).
- **Trình duyệt thực tế ngoài webview tự động (Chrome/Edge/Firefox/Safari trên thiết bị thật):** `NOT VERIFIED`. Trong `webview_browser`, `<select>` có đặc thù engine hiển thị thêm ký tự `▼` nội bộ (tồn tại từ Phase 03, không phải lỗi mới của Obsidian).
- **Chuyển hướng `/login` sau đăng nhập:** Người dùng truy cập thủ công đường dẫn tiếng Anh `/login` rồi đăng nhập cần nhấn "Về trang chính" (đường dẫn chuẩn của app là `/dang-nhap`); không thuộc phạm vi sửa routing của đợt nâng cấp theme.
