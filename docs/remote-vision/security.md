# Attendix Remote Vision V2 — Bảo mật & Quyền riêng tư

## 1. Kiểm soát truy cập & Phân quyền (Auth & RBAC)
- **Tạo pairing, phê duyệt, từ chối, xem cấu hình, xem audit:** Bắt buộc tài khoản `teacher` hoặc `admin` đã đăng nhập bằng cookie phiên `campuscheck_session` (`HttpOnly; SameSite=Strict; path=/api`).
- **Cô lập phiên giữa các giảng viên:** Giảng viên chỉ được thao tác với pairing thuộc buổi điểm danh của chính mình (`_check_pairing_owner_or_admin`); truy cập chéo bị chặn với mã `403`. Vai trò `student` bị chặn hoàn toàn (`403`).
- **Tách biệt vai trò Receiver vs Sender:**
  - `receiver` trên WebSocket bắt buộc xác thực **hai lớp**: cookie phiên `campuscheck_session` hợp lệ **và** `receiver_credential` khớp băm trong CSDL.
  - `sender` chỉ có quyền gửi/nhận tín hiệu WebRTC của đúng `pairing_id` đã được cấp `sender_credential`, không thể gọi bất kỳ endpoint quản trị, danh sách sinh viên hay xác nhận điểm danh nào.

---

## 2. Chống tấn công trên QR, Mã ghép nối & WebSocket
| Nguy cơ | Biện pháp bảo vệ đã triển khai |
| :--- | :--- |
| **Rò rỉ QR token qua log / Referer** | Token đặt trong URL `#fragment` (`/remote-camera/join#token=...`) và được xóa khỏi URL ngay sau khi đọc bằng `history.replaceState`. |
| **Dùng lại mã (Replay Attack)** | Token và mã 6 chữ số bị tiêu thụ nguyên tử ngay lần `join` đầu tiên (`token_consumed_at`, xóa `short_code_hash`). Mọi lần dùng lại trả `409 pairing_token_used`. |
| **Đoán mã 6 chữ số (Brute Force)** | `JoinAttemptGuard` giới hạn tốc độ và khóa tạm `120 giây` (`2 phút`) sau `5 lần` nhập sai liên tiếp trong cửa sổ `5 phút` theo IP/client key (`429 pairing_locked`). |
| **Cross-Site WebSocket Hijacking (CSWSH)** | `remote_vision_ws` kiểm tra nghiêm ngặt header `Origin` khớp host hoặc `REMOTE_VISION_ALLOWED_ORIGINS` trước `websocket.accept()`. |
| **Spoofing / Cross-Pairing Injection** | Mỗi kết nối WS bị khóa chặt vào `(pairing_id, role)` đã xác thực; server chỉ chuyển tiếp sang peer đối diện của đúng `pairing_id` đó và bỏ qua mọi thông điệp vượt quá `64KB`. |
| **Gửi WebRTC trước khi được duyệt** | Server chặn toàn bộ `webrtc.offer` / `webrtc.answer` / `webrtc.ice-candidate` và `GET /ice-config` của Sender khi trạng thái chưa là `approved`/`connecting`/`streaming`/`reconnecting`. |
| **Lưu trữ bí mật trên trình duyệt** | `sender_credential` và `receiver_credential` **chỉ giữ trong RAM (React ref)** — tuyệt đối không ghi vào `localStorage`, `sessionStorage` hay cookie. |
| **Rò rỉ bí mật TURN** | Dùng cơ chế ephemeral HMAC-SHA1 theo RFC 5766 (`REMOTE_VISION_TURN_SHARED_SECRET` chỉ ở backend, hết hạn sau `1 giờ`), không nhúng mật khẩu TURN tĩnh vào bundle frontend. |

---

## 3. Quyền riêng tư & Sinh trắc học
- **Không tự bật camera:** Trên thiết bị gửi, camera chỉ được gọi `getUserMedia` sau khi:
  1. Giảng viên bấm **Chấp nhận thiết bị**, VÀ
  2. Người cầm thiết bị chủ động tick ô đồng ý và bấm **Bật camera & Bắt đầu truyền**.
- **Chỉ truyền video (`audio: false`):** Không yêu cầu quyền micro, không truyền âm thanh.
- **Không tự lưu tệp video:** Luồng video WebRTC chỉ tồn tại trong bộ nhớ trực tiếp để trích xuất khung hình gửi vào pipeline điểm danh AI hiện có.
- **Cảnh báo chống giả mạo tên thiết bị:** Thẻ phê duyệt hiển thị rõ lưu ý *"Tên thiết bị do máy gửi tự khai báo, không phải xác minh danh tính"*.
- **Thu hồi tức thì khi kết thúc buổi học:** Khi giảng viên đóng buổi điểm danh hoặc bấm **Ngắt kết nối**, backend xóa toàn bộ hash credential, ghi nhận sự kiện audit và gửi `connection.revoked` để cắt kết nối WS + dừng track camera ngay lập tức.
- **An toàn nhật ký kiểm toán (`remote_vision_audit_events`):** Tuyệt đối không ghi `qr_token`, `short_code`, `sender_credential`, `receiver_credential`, mật khẩu TURN hay dữ liệu sinh trắc học vào bảng audit hay application log.
