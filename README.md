<div align="center">

<img src="frontend/public/attendix-logo.svg" alt="Attendix Logo" width="64" height="64" />

# Attendix — AI Attendance System

**Smart Recognition. Smart Attendance.**

Nền tảng Full-stack điểm danh sinh viên bằng Computer Vision chạy thuần CPU, tích hợp chống giả mạo khuôn mặt (Anti-Spoofing), truyền camera điện thoại không dây qua WebRTC và mã hóa dữ liệu sinh trắc học AES-256-GCM.

<br />

![Python](https://img.shields.io/badge/Python-3.12%2B-142C49?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.135%2B-142C49?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-315D8D?style=flat-square&logo=react&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-315D8D?style=flat-square&logo=tailwindcss&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV_DNN-CPU_ONNX-142C49?style=flat-square&logo=opencv&logoColor=white)
![WebRTC](https://img.shields.io/badge/WebRTC-Remote_Vision-315D8D?style=flat-square&logo=webrtc&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Railway-142C49?style=flat-square&logo=docker&logoColor=white)

<br />

[Live Demo](https://attendix-production.up.railway.app/) · [System Architecture](docs/architecture.md) · [Security Audit](SECURITY_AUDIT.md) · [Deployment Guide](DEPLOYMENT.md) · [Report Issue](https://github.com/XuanTrong010/Attendix/issues)

</div>

---

## Project Overview

Trong lớp học đại học quy mô lớn, điểm danh thủ công tốn thời gian giảng dạy và khó tổng hợp chuyên cần theo thời gian thực. Ngược lại, nhiều giải pháp nhận diện khuôn mặt hiện có dễ bị qua mặt bằng ảnh in hoặc màn hình điện thoại, đồng thời đòi hỏi hạ tầng GPU hoặc API AI trả phí tốn kém.

**Attendix** *(phát triển từ nền tảng CampusCheck)* được xây dựng để giải quyết trọn vẹn bài toán này trong một kiến trúc thống nhất, gọn nhẹ và sẵn sàng triển khai thực tế:

- **Đối tượng sử dụng:** Quản trị viên đào tạo (`Admin`), Giảng viên phụ trách lớp (`Lecturer`) và Sinh viên (`Student`).
- **Giá trị cốt lõi:** Chạy toàn bộ pipeline nhận diện 128 chiều và chống giả mạo khuôn mặt trực tiếp trên CPU trong một container duy nhất; hỗ trợ biến điện thoại thành camera lớp học qua QR Code; đặt con người làm trung tâm khi giảng viên luôn là người xác nhận cuối cùng trước khi lưu kết quả chính thức.

---

## Project Highlights

| Engineering Area | Implementation & Engineering Value |
| :--- | :--- |
| **Computer Vision (CPU-Native)** | Chạy đồng thời 4 mô hình ONNX (**YuNet**, **SFace**, **MiniFASNetV2**, **MiniFASNetV1SE**) qua OpenCV DNN theo mẫu Singleton, không cần GPU và không gửi ảnh sinh trắc học ra API bên ngoài. |
| **Anti-Spoofing & Fail-Closed Security** | Máy trạng thái 7 trạng thái phía Backend (`LIVENESS_MODE=enforced`) kết hợp Passive PAD đa tỷ lệ (`2.7x` & `4.0x`), kiểm tra trùng lặp frame bằng SHA-256 và Active Challenge-Response một lần. |
| **Real-Time WebRTC Streaming** | **Remote Vision V2** cho phép ghép nối camera điện thoại qua QR Code/mã 6 chữ số, trao đổi tín hiệu qua `wss://` có xác thực và hỗ trợ STUN + Cloudflare Realtime TURN khi khác mạng. |
| **Biometric Privacy & Encryption** | Mã hóa tại chỗ ảnh khuôn mặt và vector embedding bằng **AES-256-GCM** (`FACE_DATA_KEY`); tự động tạo snapshot mã hóa HKDF v2 kèm `manifest.json` SHA-256 trước mỗi lần migration. |
| **Role-Based Access & Auditability** | Phân quyền `Admin` / `Lecturer` (giới hạn chặt theo lớp được phân công trong DB) / `Student`, băm mật khẩu `scrypt`, cookie `HttpOnly`/`Secure`/`SameSite=strict` và lưu nhật ký kiểm toán. |
| **Dual Theme & Mobile-First UX** | Hệ thống thiết kế hai giao diện **Academic Navy** (Light Mode mặc định) và **Obsidian** (Dark Mode) chống nháy màu, tối ưu thao tác một tay trên điện thoại và bố cục Command Center ưu tiên camera. |

---

## Key Features

### Quản trị hệ thống (`Admin`)
- **Quản lý danh mục đào tạo:** Tạo và quản lý Ngành, Khóa, Môn học, Lớp sinh hoạt, gán môn cho lớp và phân công lớp giảng dạy cho từng giảng viên.
- **Quản lý sinh viên & Nhập Excel:** Tạo/sửa/chuyển lớp, nhập hàng loạt từ `.xlsx` (tối đa 1.000 dòng kèm bước xem trước lỗi từng dòng), xóa mềm và khôi phục trong mục **Hồ sơ đã xóa**.
- **Hàng đợi phê duyệt tập trung:** Duyệt tài khoản sinh viên tự đăng ký (đơn lẻ hoặc hàng loạt tối đa 50 hồ sơ), duyệt yêu cầu vào lớp và kiểm duyệt hồ sơ khuôn mặt 1–5 ảnh có lưu nhật ký.
- **Trung tâm kiểm thử AI & Liveness (`/diem-danh/kiem-thu`):** Hai chế độ tách biệt — kiểm thử nhận diện + Passive PAD trên ảnh tĩnh và kiểm thử Active Liveness trực tiếp qua camera mà không tạo bản ghi điểm danh thật.

### Giảng viên (`Lecturer`)
- **Obsidian / Academic AI Command Center (`/diem-danh`):** Khung camera kích thước lớn đi kèm thanh tiến độ trực tiếp, danh sách sinh viên đã/chưa điểm danh theo thời gian thực, Focus Mode, Fullscreen Mode và âm thanh xác nhận *Modern Success Chime* có chỉnh âm lượng.
- **Linh hoạt nguồn camera (Webcam & Remote Vision V2):** Chuyển đổi nhanh giữa camera máy tính và camera điện thoại từ xa thông qua QR Code hoặc mã kết nối 6 chữ số có phê duyệt thiết bị và chuyển đổi camera trước/sau.
- **Kiểm soát Liveness & Xác minh thủ công:** Chọn chế độ `Tắt` / `Hỗ trợ rà soát` / `Bắt buộc`, phát thử thách chủ động (`chớp mắt`, `quay trái`, `quay phải`, `gật đầu`) cho từng sinh viên cần kiểm chứng và xác nhận thủ công có lưu vết.
- **Dashboard phân tích & Báo cáo:** Theo dõi KPI, biểu đồ cột xu hướng chuyên cần (`7 ngày / 30 ngày / 6 tháng`), phân bố trạng thái điểm danh (Donut Chart), buổi học trong ngày, chuyên cần theo lớp và xuất báo cáo CSV UTF-8.

### Sinh viên (`Student`)
- **Tự đăng ký & Tra cứu trạng thái:** Đăng ký tài khoản tại `/dang-ky` và theo dõi tiến độ phê duyệt tại `/trang-thai-dang-ky` mà không cần mã kích hoạt thủ công.
- **Tự đăng ký khuôn mặt có đồng ý sinh trắc học:** Đọc chính sách, xác nhận đồng ý, tải lên hoặc chụp 1–5 ảnh (hỗ trợ tối ưu ảnh mobile và xử lý hướng EXIF), đồng thời có quyền **rút đồng ý và xóa ngay dữ liệu khuôn mặt**.
- **Yêu cầu tham gia lớp:** Gửi yêu cầu vào lớp sinh hoạt khi hồ sơ chưa được gán lớp chính.

---

## Feature Showcase

> **Live Production:** [https://attendix-production.up.railway.app/](https://attendix-production.up.railway.app/)
>
> *Repository hiện chưa lưu ảnh chụp màn hình tĩnh; quy trình xử lý cốt lõi của hệ thống AI và nhận diện được minh họa trực tiếp dưới đây theo đúng luồng mã nguồn thực tế.*

### AI Face Recognition & Strict Liveness V2 Pipeline

```mermaid
flowchart TD
  IN["Input: JPEG Frame<br/>(Local Webcam hoặc Remote Vision WebRTC)"] --> D["1. YuNet Face Detector<br/>Bounding Box + 5 Facial Landmarks"]
  D --> Q["2. Face Quality Assessment<br/>Kích thước · Độ sáng · Độ nét Laplacian · Góc đầu · Che khuất"]
  D --> E["3. SFace 128-D Recognizer<br/>L2-Normalized Cosine Match (ngưỡng 0.363)"]
  D --> P["4. MiniFASNetV2 (2.7x) + MiniFASNetV1SE (4.0x)<br/>ONNX CPU Passive PAD + FFT Moiré / Glare / Static MAD"]
  Q --> SM
  E --> SM
  P --> SM["5. Backend Strict Liveness V2 State Machine<br/>Anti-Replay SHA-256 · Multi-Face IoU Tracking · TTL 12s"]
  SM -- "real_prob thấp / trùng frame" --> SPOOF["SUSPECTED_SPOOF<br/>Chặn điểm danh · Xóa hits · Cảnh báo rà soát"]
  SM -- "điểm ranh giới [0.45..0.70)" --> CH["CHALLENGE_REQUIRED<br/>Cấp thử thách 1 lần: Blink / Turn Left-Right / Nod"]
  CH -- "Hoàn thành trên frame mới" --> LIVE
  SM -- "3 frame đạt ngưỡng + động học tự nhiên" --> LIVE["LIVE_VERIFIED<br/>Cấp LivenessVerificationProof phía Backend"]
  LIVE --> ATT["6. Attendance Gate (apply_frame)<br/>3 frame khớp ổn định -> Đề xuất Có mặt / Đi muộn"]
  ATT --> REV["7. Lecturer Review & Confirmation<br/>Lưu chính thức vào SQLite & Xuất CSV"]
```

---

## Tech Stack

| Category | Technologies |
| :--- | :--- |
| **Programming Languages** | Python 3.12+, JavaScript (ES Modules), SQL, CSS3 |
| **Frontend** | React 19, Vite 8, React Router 7, Lucide React, `qrcode` |
| **UI Framework** | Tailwind CSS 4, Custom Design System (Academic Navy & Obsidian Dual Theme) |
| **Backend** | FastAPI, Uvicorn, SQLAlchemy 2.0, WebSockets, OpenPyXL, DefusedXML |
| **Computer Vision & AI** | OpenCV DNN (`opencv-contrib-python-headless`), NumPy, YuNet, SFace, MiniFASNetV2, MiniFASNetV1SE |
| **Real-Time Communication** | WebRTC (`RTCPeerConnection`), WebSocket (`wss://`), STUN / Cloudflare Realtime TURN |
| **Database & Cryptography** | SQLite (`PRAGMA foreign_keys = ON`), AES-256-GCM & HKDF (`cryptography`), `scrypt` |
| **Testing** | Pytest, Python `unittest`, FastAPI `TestClient`, Node.js `node:assert` |
| **Deployment & Tooling** | Docker (Multi-stage Node 22 + Python 3.12), Railway, Git & GitHub |

---

## System Architecture

Attendix vận hành theo kiến trúc **Single-Container Same-Origin**: trên Production, một tiến trình Uvicorn duy nhất phục vụ đồng thời bản build tĩnh React SPA, RESTful API `/api/*` và WebSocket signaling `/api/remote-vision/ws`. Thiết kế này loại bỏ rủi ro chia sẻ cookie liên miền, đảm bảo toàn vẹn khóa ghi SQLite và giữ mức tiêu thụ tài nguyên thấp.

```mermaid
flowchart LR
  subgraph Clients["Clients (Browser)"]
    Desk["Desktop / Tablet UI<br/>(Command Center · Dashboard)"]
    Phone["Mobile Sender<br/>(/remote-camera/join)"]
  end

  subgraph Runtime["Docker Container (FastAPI + Uvicorn 1 Worker)"]
    Boundary["ProductionBoundary Middleware<br/>HTTPS · TrustedHost · CSP · CSRF · RBAC"]
    Signaling["RemoteVisionHub<br/>(Authenticated WSS Rooms)"]
    Engine["Singleton FaceEngine (CPU)<br/>YuNet · SFace · MiniFASNetV2/V1SE"]
    Liveness["LivenessSessionStore<br/>(In-Memory Tracks · Challenges · Proof)"]
  end

  subgraph Volume["Persistent Volume (/data)"]
    DB[("attendance.sqlite3<br/>Academic · Attendance · Encrypted Embeddings")]
    FaceDir[("attendance.sqlite3.face-images/<br/>AES-256-GCM Face Photos")]
    Backups[("backups/snapshot-id/<br/>HKDF v2 backup.enc + manifest.json")]
  end

  Desk -- "HTTPS Same-Origin /api/*" --> Boundary
  Phone -- "WebRTC MediaStream (STUN/TURN)" --> Desk
  Desk <-- "WSS Signaling" --> Signaling
  Phone <-- "WSS Signaling" --> Signaling
  Boundary --> Engine
  Engine --> Liveness
  Liveness -- "LivenessVerificationProof" --> Boundary
  Boundary --> DB
  Boundary --> FaceDir
  Boundary -. "Startup Snapshot" .-> Backups
```

**Các quyết định kiến trúc đáng chú ý:**
- **Fail-Closed Startup (`backend/app/production_config.py`):** Ứng dụng chủ động từ chối khởi chạy nếu thiếu mount point bền vững `/data`, thiếu `FACE_DATA_KEY` hoặc hostname không hợp lệ — tránh tình trạng chạy nhầm trên ổ đĩa tạm của container.
- **Tách biệt trạng thái nhất thời và dữ liệu bền vững:** Phiên đăng nhập, hàng đợi signaling WebRTC và bộ theo dõi Liveness đa khuôn mặt nằm hoàn toàn trong RAM có TTL; không lưu video thô, khung hình camera hay tọa độ landmark xuống cơ sở dữ liệu.

---

## Technical Challenges & Solutions

### 1. Ngăn chặn ảnh chụp cầm tay vượt qua kiểm tra Liveness
- **Challenge:** Khi người dùng cầm ảnh in hoặc màn hình điện thoại bằng tay trước webcam, độ rung tự nhiên của tay vẫn tạo ra biến thiên pixel giữa các frame (`temporal_mad`), khiến cơ chế kiểm tra chuyển động đơn giản hoặc chế độ cảnh báo không chặn bị qua mặt.
- **Solution:** Tích hợp cặp mô hình ONNX **MiniFASNetV2** (crop `2.7x` phân tích kết cấu vùng mặt) và **MiniFASNetV1SE** (crop `4.0x` nhận diện bối cảnh viền màn hình/giấy), kết hợp kiểm tra trùng lặp frame bằng SHA-256, theo dõi biến thiên tỉ lệ landmark nội tại (miễn nhiễm với hành vi di chuyển phẳng ảnh qua lại), Active Challenge-Response phía máy chủ và cổng fail-closed `LivenessVerificationProof` ngay trong `service.apply_frame`.
- **Result:** Loại bỏ hoàn toàn khả năng gửi cờ `liveness_verified` giả từ Frontend; mọi trường hợp `SUSPECTED_SPOOF`, thiếu chứng thực, hết hạn TTL (`12s`) hoặc lỗi model đều bị chặn tự động điểm danh và xóa chuỗi `hits` đang tích lũy.

### 2. Vận hành 4 mô hình AI ONNX ổn định trên môi trường CPU không GPU
- **Challenge:** Nạp lại trọng số theo request hoặc cài thêm runtime nặng (PyTorch / ONNXRuntime riêng) dễ làm tăng mạnh RAM và gây treo worker khi nhiều frame được gửi liên tiếp.
- **Solution:** Tái sử dụng sẵn **OpenCV DNN** cho toàn bộ 4 mô hình (`YuNet`, `SFace`, `MiniFASNetV2`, `MiniFASNetV1SE`) tải có kiểm tra SHA-256 ngay lúc build Docker, nạp một lần duy nhất trong Singleton `FaceEngine`, dùng lại khung hình đã giải mã và giới hạn xử lý frame đồng thời qua `frame_worker` lock + giới hạn tốc độ lấy mẫu phía server.
- **Result:** Toàn bộ chuỗi phát hiện, nhận diện và chống giả mạo chạy mượt trên một container CPU tiêu chuẩn, không phát sinh chi phí GPU hay API AI bên thứ ba.

### 3. Truyền camera không dây từ điện thoại an toàn qua mạng khác nhau (Remote Vision V2)
- **Challenge:** Nhiều phòng học thiếu webcam góc rộng hoặc vị trí đặt máy tính không thuận lợi; việc mở kênh truyền video không dây lại đặt ra nguy cơ rò rỉ token qua URL log, tấn công WebSocket cross-origin (CSWSH) và chặn NAT giữa Wi-Fi trường học với mạng 4G/5G.
- **Solution:** Truyền token ghép nối một lần trong URL hash fragment (`#token=`) thay vì query string, yêu cầu giảng viên phê duyệt thiết bị trước khi cho phép trao đổi SDP/ICE, xác thực WebSocket ngay khung đầu tiên (`connection.auth`) kèm kiểm tra `Origin` nghiêm ngặt, đồng thời cấp thông tin ICE động hỗ trợ STUN và Cloudflare Realtime TURN.
- **Result:** Giảng viên có thể ghép nối điện thoại trong vài giây bằng QR Code, chuyển đổi camera trước/sau từ xa, và kết nối tự động bị thu hồi ngay khi buổi điểm danh kết thúc.

### 4. Bảo vệ dữ liệu sinh trắc học & An toàn nâng cấp trên SQLite Volume
- **Challenge:** Lưu ảnh chân dung chưa mã hóa hoặc chạy migration trực tiếp trên SQLite production tiềm ẩn rủi ro lộ dữ liệu khi sao lưu và khó khôi phục nếu migration gặp sự cố.
- **Solution:** Mã hóa toàn bộ ảnh (đã loại bỏ metadata) và vector embedding bằng **AES-256-GCM** gắn với `FACE_DATA_KEY`, lưu trữ ngoài thư mục `frontend/`, dùng `volume_lock` đảm bảo quyền sở hữu đơn tiến trình và tự động tạo bản snapshot mã hóa HKDF v2 (`backup.enc` + `manifest.json` SHA-256) mỗi khi khởi động trước migration.
- **Result:** Bảo vệ dữ liệu khuôn mặt ở trạng thái nghỉ, ngăn đồng bộ nhầm kho ảnh vào ảnh Docker và cho phép đối soát/khôi phục bản sao lưu có xác thực toàn vẹn.

---

## Project Structure

```text
Attendix/
├── ai_engine/                  # Lõi Computer Vision & Anti-Spoofing chạy thuần CPU
│   ├── config.py               # Cấu hình đường dẫn model, ngưỡng nhận diện và chất lượng
│   ├── detector.py             # YuNet Face Detector + 5 facial landmarks
│   ├── recognizer.py           # SFace 128-D embedding extraction
│   ├── enrollment.py           # Kiểm tra chất lượng và độ nhất quán bộ 1–5 ảnh đăng ký
│   ├── liveness.py             # MiniFASNetV2/V1SE ONNX PAD, EAR blink, head pose, face quality
│   ├── pipeline.py             # Singleton FaceEngine tuần tự hóa truy cập đa luồng
│   ├── fetch_models.py         # Tải và đối chiếu kích thước + SHA-256 cho 4 mô hình ONNX
│   └── tests/                  # Kiểm thử đơn vị và đánh giá pipeline AI
├── backend/                    # Dịch vụ FastAPI, Business Logic & lớp lưu trữ bảo mật
│   ├── app/
│   │   ├── main.py             # Entrypoint phát triển cục bộ
│   │   ├── production.py       # Entrypoint Production (HTTPS, HSTS, CSP, TrustedHost, SPA tĩnh)
│   │   ├── production_config.py# Kiểm tra cấu hình fail-closed cho Railway / Cloud Run
│   │   ├── models.py           # Lược đồ SQLAlchemy ORM và các bảng nhật ký kiểm toán
│   │   ├── security.py         # scrypt, quản lý phiên, CSRF protection và rate limiting
│   │   ├── face_crypto.py      # Mã hóa AES-256-GCM cho ảnh và embedding
│   │   ├── storage_backup.py   # Khóa volume và tạo snapshot mã hóa tự động khi khởi động
│   │   ├── restore_backup.py   # Kiểm tra toàn vẹn và đối soát khôi phục dữ liệu
│   │   ├── routers/            # Định tuyến RESTful API và WebSocket signaling
│   │   └── services/           # Business Logic (attendance, liveness, remote_vision, management...)
│   ├── requirements.txt        # Dependencies môi trường chạy Backend
│   └── tests/                  # Kiểm thử bảo mật, Liveness, Remote Vision, Dashboard, Production
├── frontend/                   # Ứng dụng React 19 SPA (Vite 8 + Tailwind CSS 4)
│   ├── public/                 # Tài nguyên thương hiệu (attendix-logo.svg, qnu-logo.png, theme-init.js)
│   ├── src/
│   │   ├── components/         # UI Design System, AppLayout, AuthLayout, Command Center, Dashboard
│   │   ├── hooks/              # Quản lý camera, Remote Vision WebRTC, theme và API query
│   │   ├── pages/              # Dashboard, Attendance, Students, Classes, History, FrameTest, Sender
│   │   ├── styles/             # Semantic CSS tokens (Academic Navy / Obsidian), layout & pages
│   │   └── utils/              # Xử lý liveness, âm thanh chime, tối ưu ảnh mobile, thống kê
│   └── tests/                  # 9 bộ Unit Test viết bằng Node.js
├── docs/                       # Tài liệu kiến trúc, UI Design System, Remote Vision & triển khai
├── scripts/                    # Công cụ khởi chạy cục bộ và kiểm tra phát hành
├── Dockerfile                  # Multi-stage Docker build (Node 22 + Python 3.12 + fetch_models)
├── railway.json                # Cấu hình build/deploy, health check và graceful drain trên Railway
├── .env.example                # Mẫu biến môi trường an toàn (không chứa bí mật)
├── DEPLOYMENT.md               # Tài liệu triển khai và vận hành
└── SECURITY_AUDIT.md           # Đánh giá bảo mật và giới hạn hệ thống sinh trắc học
```

---

## Getting Started

### Prerequisites

- **Python:** `3.12` – `3.14`
- **Node.js:** `>= 22.12` *(hoặc `^20.19.0`)* cùng `npm`
- **Git**

### Installation

```bash
# 1. Clone repository
git clone https://github.com/XuanTrong010/Attendix.git
cd Attendix
```

```powershell
# 2. Tạo môi trường ảo Python và cài đặt dependencies (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt -r .\ai_engine\requirements.txt

# 3. Tải và xác thực SHA-256 cho 4 mô hình ONNX (YuNet, SFace, MiniFASNetV2, MiniFASNetV1SE)
.\.venv\Scripts\python.exe -m ai_engine.fetch_models --directory backend/data/ai-models

# 4. Cài đặt dependencies Frontend
cd frontend
npm ci
cd ..
```

*(Trên macOS/Linux, thay `.\.venv\Scripts\python.exe` bằng `./.venv/bin/python`.)*

### Configuration

```powershell
# Sao chép file mẫu cấu hình
Copy-Item .env.example .env

# Tạo tài khoản quản trị đầu tiên (nhập mật khẩu ẩn, lưu hash scrypt vào SQLite)
.\.venv\Scripts\python.exe -m backend.app.setup_security

# Sinh khóa mã hóa sinh trắc học AES-256-GCM (FACE_DATA_KEY — 64 ký tự hex)
.\.venv\Scripts\python.exe -m backend.app.setup_security --face-key
```

> Giữ bí mật `.env` và sao lưu `FACE_DATA_KEY` tách biệt với database; không bao giờ commit khóa hoặc đặt tiền tố `VITE_` cho biến bí mật.

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `DATABASE_PATH` | `backend/data/attendance.sqlite3` | Đường dẫn SQLite (trên Production đặt `/data/attendance.sqlite3` trong Volume) |
| `FACE_DATA_KEY` | `<64-hex-characters>` | Khóa mã hóa AES-256-GCM cho ảnh, embedding và backup v2 |
| `PUBLIC_HOSTNAME` | `attendix-production.up.railway.app` | Tên miền Production (hoặc tự nhận từ `RAILWAY_PUBLIC_DOMAIN`) |
| `ADMIN_COOKIE_SECURE` | `0` *(local)* / `1` *(production)* | Bắt buộc gửi session cookie qua HTTPS |
| `FACE_RECOGNITION_THRESHOLD` | `0.363` | Ngưỡng tương đồng cosine của SFace |
| `LIVENESS_MODE` | `enforced` | Chế độ kiểm tra Liveness: `off` \| `advisory` \| `enforced` |
| `REMOTE_VISION_ENABLED` | `true` | Bật/tắt chức năng camera không dây Remote Vision V2 |
| `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` | *(tùy chọn)* | Key ID Cloudflare Realtime TURN cho kết nối khác mạng |
| `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` | *(tùy chọn)* | API Token Cloudflare Realtime TURN (chỉ dùng phía Backend) |

### Run Project

```powershell
# Cách 1 — Chạy 2 terminal riêng
# Terminal 1: FastAPI Backend (http://127.0.0.1:8000)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log

# Terminal 2: Vite Frontend (http://localhost:5173)
cd frontend
npm run dev
```

```powershell
# Cách 2 — Chạy nhanh bằng một lệnh trên Windows PowerShell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-campuscheck-local.ps1
# Dừng an toàn:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop-campuscheck-local.ps1
```

- **Frontend Local:** `http://localhost:5173`
- **Backend API & Swagger UI (chỉ bật ở Local):** `http://127.0.0.1:8000/docs`

---

## API Documentation

Toàn bộ API được phục vụ dưới tiền tố `/api` (WebSocket signaling tại `/api/remote-vision/ws` và `/ws/remote-vision`). Trên Production, `/docs`, `/redoc` và `/openapi.json` tự động bị ẩn.

- **Authentication:** Cookie phiên `campuscheck_session` (`HttpOnly`, `SameSite=strict`, `Secure` trên HTTPS); mọi thao tác thay đổi dữ liệu kiểm tra Origin chống CSRF.
- **Error Handling:** Phản hồi lỗi nhất quán dạng `{"error": {"code": "<error_code>", "message": "<chi_tiet>"}}` kèm mã HTTP chuẩn (`401`, `403`, `404`, `409`, `422`, `429`).

| Endpoint | Method | Auth / Role | Mô tả |
| :--- | :---: | :--- | :--- |
| `/api/health` | `GET` | Public | Kiểm tra trạng thái máy chủ và SQLite |
| `/api/liveness/public-status` | `GET` | Public | Trạng thái chế độ Liveness và sẵn sàng của mô hình MiniFASNet |
| `/api/remote-vision/public-status` | `GET` | Public | Trạng thái kích hoạt của Remote Vision V2 |
| `/api/auth/login`, `/api/auth/logout`, `/api/auth/session` | `POST` / `GET` | Public / Session | Đăng nhập, đăng xuất và truy vấn phiên hiện tại |
| `/api/auth/register`, `/api/auth/registration-status` | `POST` | Public | Sinh viên tự đăng ký và tra cứu kết quả phê duyệt |
| `/api/dashboard/overview` | `GET` | Admin / Lecturer | Dữ liệu KPI, biểu đồ cột chuyên cần, phân bố & hoạt động gần đây |
| `/api/classes`, `/api/students`, `/api/students/import/*` | `GET` / `POST` / `PUT` / `DELETE` | Admin / Scoped Lecturer | Quản lý lớp, sinh viên, xóa mềm/khôi phục và nhập Excel |
| `/api/students/{id}/face-images`, `/api/students/{id}/face-registration` | `GET` / `POST` / `DELETE` | Owner Student / Admin | Quản lý 1–5 ảnh đăng ký và trích xuất embedding 128-D |
| `/api/attendance/sessions/{id}/frames` | `POST` | Admin / Assigned Lecturer | Gửi frame JPEG nhận diện + xác minh Strict Liveness V2 |
| `/api/attendance/sessions/{id}/liveness-mode` | `PUT` | Admin / Assigned Lecturer | Đổi chế độ Liveness (`off` / `advisory` / `enforced`) |
| `/api/attendance/sessions/{id}/liveness-challenge` | `POST` | Admin / Assigned Lecturer | Tạo thử thách Active Liveness một lần phía máy chủ |
| `/api/attendance/sessions/{id}/results`, `/api/attendance/sessions/{id}/csv` | `PUT` / `GET` | Admin / Assigned Lecturer | Lưu kết quả chính thức và xuất CSV |
| `/api/remote-vision/pairings*`, `/api/remote-vision/ws` | `POST` / `GET` / `WS` | Admin / Lecturer / Paired Sender | Tạo mã QR/6 chữ số, phê duyệt thiết bị và signaling WebRTC |
| `/api/classes/{id}/face-recognition/test`, `/api/liveness/test-frame` | `POST` | Admin | Kiểm thử ảnh tĩnh và Active Liveness trực tiếp (không ghi điểm danh) |

Ví dụ gọi kiểm tra trạng thái Liveness trên Production:

```bash
curl -s https://attendix-production.up.railway.app/api/liveness/public-status
```

```json
{
  "enabled": true,
  "mode": "enforced",
  "model_version": "attendix-strict-liveness-v2",
  "pad_model_version": "minifasnet-v2-v1se-ensemble-v2",
  "pad_model_ready": true
}
```

---

## Testing & Deployment

### Automated Tests & Production Build

```powershell
# Cài dependencies kiểm thử
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-test.txt

# Chạy từng bộ test Backend & AI độc lập (tránh dùng chung SQLite fixture)
.\.venv\Scripts\python.exe -m pytest backend/tests/test_hybrid_liveness.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_remote_vision.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_dashboard_analytics.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_student_deletion.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_mobile_face_upload.py -q
.\.venv\Scripts\python.exe -m unittest backend.tests.test_production -v
.\.venv\Scripts\python.exe -m unittest backend.tests.test_face_security -v
.\.venv\Scripts\python.exe -m pytest ai_engine/tests -ra

# Build Frontend Production & chạy 9 bộ Unit Test Node.js
cd frontend
npm run build
Get-ChildItem tests\*.mjs | ForEach-Object { node $_.FullName }
cd ..
```

### Cloud Deployment (Railway)

- **Live Production URL:** [https://attendix-production.up.railway.app/](https://attendix-production.up.railway.app/)
- **Container & Config:** Sử dụng multi-stage [`Dockerfile`](Dockerfile) (build React + cài Python + tải xác thực SHA-256 4 tệp ONNX) cùng [`railway.json`](railway.json) (`python -m backend.app.production`, `numReplicas: 1`, `GET /api/health` timeout `180s`, gắn Persistent Volume tại `/data`).
- **Tài liệu vận hành:** Xem [`DEPLOYMENT.md`](DEPLOYMENT.md), [`docs/deployment/railway-migration.md`](docs/deployment/railway-migration.md) và [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md) (bao gồm các giới hạn thực tế của hệ thống chống giả mạo 2D trên CPU).

---

## Skills Demonstrated

| Skill | Bằng chứng cụ thể trong dự án |
| :--- | :--- |
| **Full-Stack Development** | Xây dựng đồng bộ React 19 SPA (Design System, Dual Theme, Responsive) và FastAPI REST + WebSocket Backend. |
| **Computer Vision & Applied AI** | Tích hợp YuNet, SFace 128-D và ensemble MiniFASNetV2/V1SE trên OpenCV DNN CPU, xử lý chất lượng ảnh, EAR blink và ước lượng góc đầu 3D (`solvePnP`). |
| **Real-Time Communication** | Thiết kế giao thức ghép nối QR/6 chữ số, WebSocket signaling hub phân tách vai trò sender/receiver và WebRTC MediaStream kèm STUN/TURN. |
| **Application & Biometric Security** | Thiết kế luồng fail-closed chống giả mạo phía máy chủ, mã hóa AES-256-GCM, băm mật khẩu `scrypt`, chống CSRF/CSWSH và cơ chế đồng ý/xóa dữ liệu sinh trắc học. |
| **System Architecture & Database Design** | Thiết kế lược đồ SQLite quan hệ có kiểm toán (`liveness_audit_events`, `account_review_events`, `face_review_events`), cơ chế backup/restore mã hóa HKDF v2 và soft-delete bảo toàn lịch sử. |
| **Testing & Cloud Deployment** | Viết bộ kiểm thử Backend (`pytest`/`unittest`), AI pipeline và Frontend Node tests; đóng gói multi-stage Docker và vận hành trên Railway Persistent Volume. |

---

## License

Repository hiện chưa đính kèm tệp `LICENSE` (**All Rights Reserved** — mọi quyền thuộc về tác giả trừ khi có thỏa thuận khác).

Các mô hình AI bên thứ ba được tải tự động qua `ai_engine.fetch_models` giữ nguyên giấy phép gốc:
- **YuNet** (`face_detection_yunet_2023mar.onnx`, OpenCV Zoo) — MIT License.
- **SFace** (`face_recognition_sface_2021dec.onnx`, OpenCV Zoo) — Apache License 2.0.
- **MiniFASNetV2 & MiniFASNetV1SE** (Minivision Silent-Face-Anti-Spoofing ONNX) — Apache License 2.0.

---

## Author & Contact

<div align="left">

[![GitHub](https://img.shields.io/badge/GitHub-XuanTrong010-142C49?style=flat-square&logo=github&logoColor=white)](https://github.com/XuanTrong010)
[![Repository](https://img.shields.io/badge/Repository-Attendix-315D8D?style=flat-square&logo=git&logoColor=white)](https://github.com/XuanTrong010/Attendix)
[![Live Demo](https://img.shields.io/badge/Live_Demo-attendix--production-142C49?style=flat-square&logo=railway&logoColor=white)](https://attendix-production.up.railway.app/)

</div>
