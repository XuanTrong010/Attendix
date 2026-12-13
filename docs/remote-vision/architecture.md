# Attendix Remote Vision V2 — Kiến trúc hệ thống

## 1. Tổng quan
**Attendix Remote Vision V2** cho phép giảng viên sử dụng camera của một thiết bị từ xa (điện thoại Android/iPhone, máy tính bảng, laptop có webcam) làm nguồn hình ảnh trực tiếp cho phiên điểm danh AI trên **Obsidian AI Command Center**, thông qua kết nối **WebRTC** (chỉ video, `audio: false`) và kênh tín hiệu **WebSocket bảo mật (`WSS`)** đi qua FastAPI backend hiện có.

### Phạm vi triển khai V2
- **Có hỗ trợ:** Một camera từ xa hoạt động tại một thời điểm trên mỗi buổi điểm danh; ghép nối bằng QR Code (token đặt trong URL `#fragment`) hoặc mã kết nối 6 chữ số dùng một lần; phê duyệt thiết bị từ màn hình giảng viên; đổi camera trước/sau từ xa (`RTCRtpSender.replaceTrack`); truyền frame sang pipeline AI nhận diện hiện tại; giám sát thông số WebRTC thực đo (`getStats()`); tự động kết nối lại có giới hạn (`backoff`); ngắt kết nối / thu hồi tức thì khi kết thúc buổi điểm danh; feature flag `REMOTE_VISION_ENABLED`.
- **Không thuộc phạm vi V2:** Đa camera đồng thời, RTSP/IP camera, ghi hình/lưu video, thu âm thanh, chia sẻ màn hình, ứng dụng native iOS/Android.

---

## 2. Sơ đồ kiến trúc tổng thể

```mermaid
flowchart LR
    subgraph Sender["Thiết bị gửi camera (RemoteCameraSender.jsx)"]
        SCam["getUserMedia (video only, audio: false)"]
        SPC["RTCPeerConnection (Offerer)"]
        SWS["WebSocket Client (/api/remote-vision/ws)"]
    end

    subgraph Backend["Attendix FastAPI Backend (Single Worker / Railway)"]
        REST["REST API (/api/remote-vision/*)"]
        HUB["RemoteVisionHub (In-Process WSS Signaling)"]
        DB[("SQLite /data/attendance.sqlite3\nremote_vision_pairings\nremote_vision_audit_events")]
        AI["AI Attendance Frame API\nPOST /api/attendance/sessions/{id}/frames"]
    end

    subgraph Receiver["Máy giảng viên (Obsidian AI Command Center)"]
        RUI["RemoteVisionPanel & BottomControlDock"]
        RWS["WebSocket Client (/api/remote-vision/ws)\nHttpOnly Cookie + Receiver Credential"]
        RPC["RTCPeerConnection (Answerer)"]
        ABS["Camera Source Abstraction (useLiveCamera)"]
    end

    STUN["STUN / Ephemeral TURN Server\n(REMOTE_VISION_TURN_* — cấu hình độc lập)"]

    SCam --> SPC
    SPC <-->|"DTLS-SRTP Video (P2P / TURN Relay)"| RPC
    SPC -.->|"ICE / STUN / TURN"| STUN
    RPC -.->|"ICE / STUN / TURN"| STUN

    SWS <-->|"WSS JSON Signaling"| HUB
    RWS <-->|"WSS JSON Signaling"| HUB
    RUI --> REST
    Sender --> REST
    REST <--> DB
    HUB <--> DB

    RPC -->|"MediaStream"| ABS
    ABS -->|"JPEG Frame (550ms, 800px, q=0.76)\n+ Frozen-Frame Guard"| AI
```

---

## 3. Luồng tuần tự ghép nối & truyền video WebRTC

