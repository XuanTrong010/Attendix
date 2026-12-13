# Attendix Remote Vision V2 — Kiểm thử & Ma trận nghiệm thu

## 1. Lệnh chạy kiểm thử tự động

```powershell
# Frontend production build
Set-Location "d:\AI FACE\frontend"
npm.cmd run build

# Frontend unit tests (bao gồm Remote Vision V2 và toàn bộ regression)
node tests/local-config.mjs
node tests/attendance-sound.mjs
node tests/command-center.mjs
node tests/mobile-ux.mjs
node tests/remote-vision.mjs

# Backend & AI Engine automated tests
Set-Location "d:\AI FACE"
& "d:\AI FACE\.venv\Scripts\python.exe" -m pytest backend/tests/test_remote_vision.py backend/tests/test_production.py ai_engine/tests -q
```

---

## 2. Kết quả kiểm thử đã thực thi trực tiếp

| Hạng mục | Phạm vi kiểm tra | Kết quả |
| :--- | :--- | :---: |
| `npm.cmd run build` (Vite 8.3.8) | Build production kèm `qrcode` và lazy chunk `RemoteCameraSender` | **PASS** (`239ms`, `0` lỗi) |
| `node tests/remote-vision.mjs` | WSS URL `/api/remote-vision/ws`, `#token=` fragment, 6-digit code, backoff jitter, device category, status metadata | **PASS** |
| `node tests/local-config.mjs`, `attendance-sound.mjs`, `command-center.mjs`, `mobile-ux.mjs` | Hồi quy toàn bộ tính năng cũ (chime, command center, mobile bottom nav, haptics) | **PASS** (4/4) |
| `pytest backend/tests/test_remote_vision.py` | Feature flag off, RBAC & cô lập giảng viên, replay/expiry/5-fail lockout, ephemeral RFC 5766 TURN, approval gating, single-device policy, WS CSWSH Origin check, role separation, cross-pairing block, SDP/ICE routing, heartbeat, session-end revocation, audit non-leakage | **PASS** (5/5 nhóm kiểm thử) |
| `pytest backend/tests/test_production.py ai_engine/tests` | Security headers/CSP (`connect-src 'self' wss:`), production config, AI engine | **PASS** (`101 passed, 1 skipped` tổng hợp) |
| **Browser E2E 2-Tab (`1440×900` & `390×844`)** | Tạo QR/6-digit → Sender nhập mã `863157` (`iPhone 15 Test`) → Receiver nhận `pairing.request` tức thì qua `/api/remote-vision/ws` → Phê duyệt → Sender nhận `pairing.approved` và giữ camera tắt đến khi tick đồng ý → Ngắt kết nối → Đóng hộp thoại & quay lại `Camera thiết bị` (`0` lỗi console, `0px` tràn ngang) | **PASS** |

---

## 3. Ma trận kiểm thử TC01–TC30 (Phân loại trung thực)

| Nhóm | Test Cases | Trạng thái | Ghi chú |
| :--- | :--- | :---: | :--- |
| **Feature Flag & Security / RBAC** | TC01 (Flag off ẩn UI & chặn API), TC02 (Chặn student & giảng viên khác), TC03 (QR token replay → 409), TC04 (TTL hết hạn → 410), TC05 (5 lần nhập sai → 429 khóa), TC06 (Chặn CSWSH Origin sai), TC07 (Chặn gửi WebRTC trước khi duyệt), TC08 (Thu hồi tức thì khi đóng buổi điểm danh & chặn nối lại), TC09 (Audit log không lộ token/credential), TC10 (Ephemeral TURN HMAC hợp lệ) | **PASS** | Đã kiểm chứng tự động bằng `test_remote_vision.py` & kiểm thử trình duyệt. |
| **Pairing & UI Flow (2-Tab Browser)** | TC11 (Không tự mở modal khi tải trang), TC12 (Hiển thị QR `#token=` & mã 6 số + đếm ngược), TC13 (Sender mobile `390×844` không tràn ngang, không yêu cầu đăng nhập, không lộ danh sách SV), TC14 (Phê duyệt thời gian thực qua WSS `/api/remote-vision/ws`), TC15 (Từ chối thiết bị), TC16 (Cổng đồng ý bật camera: không tự bật camera, nút bị khóa đến khi tick), TC17 (Ngắt kết nối sạch hai đầu), TC18 (Chính sách 1 thiết bị / xác nhận thay thế), TC19 (Chuyển nguồn `Camera thiết bị` ↔ `Camera từ xa`) | **PASS** | TC15 & TC18 xác nhận qua backend integration test; TC11–TC14, TC16, TC17, TC19 xác nhận trực tiếp trên trình duyệt 2-tab. |
| **Camera Abstraction & Frozen Frame** | TC20 (Xóa bounding box cũ khi đổi nguồn), TC21 (Dừng webcam cục bộ khi chuyển sang remote), TC25 (Chặn gửi frame đứng khi track muted/ended hoặc `currentTime` bất động) | **PASS (Code/Unit)** | Đã cài đặt và rà soát logic trong `live-camera.js`; chưa đo với video stream phần cứng thật. |
| **Real Device / Real Camera / Cross-Network TURN** | TC22 (Camera thật iPhone Safari iOS), TC23 (Camera thật Android Chrome), TC24 (Đổi camera trước/sau bằng `replaceTrack` trên thiết bị thật), TC26 (Điểm danh nhận diện khuôn mặt thật qua remote stream + Modern Success Chime), TC27 (Truyền khác mạng 4G ↔ Wi-Fi qua TURN relay), TC28 (Đo FPS/Bitrate/RTT thực tế 5–10 phút), TC29 (Tự nối lại khi đổi Wi-Fi ↔ 4G trên thiết bị thật), TC30 (Kiểm tra Wake Lock & khóa màn hình trên iOS/Android thật) | **NOT VERIFIED** | Môi trường tự động không có thiết bị di động thật, camera phần cứng thật và máy chủ TURN production. Cần kiểm thử thực địa trước khi bật `REMOTE_VISION_ENABLED=true`. |
