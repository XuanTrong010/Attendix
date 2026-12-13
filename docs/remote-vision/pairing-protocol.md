# Attendix Remote Vision V2 — Giao thức ghép nối (Pairing Protocol)

## 1. Máy trạng thái 11 trạng thái

Mọi bản ghi trong `remote_vision_pairings` tuân thủ chuyển đổi trạng thái hợp lệ trong `backend/app/services/remote_vision.py`:

| Trạng thái | Ý nghĩa | Trạng thái kế tiếp hợp lệ |
| :--- | :--- | :--- |
| `pending` | Giảng viên vừa tạo QR & mã 6 chữ số, chờ thiết bị gửi quét/nhập | `requested`, `expired`, `revoked` |
| `requested` | Thiết bị gửi đã tiêu thụ mã một lần, chờ giảng viên phê duyệt | `approved`, `rejected`, `expired`, `revoked`, `disconnected` |
| `approved` | Giảng viên đã chấp nhận thiết bị, chờ người gửi đồng ý bật camera | `connecting`, `connected`, `disconnected`, `revoked`, `failed`, `expired` |
| `connecting` | Đang thương lượng SDP Offer/Answer và ICE candidates | `connected`, `reconnecting`, `disconnected`, `revoked`, `failed` |
| `connected` | Đang truyền luồng video WebRTC ổn định vào Command Center | `reconnecting`, `disconnected`, `revoked`, `failed` |
| `reconnecting` | Gián đoạn mạng tạm thời trong cửa sổ `REMOTE_VISION_RECONNECT_GRACE_SECONDS` (mặc định `60s`) | `connecting`, `connected`, `disconnected`, `revoked`, `failed` |
| `rejected` | Giảng viên từ chối thiết bị | *(trạng thái kết thúc)* |
| `expired` | Hết hạn TTL ghép nối (`300s` mặc định) hoặc hết hạn credential (`4h`) | *(trạng thái kết thúc)* |
| `disconnected` | Một trong hai bên chủ động ngắt kết nối | *(trạng thái kết thúc)* |
| `revoked` | Bị thu hồi bởi giảng viên, bị thay thế bởi thiết bị mới, hoặc buổi điểm danh kết thúc | *(trạng thái kết thúc)* |
| `failed` | Kết nối WebRTC không thể thiết lập hoặc vượt quá cửa sổ khôi phục | *(trạng thái kết thúc)* |

---

## 2. Cơ chế QR Code & Mã kết nối 6 chữ số

1. **QR Code URL (Token trong URL `#fragment`):**
   - Định dạng: `https://<domain>/remote-camera/join#token=<random-urlsafe-32-bytes>`
   - Token đặt sau dấu `#` để trình duyệt **không gửi token trong HTTP request path, query string, access log hay `Referer` header**.
   - Trang `RemoteCameraSender.jsx` đọc `#token=` vào bộ nhớ RAM ngay khi tải trang và xóa ngay hash khỏi thanh địa chỉ bằng `window.history.replaceState`.
2. **Mã kết nối 6 chữ số (`short_code`):**
   - Sinh bằng `secrets.randbelow(1_000_000)` định dạng 6 chữ số, kiểm tra không trùng lặp trong nhóm pairing `pending`.
   - Hiển thị tách nhóm (`863 157`) kèm đồng hồ đếm ngược TTL (`5 phút` mặc định).
3. **Lưu trữ băm & tiêu thụ nguyên tử (One-time Use):**
   - Cơ sở dữ liệu chỉ lưu `token_hash` và `short_code_hash` (SHA-256), không lưu bản rõ.
   - Khi `POST /api/remote-vision/pairings/join` thành công, cả token và `short_code_hash` bị đánh dấu đã tiêu thụ (`token_consumed_at`, `short_code_hash = NULL`). Mọi lần dùng lại nhận `409 pairing_token_used`.

---

## 3. Hợp đồng API REST (`/api/remote-vision`)

| Method & Endpoint | Xác thực | Mô tả |
| :--- | :--- | :--- |
| `GET /api/remote-vision/public-status` | Công khai | Trả về `{"enabled": true\|false}` để giao diện Sender kiểm tra feature flag. |
| `GET /api/remote-vision/config` | Giảng viên / Admin (`Session Cookie`) | Trả về `enabled`, `turn_configured`, `pairing_ttl_seconds`, `reconnect_grace_seconds`. |
| `POST /api/remote-vision/pairings` | Giảng viên / Admin (`Session Cookie`) | Tạo pairing mới cho `attendance_session_id` đang mở; trả `409 active_device_exists` nếu đã có thiết bị đang hoạt động và `replace_existing=false`. |
| `POST /api/remote-vision/pairings/join` | Công khai (Rate limit + 5-fail lockout) | Tiêu thụ `token` hoặc `code`, lưu `device_label`/`device_category`, trả `sender_credential` (chỉ trả một lần) và đẩy sự kiện `pairing.request` cho giảng viên. |
| `POST /api/remote-vision/pairings/{id}/approve` | Chủ phiên / Admin (`Session Cookie`) | Chuyển `requested -> approved`, đẩy `pairing.approved` tới Sender. |
| `POST /api/remote-vision/pairings/{id}/reject` | Chủ phiên / Admin (`Session Cookie`) | Chuyển `requested -> rejected`, xóa credential, đẩy `pairing.rejected` và đóng WS Sender. |
| `POST /api/remote-vision/pairings/{id}/disconnect` | Chủ phiên (`Cookie`) hoặc Sender (`X-Remote-Vision-Credential`) | Ngắt kết nối & thu hồi credential, đóng WS hai đầu. |
| `GET /api/remote-vision/pairings/{id}` | Chủ phiên (`Cookie`) hoặc Sender (`X-Remote-Vision-Credential`) | Lấy trạng thái hiện tại theo đúng góc nhìn vai trò (Sender không bao giờ nhận danh sách sinh viên hay thông tin nội bộ). |
| `GET /api/remote-vision/sessions/{session_id}/active` | Chủ phiên / Admin (`Session Cookie`) | Kiểm tra pairing hiện đang hoạt động của buổi điểm danh. |
| `GET /api/remote-vision/ice-config` | Chủ phiên (`Cookie`) hoặc Sender (`X-Remote-Vision-Credential`) | Trả danh sách STUN/TURN (TURN sinh credential ngắn hạn theo RFC 5766). Chỉ cấp cho Sender sau khi đã được `approved`. |
| `GET /api/remote-vision/audit` | Giảng viên / Admin (`Session Cookie`) | Lịch sử sự kiện audit (không chứa token/credential). |

---

## 4. Chính sách một thiết bị duy nhất trên mỗi phiên
- Mỗi buổi điểm danh chỉ cho phép **tối đa 1 camera từ xa đang hoạt động** (`approved`, `connecting`, `streaming`, `reconnecting`).
- Nếu giảng viên tạo mã mới khi đang có thiết bị hoạt động, hệ thống yêu cầu xác nhận **Thay thế thiết bị** (`replace_existing: true`) và thu hồi ngay thiết bị cũ trước khi cấp pairing mới.