```mermaid
sequenceDiagram
    autonumber
    participant L as Giảng viên (Receiver)
    participant API as Backend REST & WSS Hub
    participant S as Điện thoại (Sender)

    L->>API: POST /api/remote-vision/pairings (Session Cookie)
    API-->>L: pairing_id, qr_token, 6-digit code, receiver_credential
    L->>API: WSS /api/remote-vision/ws + connection.auth (receiver)
    Note over L: Hiển thị QR (#token=...) và mã 6 chữ số

    S->>API: POST /api/remote-vision/pairings/join (token hoặc code)
    API-->>S: pairing_id, sender_credential (memory-only), status=requested
    API-->>L: WSS pairing.request (device_label, device_category)
    S->>API: WSS /api/remote-vision/ws + connection.auth (sender)

    L->>API: POST /api/remote-vision/pairings/{id}/approve
    API-->>S: WSS pairing.approved
    Note over S: Người dùng tick đồng ý & bấm Bật camera (audio: false)

    S->>API: GET /api/remote-vision/ice-config (X-Remote-Vision-Credential)
    L->>API: GET /api/remote-vision/ice-config (Session Cookie)
    S->>API: WSS webrtc.offer (SDP)
    API-->>L: WSS webrtc.offer
    L->>API: WSS webrtc.answer (SDP)
    API-->>S: WSS webrtc.answer
    S<<-->>L: WSS webrtc.ice-candidate (hai chiều)
    S==>L: DTLS-SRTP Video Stream -> useLiveCamera -> AI Frame Pipeline

    L->>API: Kết thúc buổi điểm danh / Ngắt kết nối
    API-->>S: WSS connection.revoked (đóng WS & dừng camera)
    API-->>L: WSS connection.revoked
```

---

## 4. Các thành phần chính trong mã nguồn
| Lớp | Tệp | Vai trò |
| :--- | :--- | :--- |
| **Database Models** | `backend/app/models.py` | Bảng bổ sung `remote_vision_pairings` và `remote_vision_audit_events` (additive-only, tương thích ngược 100%). |
| **Configuration** | `backend/app/config.py`, `backend/app/production.py` | Đọc `REMOTE_VISION_*` env vars (`REMOTE_VISION_ENABLED=false` mặc định); mở rộng CSP `connect-src 'self' wss:`. |
| **Business Service** | `backend/app/services/remote_vision.py` | Vòng đời ghép nối 11 trạng thái, hash token/code/credential bằng SHA-256 + `hmac.compare_digest`, tạo ephemeral TURN credential theo RFC 5766, khóa chống brute-force 5 lần sai, audit logging. |
| **WebSocket Hub** | `backend/app/services/remote_vision_hub.py` | Quản lý peer `(pairing_id, role)` trong tiến trình đơn (`workers=1`), định tuyến signaling, thu hồi đồng loạt khi phiên kết thúc. |
| **REST & WS Router** | `backend/app/routers/remote_vision.py` | Expose REST `/api/remote-vision/*` và WebSocket `/api/remote-vision/ws` (kèm alias `/ws/remote-vision`), xác thực Origin chống CSWSH và xác thực cookie phiên `campuscheck_session`. |
| **Session Hook** | `backend/app/services/attendance.py`, `backend/app/routers/attendance.py` | Tự động thu hồi toàn bộ pairing hoạt động khi buổi điểm danh đóng/xóa. |
| **Frontend Utilities & Hook** | `frontend/src/utils/remote-vision.js`, `frontend/src/hooks/use-remote-vision.js` | Tạo URL WSS/QR `#fragment`, backoff reconnect, quản lý `RTCPeerConnection`, hàng đợi ICE, polling `getStats()`. |
| **Camera Abstraction** | `frontend/src/hooks/live-camera.js` | Chuyển đổi sạch giữa nguồn `local` và `remote`, xóa bounding box cũ, bảo vệ frame đứng (`frozen-frame guard`). |
| **UI Components** | `frontend/src/pages/RemoteCameraSender.jsx`, `frontend/src/components/attendance/RemoteVisionPanel.jsx`, `BottomControlDock.jsx`, `SmartCameraWorkspace.jsx`, `live-attendance.jsx` | Giao diện mobile sender độc lập không cần đăng nhập và điều khiển tích hợp trên Obsidian AI Command Center. |

---

## 5. Ràng buộc triển khai đơn tiến trình (Single-Worker)
- Railway production hiện chạy `numReplicas: 1` và `uvicorn.run(..., workers=1)` trên SQLite volume `/data`.
- `RemoteVisionHub` lưu kết nối WebSocket đang hoạt động trong bộ nhớ tiến trình đơn — phù hợp hoàn toàn với cấu hình hiện tại.
- Nếu trong tương lai nâng cấp lên nhiều replica/worker (`>1`), cần chuyển lớp pub/sub signaling sang Redis hoặc dịch vụ messaging tập trung trước khi bật multi-replica.
