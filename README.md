<div align="center">

<img src="frontend/public/attendix-logo.svg" alt="Attendix Logo" width="56" height="56" />

# Attendix

**Hệ thống điểm danh sinh viên bằng AI chạy thuần CPU, tích hợp Anti-Spoofing và Remote Camera.**

Nền tảng Full-stack quản lý đào tạo và điểm danh khuôn mặt thời gian thực cho môi trường đại học, tối ưu hiệu năng CPU không cần GPU, bảo vệ dữ liệu sinh trắc học bằng mã hóa AES-256-GCM và hỗ trợ biến điện thoại thành camera điểm danh từ xa qua WebRTC.

<br />

![Python](https://img.shields.io/badge/Python-3.12%2B-1E293B?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.135%2B-1E293B?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-1E293B?style=flat-square&logo=react&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-DNN_CPU-1E293B?style=flat-square&logo=opencv&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Multi--stage-1E293B?style=flat-square&logo=docker&logoColor=white)

<br />

[Live Demo](https://attendix-production.up.railway.app/) · [Architecture](docs/architecture.md) · [Security Audit](SECURITY_AUDIT.md) · [Deployment](DEPLOYMENT.md) · [Changelog](CHANGELOG.md)

</div>

---

## Overview

Trong lớp học đại học, điểm danh thủ công tốn thời gian, còn các hệ thống nhận diện khuôn mặt cơ bản dễ bị qua mặt bằng ảnh in hoặc màn hình điện thoại và thường phụ thuộc vào API AI trả phí hoặc máy chủ GPU tốn kém.

**Attendix** *(trước đây là CampusCheck)* giải quyết bài toán này bằng một kiến trúc gọn nhẹ, triển khai trong một container duy nhất:

- **Đối tượng sử dụng:** Quản trị viên đào tạo (`Admin`), Giảng viên phụ trách lớp (`Lecturer`) và Sinh viên (`Student`).
- **Giá trị kỹ thuật cốt lõi:** Toàn bộ pipeline phát hiện khuôn mặt, trích xuất vector đặc trưng 128 chiều và chống giả mạo khuôn mặt (Anti-Spoofing) chạy trực tiếp trên CPU với mức RAM đỉnh khoảng 145 MB, không gửi dữ liệu sinh trắc học sang dịch vụ bên thứ ba.
- **Trách nhiệm xác nhận:** AI chỉ đưa ra đề xuất sau khi vượt qua kiểm tra Liveness và ổn định 3 frame; giảng viên luôn là người rà soát và xác nhận kết quả chính thức trước khi lưu vào lịch sử.

---

## Key Features

- **Nhận diện khuôn mặt thời gian thực:** Kết hợp mô hình YuNet (`face_detection_yunet_2023mar.onnx`) để phát hiện khuôn mặt cùng 5 điểm landmark và SFace (`face_recognition_sface_2021dec.onnx`) để so khớp cosine vector 128-D (ngưỡng mặc định `0.363`) với cơ chế ổn định 3 frame liên tiếp.
- **Strict Liveness V2 & Chống giả mạo (Anti-Spoofing):** Tích hợp bộ đôi ONNX **MiniFASNetV2** (scale `2.7x`) và **MiniFASNetV1SE** (scale `4.0x`) qua OpenCV DNN, kết hợp phân tích vân màn hình (moiré FFT), phản chiếu chói, khung hình lặp lại và máy trạng thái 7 trạng thái theo cơ chế fail-closed phía Backend (`LIVENESS_MODE=enforced`). Hỗ trợ Active Challenge-Response do máy chủ cấp phát một lần (`blink`, `turn_left`, `turn_right`, `nod`) và phòng kiểm thử riêng tại `/diem-danh/kiem-thu`.
- **Remote Vision V2 (Camera không dây qua WebRTC):** Cho phép giảng viên ghép nối điện thoại Android, iPhone, máy tính bảng hoặc laptop phụ làm camera điểm danh từ xa bằng QR Code hoặc mã 6 chữ số, trao đổi tín hiệu qua WebSocket có xác thực (`wss://`), hỗ trợ STUN/TURN (Cloudflare Realtime TURN hoặc coturn), phê duyệt thiết bị, chuyển camera trước/sau và tự động thu hồi khi kết thúc buổi học.
- **Phân quyền & Quản trị dữ liệu sinh trắc học:** Kiểm soát truy cập theo vai trò (`Authentication` & `Authorization`) với mật khẩu băm `scrypt` và session cookie `HttpOnly`/`Secure`/`SameSite=strict`. Sinh viên tự đăng ký tài khoản chờ duyệt, chủ động đồng ý và tải 1–5 ảnh đăng ký khuôn mặt, có quyền rút đồng ý và xóa dữ liệu sinh trắc học bất cứ lúc nào.
- **Mã hóa đầu cuối & Sao lưu an toàn:** Ảnh khuôn mặt (đã lọc metadata) và embedding 128-D được mã hóa tại chỗ bằng **AES-256-GCM** (`FACE_DATA_KEY`). Khi khởi động ở chế độ Production, hệ thống tự động khóa volume và tạo snapshot mã hóa HKDF v2 (`backup.enc` kèm `manifest.json` kiểm tra SHA-256) trước khi chạy migration.
- **Dashboard phân tích & Nghiệp vụ đào tạo:** Quản lý ngành, khóa, lớp sinh hoạt, môn học, nhập danh sách sinh viên từ Excel (`.xlsx`), xóa mềm kèm khôi phục hồ sơ, theo dõi biểu đồ cột xu hướng chuyên cần (`7 ngày / 30 ngày / 6 tháng`), phân bố trạng thái điểm danh, xuất báo cáo CSV UTF-8 và phản hồi âm thanh *Modern Success Chime*.
- **Dual Theme & Responsive Design:** Hỗ trợ song song hai giao diện **Academic Navy** (Light Mode mặc định) và **Obsidian** (Dark Mode) chống nháy màu khi tải trang (`theme-init.js`), tối ưu cho Desktop, Tablet và Mobile (Bottom Navigation, AI Command Center ưu tiên khung camera và trang đăng nhập phong cách University Portal tích hợp nhận diện Trường Đại học Quy Nhơn).

---

## Tech Stack

| Category | Technologies |
| :--- | :--- |
| **Programming Languages** | Python 3.12+, JavaScript (ES Modules), SQL, CSS3 |
| **Frontend** | React 19, Vite 8, React Router 7, Lucide React, `qrcode` |
| **UI Framework** | Tailwind CSS 4, Custom Semantic Design Tokens (Academic Navy & Obsidian) |
| **Backend** | FastAPI, Uvicorn, SQLAlchemy 2.0, WebSockets, OpenPyXL, DefusedXML |
| **AI & Computer Vision** | OpenCV DNN (`opencv-contrib-python-headless`), NumPy, YuNet, SFace, MiniFASNetV2, MiniFASNetV1SE |
| **Real-Time Media** | WebRTC (`RTCPeerConnection`), WebSocket (`wss://`), STUN / Cloudflare Realtime TURN |
| **Database** | SQLite (`PRAGMA foreign_keys = ON`) + Persistent Volume `/data` |
| **Authentication & Authorization** | `scrypt` Password Hashing, Server-side Sessions, `HttpOnly`/`Secure`/`SameSite=strict` Cookies, CSRF Origin Checks, AES-256-GCM (`cryptography`) |
| **Testing** | Pytest, Python `unittest`, FastAPI `TestClient`, Node.js `node:assert` |
| **Deployment** | Docker (Multi-stage Node 22 + Python 3.12), Railway |
| **Version Control** | Git, GitHub |

---

## System Architecture

Ứng dụng áp dụng mô hình **Single-Container Same-Origin Architecture** ở môi trường Production: FastAPI vừa phục vụ RESTful API `/api/*`, WebSocket signaling `/api/remote-vision/ws`, vừa phục vụ bản build tĩnh của React SPA trên cùng một nguồn HTTPS, giúp loại bỏ rủi ro cross-origin cookie và đơn giản hóa cấu hình CORS.

Các nguyên tắc thiết kế nổi bật trong mã nguồn:

- **Singleton Model Runtime (`FaceEngine`):** Nạp duy nhất một lần 4 mô hình ONNX khi khởi động và tuần tự hóa bằng thread lock, tránh rò rỉ RAM theo từng request.
- **Fail-Closed Security Boundary (`production.py` & `production_config.py`):** Từ chối khởi động nếu thiếu Persistent Volume `/data`, thiếu khóa `FACE_DATA_KEY`, hoặc sai cấu hình hostname; mọi luồng điểm danh tự động từ chối ghi nhận khi không có `LivenessVerificationProof` hợp lệ từ Backend.
- **Ephemeral Biometric Runtime State:** Phiên đăng nhập, hàng đợi tín hiệu WebRTC (`RemoteVisionHub`) và bộ theo dõi Liveness đa khuôn mặt (`LivenessSessionStore`) lưu hoàn toàn trong RAM có giới hạn TTL — tuyệt đối không ghi video thô hay landmark xuống Database.

```mermaid
flowchart LR
  subgraph Client["Client Layer"]
    Web["React SPA<br/>(Desktop & Mobile)"]
    Sender["Remote Camera Sender<br/>(Phone / Tablet)"]
  end

  subgraph Server["Single-Container Backend (FastAPI + Uvicorn)"]
    Guard["Production Boundary<br/>HTTPS · TrustedHost · RBAC · CSRF"]
    WS["RemoteVisionHub<br/>(WSS Signaling)"]
    AI["FaceEngine (OpenCV DNN CPU)<br/>YuNet -> SFace -> MiniFASNetV2/V1SE"]
    Gate["Strict Liveness V2<br/>7-State Machine & Anti-Replay"]
  end

  subgraph Storage["Persistent Volume (/data)"]
    SQLite[("SQLite DB<br/>attendance.sqlite3")]
    Photos[("Encrypted Face Store<br/>AES-256-GCM")]
    Snap[("Startup Snapshots<br/>HKDF v2 backup.enc")]
  end

  Web -- "HTTPS /api/*" --> Guard
  Sender -- "WebRTC Video (STUN/TURN)" --> Web
  Web <-- "WSS Signaling" --> WS
  Sender <-- "WSS Signaling" --> WS
  Guard --> AI
  AI --> Gate
  Gate -- "Verified Proof" --> Guard
  Guard --> SQLite
  Guard --> Photos
  Guard -. "Pre-migration Backup" .-> Snap
```

---

## Project Structure

```text
Attendix/
├── ai_engine/                  # Module AI chạy thuần CPU (không lưu trạng thái giữa các request)
│   ├── config.py               # Đường dẫn model, ngưỡng nhận diện và tham số kiểm tra chất lượng
│   ├── detector.py             # Phát hiện khuôn mặt & 5 landmark (YuNet)
│   ├── recognizer.py           # Trích xuất vector đặc trưng 128-D (SFace)
│   ├── enrollment.py           # Kiểm tra chất lượng & độ nhất quán bộ 1–5 ảnh đăng ký
│   ├── liveness.py             # MiniFASNetV2/V1SE ONNX PAD, EAR blink, ước lượng góc đầu, chất lượng ảnh
│   ├── pipeline.py             # Facade FaceEngine (Singleton + thread-safe lock)
│   ├── fetch_models.py         # Tải và xác thực kích thước + SHA-256 cho cả 4 tệp ONNX
│   └── tests/                  # Unit Test và kiểm thử đánh giá bảo mật AI
├── backend/                    # Dịch vụ FastAPI, Business Logic và lớp lưu trữ
│   ├── app/
│   │   ├── main.py             # Entrypoint phát triển cục bộ
│   │   ├── production.py       # Entrypoint Production (HTTPS, CSP, HSTS, TrustedHost, SPA tĩnh)
│   │   ├── production_config.py# Kiểm tra biến môi trường fail-closed cho Railway / Cloud Run
│   │   ├── models.py           # Lược đồ SQLAlchemy ORM và các bảng audit
│   │   ├── security.py         # scrypt, quản lý phiên, rate limiting, chống CSRF
│   │   ├── face_crypto.py      # Mã hóa / giải mã AES-256-GCM cho ảnh và embedding
│   │   ├── storage_backup.py   # Khóa volume và tạo snapshot mã hóa khi khởi động
│   │   ├── restore_backup.py   # Xác minh integrity và đối soát phục hồi bản sao lưu
│   │   ├── routers/            # Định tuyến RESTful API và WebSocket
│   │   └── services/           # Tầng Business Logic (attendance, liveness, remote_vision, management...)
│   ├── requirements.txt        # Dependencies môi trường chạy Backend
│   └── tests/                  # Kiểm thử bảo mật, Liveness, Remote Vision, Dashboard và Production
├── frontend/                   # Giao diện React SPA (Vite 8 + Tailwind CSS 4)
│   ├── public/                 # Tài nguyên tĩnh (attendix-logo.svg, qnu-logo.png, theme-init.js)
│   ├── src/
│   │   ├── components/         # Design System UI, AppLayout, AuthLayout, Command Center & Dashboard
│   │   ├── hooks/              # Quản lý vòng đời camera, WebRTC Remote Vision, theme và gọi API
│   │   ├── pages/              # Dashboard, Attendance, Students, Classes, History, FrameTest, RemoteCameraSender
│   │   ├── styles/             # Semantic CSS tokens (Academic Navy / Obsidian), layout và pages
│   │   └── utils/              # Xử lý liveness, âm thanh chime, chuẩn hóa ảnh mobile, phân tích dữ liệu
│   └── tests/                  # 9 bộ Unit Test bằng Node.js
├── docs/                       # Tài liệu kiến trúc, UI/UX, Remote Vision và hướng dẫn triển khai
├── scripts/                    # Script hỗ trợ chạy cục bộ và kiểm tra gói phát hành
├── Dockerfile                  # Build đa tầng (Node 22 + Python 3.12 + tải model ONNX có kiểm SHA-256)
├── railway.json                # Cấu hình triển khai Railway, health check và graceful drain
├── .env.example                # Mẫu biến môi trường an toàn
├── DEPLOYMENT.md               # Nhật ký và hướng dẫn vận hành triển khai
└── SECURITY_AUDIT.md           # Báo cáo đánh giá bảo mật và giới hạn sinh trắc học
```

---

## Getting Started

### Prerequisites

- **Python:** `3.12` – `3.14`
- **Node.js:** `>= 22.12` *(hoặc `^20.19.0`)* kèm `npm`
- **Git**

### Installation

1. Clone repository về máy:

```bash
git clone https://github.com/XuanTrong010/Attendix.git
cd Attendix
```

2. Tạo môi trường ảo Python và cài đặt dependencies cho Backend và AI Engine:

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt -r .\ai_engine\requirements.txt
```

```bash
# macOS / Linux
python3 -m venv .venv
./.venv/bin/python -m pip install -r backend/requirements.txt -r ai_engine/requirements.txt
```

3. Tải và xác thực SHA-256 cho 4 mô hình ONNX (YuNet, SFace, MiniFASNetV2, MiniFASNetV1SE):

```powershell
.\.venv\Scripts\python.exe -m ai_engine.fetch_models --directory backend/data/ai-models
```

4. Cài đặt dependencies cho Frontend:

```bash
cd frontend
npm ci
cd ..
```

### Configuration

Sao chép tệp mẫu `.env.example` thành `.env` tại thư mục gốc và khởi tạo tài khoản quản trị cùng khóa mã hóa sinh trắc học:

```powershell
Copy-Item .env.example .env

# Tạo tài khoản Admin đầu tiên (nhập mật khẩu ẩn, lưu hash scrypt vào SQLite)
.\.venv\Scripts\python.exe -m backend.app.setup_security

# Sinh khóa AES-256-GCM 64 ký tự hex (FACE_DATA_KEY) để mã hóa ảnh & embedding
.\.venv\Scripts\python.exe -m backend.app.setup_security --face-key
```

> Lưu `FACE_DATA_KEY` tách biệt với thư mục sao lưu. Không thay đổi khóa khi hệ thống đã có dữ liệu khuôn mặt và tuyệt đối không commit tệp `.env` lên Git.

Các biến môi trường chính trong [`.env.example`](.env.example):

| Variable | Example / Default | Description |
| :--- | :--- | :--- |
| `DATABASE_PATH` | `backend/data/attendance.sqlite3` | Đường dẫn SQLite (trên Production đặt `/data/attendance.sqlite3` trong volume bền vững) |
| `FACE_DATA_KEY` | `<64-hex-characters>` | Khóa mã hóa AES-256-GCM cho ảnh, embedding và backup v2 |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Origin được phép gọi API (Production tự động khóa theo `PUBLIC_HOSTNAME`) |
| `PUBLIC_HOSTNAME` | `attendix-production.up.railway.app` | Hostname Production chính xác (hoặc tự lấy từ `RAILWAY_PUBLIC_DOMAIN`) |
| `ADMIN_COOKIE_SECURE` | `0` *(local)* / `1` *(production)* | Bật cờ `Secure` cho session cookie trên HTTPS |
| `FACE_RECOGNITION_THRESHOLD` | `0.363` | Ngưỡng tương đồng cosine của mô hình SFace |
| `LIVENESS_MODE` | `enforced` | Chế độ kiểm tra Liveness: `off`, `advisory`, `enforced` |
| `REMOTE_VISION_ENABLED` | `true` | Bật/tắt tính năng camera từ xa qua WebRTC |
| `REMOTE_VISION_STUN_URLS` | `stun:stun.l.google.com:19302,...` | Danh sách máy chủ STUN cho kết nối ICE |
| `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` | *(tùy chọn)* | Key ID cho Cloudflare Realtime TURN khi kết nối khác mạng |
| `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` | *(tùy chọn)* | API Token của Cloudflare Realtime TURN (chỉ lưu ở Backend) |

### Run Project

#### Development Mode

Khởi chạy trên hai cửa sổ terminal:

```powershell
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8000)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log

# Terminal 2 — Vite Frontend (http://localhost:5173)
cd frontend
npm run dev
```

Hoặc chạy nhanh bằng một lệnh trên Windows PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-campuscheck-local.ps1
# Dừng dịch vụ an toàn từ cửa sổ PowerShell khác:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop-campuscheck-local.ps1
```

Truy cập ứng dụng tại **`http://localhost:5173`** và tài liệu OpenAPI cục bộ tại **`http://127.0.0.1:8000/docs`**.

#### Production Mode

Ở môi trường Production (Docker / Railway), bản build tĩnh `frontend/dist` được đóng gói sẵn và phục vụ cùng origin qua entrypoint bảo mật:

```bash
docker build -t attendix:local .
```

Container khởi chạy bằng lệnh `python -m backend.app.production` trên `0.0.0.0:$PORT` (mặc định `8080`) và yêu cầu gắn Persistent Volume thực tế tại `/data`.

---

## Usage

1. **Khởi tạo dữ liệu đào tạo (`Admin`):** Đăng nhập vào trang quản trị, tạo Ngành, Khóa, Môn học và Lớp sinh hoạt. Thêm sinh viên thủ công hoặc nhập hàng loạt từ tệp `.xlsx` (hỗ trợ tối đa 1.000 dòng, có bước xem trước lỗi theo từng dòng).
2. **Duyệt tài khoản & Hồ sơ khuôn mặt (`Admin` / `Student`):**
   - Sinh viên đăng ký tại `/dang-ky` và theo dõi kết quả tại `/trang-thai-dang-ky`; Admin duyệt đơn lẻ hoặc hàng loạt trong **Duyệt tài khoản**.
   - Sinh viên đã kích hoạt vào **Đăng ký khuôn mặt**, đọc và xác nhận đồng ý xử lý sinh trắc học, tải hoặc chụp 1–5 ảnh rõ mặt; Admin đối chiếu và phê duyệt trong **Duyệt khuôn mặt**.
3. **Điểm danh trực tiếp (`Admin` / `Lecturer`):**
   - Mở **Điểm danh**, chọn lớp, môn học và tạo buổi học.
   - Chọn **Camera máy tính** hoặc chuyển sang **Camera từ xa** để tạo mã QR / mã 6 chữ số kết nối điện thoại.
   - Hệ thống tự động kiểm tra chất lượng khuôn mặt, chạy MiniFASNet Anti-Spoofing và yêu cầu thử thách chủ động nếu cần trước khi đề xuất điểm danh (3 frame đạt liên tiếp).
4. **Xác nhận & Báo cáo:** Kết thúc buổi học để rà soát danh sách đề xuất, điều chỉnh thủ công nếu có trường hợp ngoại lệ, bấm **Xác nhận và lưu** và tải báo cáo CSV từ mục **Lịch sử**.

---

## API Documentation

Toàn bộ API được phục vụ dưới tiền tố `/api` (WebSocket tại `/api/remote-vision/ws` và `/ws/remote-vision`). Trên Production, các endpoint tài liệu tương tác (`/docs`, `/redoc`, `/openapi.json`) tự động bị vô hiệu hóa để giảm bề mặt tấn công.

- **Authentication:** Xác thực qua session cookie (`campuscheck_session`) với cờ `HttpOnly`, `SameSite=strict` và `Secure` (trên HTTPS). Các thao tác ghi (`POST`, `PUT`, `DELETE`) kiểm tra nghiêm ngặt Origin/Referer chống CSRF.
- **Error Handling:** Mọi lỗi trả về định dạng JSON thống nhất:

```json
{
  "error": {
    "code": "authentication_required",
    "message": "Hãy đăng nhập để tiếp tục."
  }
}
```

Các mã HTTP chuẩn gồm `401` (chưa đăng nhập), `403` (không đủ quyền hoặc sai origin), `404` (không tìm thấy), `409` (xung đột trạng thái/phiên bản), `422` (dữ liệu không hợp lệ) và `429` (vượt giới hạn tần suất).

### Key Endpoints

| Endpoint | Method | Auth / Role | Purpose |
| :--- | :---: | :--- | :--- |
| `/api/health` | `GET` | Public | Kiểm tra trạng thái máy chủ và kết nối SQLite |
| `/api/liveness/public-status` | `GET` | Public | Trạng thái cấu hình Liveness (`mode`, `pad_model_ready`) |
| `/api/remote-vision/public-status` | `GET` | Public | Kiểm tra tính năng Remote Vision có đang bật |
| `/api/auth/login`, `/api/auth/logout`, `/api/auth/session` | `POST` / `GET` | Public / Session | Đăng nhập, đăng xuất và kiểm tra phiên hiện tại |
| `/api/auth/register`, `/api/auth/registration-status` | `POST` | Public | Sinh viên tự đăng ký và tra cứu trạng thái phê duyệt |
| `/api/dashboard/overview` | `GET` | Admin / Lecturer | Thống kê KPI, biểu đồ cột xu hướng chuyên cần, phân bố & hoạt động gần đây |
| `/api/classes`, `/api/students`, `/api/students/import/*` | `GET` / `POST` / `PUT` / `DELETE` | Admin / Scoped Lecturer | Quản lý lớp, sinh viên, xóa mềm/khôi phục và nhập Excel |
| `/api/students/{id}/face-images`, `/api/students/{id}/face-registration` | `GET` / `POST` / `DELETE` | Owner Student / Admin | Tải 1–5 ảnh sinh trắc học và xử lý trích xuất embedding |
| `/api/attendance/sessions/{id}/frames` | `POST` | Admin / Assigned Lecturer | Gửi frame JPEG nhận diện + xác minh Strict Liveness V2 |
| `/api/attendance/sessions/{id}/liveness-mode` | `PUT` | Admin / Assigned Lecturer | Chuyển chế độ Liveness (`off` / `advisory` / `enforced`) |
| `/api/attendance/sessions/{id}/liveness-challenge` | `POST` | Admin / Assigned Lecturer | Phát thử thách Active Liveness một lần phía máy chủ |
| `/api/attendance/sessions/{id}/results`, `/api/attendance/sessions/{id}/csv` | `PUT` / `GET` | Admin / Assigned Lecturer | Lưu kết quả chính thức và xuất tệp CSV |
| `/api/remote-vision/pairings*`, `/api/remote-vision/ws` | `POST` / `GET` / `WS` | Admin / Lecturer / Paired Sender | Ghép nối QR/mã 6 chữ số, phê duyệt thiết bị và signaling WebRTC |
| `/api/classes/{id}/face-recognition/test`, `/api/liveness/test-frame` | `POST` | Admin | Kiểm thử nhận diện ảnh tĩnh và Active Liveness trực tiếp (không ghi điểm danh) |

Ví dụ kiểm tra trạng thái Liveness trên môi trường đang chạy:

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

### Running Tests & Build

Cài đặt dependencies kiểm thử (`backend/requirements-test.txt`) và chạy từng nhóm test độc lập để đảm bảo cách ly SQLite fixture:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-test.txt

# Backend & AI Engine tests
.\.venv\Scripts\python.exe -m pytest backend/tests/test_hybrid_liveness.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_remote_vision.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_dashboard_analytics.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_student_deletion.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_mobile_face_upload.py -q
.\.venv\Scripts\python.exe -m unittest backend.tests.test_production -v
.\.venv\Scripts\python.exe -m unittest backend.tests.test_face_security -v
.\.venv\Scripts\python.exe -m pytest ai_engine/tests -ra

# Frontend production build & 9 Node.js Unit Test suites
cd frontend
npm run build
Get-ChildItem tests\*.mjs | ForEach-Object { node $_.FullName }
cd ..
```

### Deployment

Dự án được cấu hình sẵn để triển khai bằng [`Dockerfile`](Dockerfile) và [`railway.json`](railway.json) trên Railway:

- **Build:** Multi-stage Docker build (build React SPA bằng Node 22, cài Python 3.12 và tải xác thực SHA-256 4 mô hình ONNX).
- **Runtime:** 1 replica (`numReplicas: 1`), lệnh khởi động `python -m backend.app.production`, health check tại `GET /api/health` (timeout `180s`), bắt buộc gắn Persistent Volume tại `/data` và thiết lập các Railway Variables bảo mật (`FACE_DATA_KEY`, `DATABASE_PATH`, `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`).
- Xem chi tiết quy trình vận hành, sao lưu/phục hồi và chuyển tài khoản Railway tại [`DEPLOYMENT.md`](DEPLOYMENT.md) và [`docs/deployment/railway-migration.md`](docs/deployment/railway-migration.md).

> **Lưu ý về giới hạn kỹ thuật:** Hệ thống Anti-Spoofing 2D chạy trên CPU giúp giảm thiểu đáng kể rủi ro từ ảnh in, ảnh hiển thị trên màn hình điện thoại và video phát lại, nhưng không cam kết miễn nhiễm tuyệt đối với mặt nạ 3D cao cấp, deepfake tương tác độ phân giải cao hoặc tấn công chèn camera ảo. Chi tiết được ghi nhận đầy đủ trong [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md).

---

## Contributing

Mọi đóng góp sửa lỗi hoặc cải thiện kiến trúc đều được hoan nghênh:

1. Fork repository và tạo nhánh làm việc riêng (`git checkout -b feat/ten-tinh-nang`).
2. Giữ nguyên quy ước cấu trúc mã nguồn, không commit `.env`, tệp SQLite, khóa mã hóa hoặc ảnh khuôn mặt thật.
3. Chạy build frontend và các bộ Unit Test liên quan trước khi mở Pull Request mô tả rõ phạm vi thay đổi.

---

## License

Repository hiện chưa đính kèm tệp `LICENSE` mã nguồn mở (**All Rights Reserved** — mọi quyền được bảo lưu bởi tác giả trừ khi có thỏa thuận khác).

Các mô hình AI tiền huấn luyện được tải tự động qua `ai_engine.fetch_models` tuân theo giấy phép gốc của nhà phát hành:

- **YuNet** (`face_detection_yunet_2023mar.onnx`, OpenCV Zoo) — MIT License.
- **SFace** (`face_recognition_sface_2021dec.onnx`, OpenCV Zoo) — Apache License 2.0.
- **MiniFASNetV2 & MiniFASNetV1SE** (Minivision Silent-Face-Anti-Spoofing ONNX) — Apache License 2.0.

---

## Author

- **GitHub:** [XuanTrong010](https://github.com/XuanTrong010)
- **Repository:** [https://github.com/XuanTrong010/Attendix](https://github.com/XuanTrong010/Attendix)
- **Live Demo:** [https://attendix-production.up.railway.app/](https://attendix-production.up.railway.app/)
