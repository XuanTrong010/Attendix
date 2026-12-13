# Attendix Remote Vision V2 — Cấu hình STUN/TURN & Cloudflare TURN (Ưu tiên miễn phí)

## 1. Tại sao cần TURN cho mạng trường học & 4G/5G?
- **Chỉ STUN (mặc định khi chưa cấu hình TURN):** WebRTC thử kết nối trực tiếp (P2P). Hoạt động tốt khi điện thoại và máy giảng viên nằm trên cùng mạng Wi-Fi không bật Client Isolation, nhưng sẽ **thất bại** trên Wi-Fi trường học có Symmetric NAT / Client Isolation, tường lửa chặn UDP hoặc khi điện thoại dùng 4G/5G khác mạng với máy tính.
- **Có TURN (bao gồm `turns:` TLS qua TCP 443):** Khi P2P không thông, lưu lượng video DTLS-SRTP được chuyển tiếp an toàn qua máy chủ TURN relay mà vẫn giữ mã hóa đầu cuối DTLS-SRTP.
- **Lưu ý quan trọng về Railway:** Lớp HTTP edge proxy của Railway **không cung cấp UDP TURN relay**. Không thể chạy `coturn` qua domain HTTPS Railway thông thường — cần cấu hình dịch vụ TURN quản lý miễn phí (ưu tiên **Cloudflare Realtime TURN**) hoặc VPS riêng chạy `coturn`.

---

## 2. Phương án 1 (Khuyến nghị — MIỄN PHÍ 1.000 GB/tháng): Cloudflare Realtime TURN

Attendix Remote Vision V2 đã tích hợp sẵn API chính thức của **Cloudflare Realtime TURN** (`POST https://rtc.live.cloudflare.com/v1/turn/keys/{key_id}/credentials/generate-ice-servers`) với cơ chế lọc URL an toàn (`ICE_URL_RE`) và fallback về STUN khi mất kết nối tạm thời.

- **Hạn mức miễn phí (Free Tier):** **1.000 GB/tháng miễn phí** (đủ cho hàng trăm giờ điểm danh thực tế ở mức ~1–1.5 Mbps ≈ 0.5 GB/giờ).
- **Hỗ trợ đầy đủ tường lửa trường học:** `turn:` UDP/TCP 3478/53/80 và `turns:` TLS qua TCP **443**.
- **Cách quản trị viên lấy khóa miễn phí (không tự động đăng ký):**
  1. Đăng nhập Cloudflare Dashboard → **Calls / Realtime** → **TURN App** → **Create TURN Key**.
  2. Sao chép **TURN Token ID (`Key ID`)** và **API Token**.
  3. Thêm vào **Railway → Variables**:
     ```env
     REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID=<turn-key-id>
     REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN=<turn-api-token>
     REMOTE_VISION_TURN_TTL_SECONDS=600
     ```
     *(Hệ thống cũng hỗ trợ tên biến tương thích `CLOUDFLARE_TURN_KEY_ID` và `CLOUDFLARE_TURN_API_TOKEN`.)*
- **Bảo mật:** `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` chỉ tồn tại ở backend (`repr=False`), **không bao giờ** trả về frontend hay ghi vào audit log; mỗi thiết bị chỉ nhận credential tạm thời hết hạn sau `REMOTE_VISION_TURN_TTL_SECONDS` (`600s` mặc định).

---

## 3. Phương án 2 (Tự vận hành): `coturn` trên VPS riêng (RFC 5766 HMAC)

Nếu nhà trường có sẵn máy chủ Linux IPv4 công khai và muốn tự vận hành TURN nội bộ:
- Mở cổng `3478/udp`, `3478/tcp`, `443/tcp` (TLS), dải relay UDP `49152-65535`.
- Cấu hình biến môi trường trên Railway:
  ```env
  REMOTE_VISION_TURN_URLS=turn:turn.example.edu:3478?transport=udp,turns:turn.example.edu:443?transport=tcp
  REMOTE_VISION_TURN_SHARED_SECRET=<bi-mat-32-ky-tu-tro-len>
  REMOTE_VISION_TURN_TTL_SECONDS=600
  ```
- **Thứ tự ưu tiên ở backend:** Nếu cả Cloudflare TURN và `coturn` cùng được cấu hình, backend ưu tiên **Cloudflare TURN** (`turn_provider: "cloudflare"`); ngược lại dùng `coturn` (`turn_provider: "coturn"`); nếu chưa cấu hình cả hai thì chạy STUN-only (`turn_provider: "none"`).

---

## 4. Bảng tổng hợp biến môi trường Remote Vision

| Biến môi trường | Mặc định | Mô tả |
| :--- | :--- | :--- |
| `REMOTE_VISION_ENABLED` | `false` | Feature flag bật/tắt toàn bộ API, WebSocket và UI Remote Vision. |
| `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` | *(trống)* | Cloudflare Realtime TURN Key ID (ưu tiên miễn phí 1.000 GB/tháng). |
| `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` | *(trống)* | Cloudflare Realtime TURN API Token (chỉ backend, không commit Git). |
| `REMOTE_VISION_STUN_URLS` | `stun:stun.l.google.com:19302,stun:stun1.l.google.com:19302` | Danh sách máy chủ STUN mặc định. |
| `REMOTE_VISION_TURN_URLS` | *(trống)* | Danh sách URL `coturn` tùy chọn (khi không dùng Cloudflare TURN). |
| `REMOTE_VISION_TURN_SHARED_SECRET` | *(trống)* | Shared secret RFC 5766 cho `coturn`. |
| `REMOTE_VISION_TURN_TTL_SECONDS` | `600` | Thời gian sống credential TURN ngắn hạn (`60`–`3600` giây). |
| `REMOTE_VISION_PAIRING_TTL_SECONDS` | `300` | Thời hạn QR & mã 6 chữ số (`60`–`900` giây). |
| `REMOTE_VISION_RECONNECT_GRACE_SECONDS` | `60` | Cửa sổ tự nối lại khi rớt mạng tạm (`15`–`300` giây). |
| `REMOTE_VISION_ALLOWED_ORIGINS` | *(CORS_ORIGINS / cùng host)* | Danh sách Origin được phép mở WebSocket chống CSWSH. |

---

## 5. Kiểm tra sau khi cấu hình Cloudflare TURN trên Railway
1. Thêm `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` & `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` (chưa cần bật rộng rãi cho đến khi kiểm thử xong).
2. Khi bật `REMOTE_VISION_ENABLED=true` để kiểm thử thực địa, hộp thoại **Kết nối camera từ xa** sẽ tự động hiển thị nhãn **`Cloudflare TURN sẵn sàng`**.
3. Kiểm thử ghép nối điện thoại dùng **4G/5G** với máy giảng viên dùng **Wi-Fi** và xác nhận kết nối WebRTC thông suốt qua relay + nhận diện khuôn mặt + Modern Success Chime hoạt động ổn định.
