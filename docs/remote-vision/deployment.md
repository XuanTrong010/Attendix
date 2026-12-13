# Attendix Remote Vision V2 — Triển khai Production, Bật tính năng & Rollback

## 1. Trạng thái phát hành & Kích hoạt an toàn
- Bản phát hành **Attendix 2.6.1 (Remote Vision V2 — Above-Camera Source Selector & Controlled Activation)** kích hoạt mặc định **`REMOTE_VISION_ENABLED=true`** trên production sau khi đã vượt qua toàn bộ kiểm thử bảo mật, phân quyền RBAC, WebSocket signaling, thu hồi phiên và truyền video WebRTC thực tế 2-tab (`21 FPS · RTT 0ms`).
- **Phạm vi kết nối mặc định (chưa cấu hình TURN):** Hoạt động trực tiếp qua STUN khi điện thoại và máy tính giảng viên dùng **cùng mạng Wi-Fi** (giao diện hiển thị rõ nhãn `Chỉ STUN (cùng mạng Wi-Fi)`).
- **Để mở rộng sang khác mạng / 4G / Wi-Fi trường học có Symmetric NAT:** Quản trị viên chỉ cần thêm 2 biến miễn phí `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` và `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` vào Railway Variables (1.000 GB/tháng miễn phí).
- **Kill Switch tức thì:** Đặt `REMOTE_VISION_ENABLED=false` trong Railway Variables sẽ ngay lập tức khóa toàn bộ API/WebSocket Remote Vision và hiển thị trạng thái tạm tắt rõ ràng trên tab `Camera từ xa`.

---

## 2. Quy trình kích hoạt Remote Vision trên Railway Production

1. **Chuẩn bị hạ tầng TURN miễn phí (Khuyến nghị Cloudflare Realtime TURN — 1.000 GB/tháng miễn phí)** theo hướng dẫn tại `docs/remote-vision/turn-configuration.md`.
2. Vào **Railway Dashboard → Project CampusCheck → Service `64ac0db8-e1ad-430b-8714-34d3f4322e70` → Variables** và thêm:
   ```env
   REMOTE_VISION_ENABLED=true
   REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID=<cloudflare-turn-key-id>
   REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN=<cloudflare-turn-api-token>
   REMOTE_VISION_TURN_TTL_SECONDS=600
   REMOTE_VISION_PAIRING_TTL_SECONDS=300
   REMOTE_VISION_RECONNECT_GRACE_SECONDS=60
   ```
   *(Hoặc dùng `REMOTE_VISION_TURN_URLS` + `REMOTE_VISION_TURN_SHARED_SECRET` nếu tự vận hành `coturn`.)*
3. Đợi Railway tự redeploy (giữ nguyên `numReplicas = 1` và `workers = 1`).
4. Xác minh:
   - `GET https://campuscheck-production.up.railway.app/api/remote-vision/public-status` trả về `{"enabled": true}`.
   - Đăng nhập tài khoản giảng viên kiểm thử, mở `/diem-danh`, kiểm tra nhãn `Hỗ trợ TURN relay`, ghép nối thực tế trên iPhone (Safari) và Android (Chrome) ở cả cùng Wi-Fi và khác mạng 4G ↔ Wi-Fi, kiểm tra nhận diện khuôn mặt + Modern Success Chime + thu hồi khi đóng buổi điểm danh.

---

## 3. Quy trình tắt khẩn cấp (Kill Switch) & Rollback

### Cách 1 — Tắt tức thì không cần rollback code (Khuyến nghị)
- Đặt `REMOTE_VISION_ENABLED=false` (hoặc xóa biến này) trong **Railway → Variables**.
- Ngay sau khi container khởi động lại, toàn bộ tính năng Remote Vision được vô hiệu hóa sạch sẽ trong khi toàn bộ phần còn lại của Attendix vẫn hoạt động bình thường.

### Cách 2 — Rollback mã nguồn về phiên bản ổn định trước (`2.5.0`)
- Commit production ổn định trước đó trên `codex/railway-production`:
  - **`8c3ab55219ae0d30eee62bc73c0c302e1c3e2d93`** (`feat: optimize Attendix Obsidian Command Center for mobile and tablet`)
- Do các bảng DB mới (`remote_vision_pairings`, `remote_vision_audit_events`) hoàn toàn mang tính bổ sung (additive-only), rollback mã nguồn về `8c3ab55` **không làm hỏng cơ sở dữ liệu** và không mất dữ liệu điểm danh:
  ```bash
  git checkout codex/railway-production
  git revert --no-edit <remote-vision-commit-sha>
  git push origin codex/railway-production
  ```
  *(Hoặc dùng nút **Rollback** của Railway về deployment trước đó).*
