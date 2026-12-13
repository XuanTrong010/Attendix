# Attendix Remote Vision V2 — Giao thức Signaling & WebRTC

## 1. Kênh WebSocket Signaling
- **Endpoint chính:** `WSS /api/remote-vision/ws` (đặt dưới tiền tố `/api` để trình duyệt tự động gửi cookie `campuscheck_session` có `path=/api; HttpOnly; SameSite=Strict` cho vai trò `receiver`).
- **Endpoint tương thích:** `WSS /ws/remote-vision`.
- **Kiểm tra trước khi chấp nhận kết nối:**
  1. Kiểm tra `REMOTE_VISION_ENABLED=true` (nếu tắt → đóng với mã `4403`).
  2. Kiểm tra header `Origin` khớp host hiện tại hoặc `REMOTE_VISION_ALLOWED_ORIGINS` (chống CSWSH; sai Origin → đóng `4403`).
  3. Kiểm tra giao thức bảo mật `wss` khi chạy production HTTPS.
  4. Giới hạn kích thước thông điệp `<= 65536 bytes` (`MAX_WS_MESSAGE_BYTES`) và timeout xác thực đầu tiên `10 giây`.

---

## 2. Cấu trúc thông điệp JSON

```json
{
  "type": "webrtc.offer | webrtc.answer | webrtc.ice-candidate | ...",
  "pairing_id": "uuid",
  "role": "sender | receiver",
  "generation": 1,
  "request_id": "req_...",
  "payload": {}
}
```

### Danh mục loại sự kiện
| Loại thông điệp | Chiều truyền | Mô tả |
| :--- | :--- | :--- |
| `connection.auth` | Client → Server → Client | Bắt buộc là thông điệp đầu tiên. `receiver` cần cả session cookie hợp lệ và `receiver_credential`; `sender` cần `sender_credential`. |
| `connection.heartbeat` | Hai chiều (mỗi `15s`) | Giữ kết nối sống qua proxy Railway và cập nhật `last_heartbeat_at`. |
| `pairing.request` | Server → Receiver | Thông báo có thiết bị vừa nhập mã / quét QR, kèm `device_label` & `device_category`. |
| `pairing.approved` / `pairing.rejected` | Server → Sender | Thông báo quyết định phê duyệt/từ chối từ giảng viên. |
| `peer.ready` | Server → Peer | Báo đầu bên kia đã trực tuyến trên kênh signaling. |
| `webrtc.offer` | Sender → Server → Receiver | SDP Offer (kèm `generation` chống gói cũ). Server chặn nếu chưa `approved`. |
| `webrtc.answer` | Receiver → Server → Sender | SDP Answer phản hồi Offer. |
| `webrtc.ice-candidate` | Hai chiều | Trao đổi ICE candidate. Receiver xếp hàng đợi `pendingIceRef` nếu candidate tới trước `remoteDescription`. |
| `webrtc.ice-restart` | Receiver → Server → Sender | Yêu cầu Sender tạo Offer mới với `{ iceRestart: true }` khi ICE bị `failed`. |
| `stream.started` / `stream.stopped` | Sender → Server → Receiver | Báo trạng thái camera và hướng camera (`environment` / `user`). |
| `camera.switch.request` / `camera.switch.result` | Receiver ↔ Sender | Đổi camera trước/sau từ xa không cần ngắt `RTCPeerConnection`. |
| `connection.state` | Hai chiều | Đồng bộ trạng thái `reconnecting`. |
| `connection.disconnect` / `connection.revoked` | Server → Hai đầu | Thu hồi tức thì và đóng kết nối WebSocket (`4408`). |

---

## 3. Luồng Media WebRTC & Đổi Camera mượt
- **Ràng buộc media (`getUserMedia`):**
  - `audio: false` (tuyệt đối không xin quyền micro và không gắn audio track).
  - Video ưu tiên `1280×720` (`min 640×360`), `frameRate: { ideal: 24, max: 30 }`, `facingMode` (`environment` mặc định trên điện thoại, hỗ trợ fallback nếu `OverconstrainedError`).
- **Đổi camera không rớt phiên:**
  - Dùng `RTCRtpSender.replaceTrack(newVideoTrack)` để thay video track ngay trên `RTCPeerConnection` hiện có, sau đó mới dừng track cũ.
- **Tự động khôi phục kết nối (Bounded Reconnect):**
  - WebSocket sử dụng exponential backoff `1s → 2s → 4s → 8s → 15s` kèm jitter ngẫu nhiên trong cửa sổ grace period (`45s`).
  - Không bao giờ tự động kết nối lại sau khi đã nhận `connection.revoked`, `connection.disconnect`, `4401`, `4403`, hoặc `4408`.

---

## 4. Tích hợp vào AI Attendance Pipeline (`useLiveCamera`)
- `useLiveCamera` trừu tượng hóa hai nguồn camera: `local` (webcam máy giảng viên) và `remote` (`MediaStream` nhận từ `pc.ontrack`).
- Khi chuyển nguồn camera:
  - Dừng triệt để webcam cục bộ nếu chuyển sang `remote`.
  - Xóa sạch toàn bộ bounding box & trạng thái nhận diện cũ tránh hiển thị nhầm sinh viên.
- **Frozen-Frame Guard:** Trước khi chụp JPEG (`800px`, quality `0.76`, mỗi `550ms`) gửi tới `POST /api/attendance/sessions/{id}/frames`, hook kiểm tra:
  1. Video track vẫn ở trạng thái `readyState === 'live'` và `!muted`.
  2. `video.currentTime` thực sự tiến triển (nếu đứng hình liên tục > 4 chu kỳ sẽ tạm ngưng gửi frame cho AI đến khi luồng hình phục hồi).
- **Thông số chất lượng thực đo:** `useRemoteVisionReceiver` gọi `pc.getStats()` mỗi `3 giây` để trích xuất FPS, bitrate (kbps), RTT (ms), packetsLost, độ phân giải và đường truyền thực tế (`direct` vs `relay`) — không sử dụng số giả lập.
