<div align="center">

<img src="frontend/public/attendix-logo.svg" alt="Attendix Logo" width="64" height="64" />

# Attendix — AI Attendance System

**Smart Recognition. Smart Attendance.**  
A production-ready, CPU-native facial recognition and anti-spoofing attendance platform designed for university classrooms, featuring wireless smartphone camera streaming via WebRTC and end-to-end encrypted biometric storage.

[Live Production Demo](https://attendix-production.up.railway.app/) · [Architecture](docs/architecture.md) · [Security Audit](SECURITY_AUDIT.md) · [Deployment Guide](DEPLOYMENT.md) · [Changelog](CHANGELOG.md)

<br />

![Version](https://img.shields.io/badge/version-3.0.1-142C49?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.135%2B-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV_DNN-CPU_ONNX-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![WebRTC](https://img.shields.io/badge/Remote_Vision-WebRTC_%2B_WSS-315D8D?style=flat-square)
![SQLite](https://img.shields.io/badge/SQLite-Encrypted_Biometrics-003B57?style=flat-square&logo=sqlite&logoColor=white)
![License](https://img.shields.io/badge/License-All_Rights_Reserved-475569?style=flat-square)

</div>

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [Tech Stack](#tech-stack)
- [Live Demo & Interface Overview](#live-demo--interface-overview)
- [System Architecture](#system-architecture)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation & Setup](#installation--setup)
- [Usage Guide](#usage-guide)
- [Configuration](#configuration)
- [API Documentation](#api-documentation)
- [Testing & Verification](#testing--verification)
- [Deployment & Security](#deployment--security)
- [Contributing](#contributing)
- [License](#license)
- [Author & Contact](#author--contact)

---

## Project Overview

**Attendix** *(formerly CampusCheck)* is a full-stack academic attendance management system built to bridge real-time computer vision with university teaching workflows. Unlike cloud-dependent SaaS demos, Attendix runs its entire facial detection, 128-D embedding recognition, and neural Presentation Attack Detection (PAD) pipeline **natively on CPU** inside a single container—eliminating external paid AI APIs and GPU hosting costs while keeping peak memory footprint under ~150 MB.

Designed with strict biometric governance and human-in-the-loop accountability, lecturers always retain final review and confirmation authority over every attendance session before records are persisted.

---

## Key Features

### AI Recognition & Strict Liveness V2 (Anti-Spoofing)
- **CPU-Native Face Pipeline:** Combines **YuNet** (`face_detection_yunet_2023mar.onnx`) for face + 5-point landmark detection with **SFace** (`face_recognition_sface_2021dec.onnx`) 128-D L2-normalized cosine matching (threshold `0.363`) and 3-frame stability confirmation.
- **Neural Passive Anti-Spoofing (MiniFASNet Ensemble):** Runs **MiniFASNetV2** (scale `2.7x`) and **MiniFASNetV1SE** (scale `4.0x`) ONNX models via OpenCV DNN alongside frequency-domain moiré, chrominance variance, specular glare, and inter-frame freeze analysis.
- **Fail-Closed Backend Enforcement:** Defaults to `LIVENESS_MODE=enforced` with a 7-state server-side state machine (`UNVERIFIED`, `CHECKING`, `CHALLENGE_REQUIRED`, `LIVE_VERIFIED`, `SUSPECTED_SPOOF`, `INCONCLUSIVE`, `EXPIRED`), `12s` verification TTL, duplicate-frame digest anti-replay, and multi-face IoU track isolation.
- **Server-Verified Active Challenges:** Issues random single-use challenges (`blink`, `turn_left`, `turn_right`, `nod`, `25s` TTL) bound to session, camera source, and student identity—never trusting client-declared liveness flags.
- **Recognition & Liveness Diagnostic Lab (`/diem-danh/kiem-thu`):** Dedicated Admin testing center with two separate modes (Static Photo Recognition + Passive PAD and Live Camera Active Liveness) that never writes production attendance records.

### Remote Vision V2 (Wireless Camera Streaming)
- **Device Pairing via QR Code or 6-Digit Code:** Turn any Android phone, iPhone, tablet, or secondary laptop into a wireless classroom camera without installing a native app.
- **Secure WebRTC & WebSocket Signaling:** Uses single-use expiring pairing tokens (`5 min` TTL), explicit lecturer device approval, authenticated `wss://` signaling, STUN + optional Cloudflare Realtime TURN / coturn relay, front/rear camera switching, and automatic revocation when sessions end.
- **Seamless AI Integration:** Feeds remote `MediaStream` frames directly into the existing recognition and Strict Liveness V2 pipeline.

### Academic Operations, Analytics & Governance
- **Role-Based Access Control (RBAC):** Strict backend enforcement for `Admin`, `Lecturer` (scoped strictly to database-assigned classes), and `Student` roles using `scrypt` password hashes and `HttpOnly` / `Secure` / `SameSite=strict` session cookies.
- **Self-Service Student Onboarding & Biometric Consent:** Students register accounts for Admin review/approval (single or batch up to 50) and submit 1–5 face photos with explicit biometric consent, full withdrawal/deletion rights, and Admin face-approval workflows.
- **Encrypted Biometric Storage & Backups:** Face photos and 128-D embeddings are encrypted at rest with **AES-256-GCM** (`FACE_DATA_KEY`); production startup creates HKDF-derived encrypted backup snapshots (`backup.enc` + SHA-256 `manifest.json`) prior to schema migrations.
- **Analytics Dashboard & Reporting:** Interactive overview featuring KPI summaries, Vertical Bar Chart attendance trends (`7d / 30d / 6m`), attendance status distribution donut chart, today's sessions, per-class attendance breakdown, recent activity log, Excel (`.xlsx`) batch student import, soft-delete trash/restore, and UTF-8 CSV export.

### Dual Theme & Mobile-First UX
- **Academic Navy & Obsidian Dual Theme:** Ships with **Academic Navy** (Light Mode, default) and **Obsidian** (Dark Mode) plus OS `System` sync and zero-flash theme initialization (`theme-init.js`).
- **Command Center & Mobile Optimization:** Camera-first live attendance workspace (`70–75%` camera stage + real-time student roster), Focus Mode, Fullscreen Mode, Modern Success Chime audio feedback with volume controls, mobile bottom navigation, and University Portal login layout featuring Quy Nhon University branding.

---

## Tech Stack

| Layer | Technologies | Notes |
| :--- | :--- | :--- |
| **Frontend** | React 19, Vite 8, React Router 7, Tailwind CSS 4, Lucide Icons, `qrcode` | SPA served same-origin in production; zero-flash dual theme |
| **Backend** | Python 3.12+, FastAPI, Uvicorn, SQLAlchemy 2.0, WebSockets, OpenPyXL | Single-worker production server with strict host/CORS/CSRF boundary |
| **Computer Vision & PAD** | OpenCV DNN (`opencv-contrib-python-headless`), NumPy, YuNet, SFace, MiniFASNetV2, MiniFASNetV1SE | CPU-only ONNX runtime, SHA-256 verified weights (~42 MB total) |
| **Database & Crypto** | SQLite (`PRAGMA foreign_keys=ON`), `cryptography` (AES-256-GCM, HKDF), `scrypt` | Encrypted face images & embeddings; persistent volume `/data` |
| **Real-Time Media** | WebRTC (`RTCPeerConnection`), WebSocket (`wss://`), STUN / Cloudflare Realtime TURN | Peer-to-peer preferred with free-tier TURN relay support |
| **Deployment** | Docker (multi-stage Node 22 + Python 3.12), Railway | Automated SHA-256 model download at build time, `/api/health` probe |

---

## Live Demo & Interface Overview

- **Production Deployment:** [https://attendix-production.up.railway.app/](https://attendix-production.up.railway.app/)
- **Key Interfaces:**
  - **University Portal Login (`/dang-nhap`, `/dang-ky`, `/trang-thai-dang-ky`):** Institutional Quy Nhon University header lockup, Attendix brand block, student self-registration, and registration status lookup.
  - **Analytics Dashboard (`/`):** KPI cards, vertical bar chart attendance trends, attendance distribution donut, today's sessions, per-class attendance, and recent activity feed.
  - **AI Command Center (`/diem-danh`):** Large camera viewport, Camera Source Selector (Local Webcam vs. Remote Camera QR Pairing), Security Shield (Strict Liveness V2 controls & challenges), live progress bar, real-time checked-in/pending student roster, and manual review/confirmation table.
  - **Recognition & Liveness Lab (`/diem-danh/kiem-thu`):** Static image Passive PAD diagnostics and live camera Active Liveness tester (Admin-only).
  - **Remote Camera Sender (`/remote-camera/join`):** Mobile-optimized wireless camera streamer supporting QR scan, 6-digit code join, and front/rear lens switching.

> *Note: Demo credentials are intentionally omitted from the UI and public documentation for security.*

---

## System Architecture

```mermaid
flowchart LR
  subgraph Clients["Clients (Desktop & Mobile Browsers)"]
    UI["Attendix React SPA<br/>(Academic Navy / Obsidian)"]
    RC["Remote Camera Sender<br/>(Phone / Tablet)"]
  end

  subgraph Edge["Single-Container Production Runtime (Docker / Railway)"]
    API["FastAPI + Uvicorn (1 Worker)<br/>Auth · RBAC · Static SPA · Security Headers"]
    HUB["Remote Vision Hub<br/>(Authenticated WSS Signaling)"]
    LV["Strict Liveness V2 Store<br/>(7-State Machine · Anti-Replay · Active Challenges)"]
    AI["CPU AI Engine (OpenCV DNN)<br/>YuNet -> SFace 128-D -> MiniFASNetV2 + V1SE"]
  end

  subgraph Storage["Persistent Volume (/data)"]
    DB[("SQLite Database<br/>attendance.sqlite3")]
    IMG[("AES-256-GCM Face Store<br/>*.face-images/")]
    BAK[("Encrypted Snapshots<br/>backups/*/backup.enc")]
  end

  UI -- "HTTPS /api/* (Same-Origin)" --> API
  RC -- "WebRTC Video (STUN / TURN)" --> UI
  UI <-- "WSS Signaling" --> HUB
  RC <-- "WSS Signaling" --> HUB
  API --> AI
  AI --> LV
  LV -- "Fail-Closed Proof" --> API
  API --> DB
  API --> IMG
  API -. "Startup Snapshot" .-> BAK
```

---

## Project Structure

```text
.
├── ai_engine/                  # CPU-native CV & Anti-Spoofing engine
│   ├── config.py               # Model paths, thresholds, enrollment/detection config
│   ├── detector.py             # YuNet face detector + 5 facial landmarks
│   ├── recognizer.py           # SFace 128-D embedding extraction
│   ├── enrollment.py           # 1-5 photo quality & consistency verification
│   ├── liveness.py             # MiniFASNetV2/V1SE ONNX PAD, EAR blink, head pose, quality
│   ├── pipeline.py             # Thread-safe singleton FaceEngine
│   ├── fetch_models.py         # SHA-256 verified ONNX weight downloader
│   └── tests/                  # AI unit, pipeline & security evaluation tests
├── backend/                    # FastAPI application & biometric persistence
│   ├── app/
│   │   ├── main.py             # Local FastAPI entrypoint & router registration
│   │   ├── production.py       # Hardened HTTPS/WSS production entrypoint
│   │   ├── production_config.py# Fail-closed volume, key & hostname validation
│   │   ├── models.py           # SQLAlchemy ORM schema & audit tables
│   │   ├── security.py         # scrypt hashing, session store, CSRF/origin & rate limits
│   │   ├── face_crypto.py      # AES-256-GCM image & embedding encryption
│   │   ├── storage_backup.py   # Volume lock & startup encrypted snapshot creator
│   │   ├── restore_backup.py   # Verified snapshot decryption & account reconciliation
│   │   ├── routers/            # REST & WebSocket routers (attendance, remote_vision, face_ai, ...)
│   │   └── services/           # Business logic (attendance, liveness, remote_vision, management, ...)
│   ├── requirements.txt        # Backend runtime dependencies
│   └── tests/                  # Security, liveness, Remote Vision, analytics & production tests
├── frontend/                   # React 19 + Vite 8 + Tailwind CSS 4 SPA
│   ├── public/                 # Static branding assets (attendix-logo.svg, qnu-logo.png, theme-init.js)
│   ├── src/
│   │   ├── components/         # UI design system, AppLayout, AuthLayout, attendance & dashboard widgets
│   │   ├── hooks/              # Camera lifecycle, WebRTC Remote Vision, theme & remote query hooks
│   │   ├── pages/              # Dashboard, Attendance, Students, Classes, History, FrameTest, RemoteCameraSender
│   │   ├── styles/             # Semantic CSS tokens (Academic Navy & Obsidian), layout & page styles
│   │   └── utils/              # Liveness, Remote Vision, sound chime, face upload & analytics helpers
│   └── tests/                  # Node.js unit test suites (9 suites)
├── docs/                       # Architecture, UI phases, Remote Vision & deployment runbooks
├── scripts/                    # Local helper scripts & release packaging
├── Dockerfile                  # Multi-stage production container (Node 22 + Python 3.12)
├── railway.json                # Railway deploy, healthcheck & graceful drain configuration
├── .env.example                # Documented environment configuration template
└── SECURITY_AUDIT.md           # Security posture & biometric limitations
```

---

## Prerequisites

- **Python:** `3.12` – `3.14`
- **Node.js:** `>= 22.12` *(or `^20.19.0`)* with `npm`
- **Git** (for cloning and updates)
- **OS:** Windows (PowerShell scripts included), macOS, or Linux

---

## Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/XuanTrong010/Attendix.git
cd Attendix
```

### 2. Configure Environment & Python Virtual Environment

**Windows (PowerShell):**

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt -r .\ai_engine\requirements.txt
```

**macOS / Linux:**

```bash
[ -f .env ] || cp .env.example .env
python3 -m venv .venv
./.venv/bin/python -m pip install -r backend/requirements.txt -r ai_engine/requirements.txt
```

### 3. Download & Verify AI Models (SHA-256 Checked)

Downloads **YuNet**, **SFace**, **MiniFASNetV2**, and **MiniFASNetV1SE** ONNX weights from official repositories and verifies exact file size and SHA-256 checksums:

```powershell
.\.venv\Scripts\python.exe -m ai_engine.fetch_models --directory backend/data/ai-models
```

### 4. Bootstrap Admin Account & Biometric Encryption Key

```powershell
# Creates the initial admin account interactively (scrypt hash stored in SQLite)
.\.venv\Scripts\python.exe -m backend.app.setup_security

# Generates a 64-hex AES-256-GCM key for encrypted face images & embeddings
.\.venv\Scripts\python.exe -m backend.app.setup_security --face-key
```

> **Important:** Back up `FACE_DATA_KEY` securely outside the database volume. Changing or losing the key makes existing encrypted face images and embeddings unreadable.

### 5. Install Frontend Dependencies

```powershell
cd frontend
npm ci
cd ..
```

### 6. Run Locally

**Option A — Two-terminal development workflow:**

```powershell
# Terminal 1: FastAPI backend (http://127.0.0.1:8000)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log

# Terminal 2: Vite frontend (http://localhost:5173)
cd frontend
npm run dev
```

**Option B — Single-command Windows launcher:**

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-campuscheck-local.ps1
# Stop cleanly from another PowerShell window:
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop-campuscheck-local.ps1
```

Open **http://localhost:5173** in your browser. Local Swagger UI is available at **http://127.0.0.1:8000/docs** (automatically disabled in production).

---

## Usage Guide

1. **Academic Setup (Admin):** Sign in and create Majors, Cohorts, Subjects, and Classes under **Lớp sinh hoạt**, then add students individually or via `.xlsx` Excel import (`student_code`, `full_name`, `major`, `cohort`, `class_code`).
2. **Account & Biometric Approval (Admin / Student):**
   - Students register at `/dang-ky` and check status at `/trang-thai-dang-ky`. Admins approve/reject registrations under **Duyệt tài khoản**.
   - Active students enroll 1–5 face photos under **Đăng ký khuôn mặt** after providing biometric consent. Admins verify and approve face profiles under **Duyệt khuôn mặt** (approvals expire after 180 days; students can withdraw consent and delete biometric data at any time).
3. **Lecturer Assignment (Admin):** Create lecturer accounts under **Tài khoản** and assign specific classes. Lecturers can only access and take attendance for classes explicitly assigned to them in the database.
4. **Live Attendance Session (Admin / Lecturer):**
   - Open **Điểm danh**, select Class and Subject, configure late threshold and stability window, and start the session.
   - Choose **Camera máy tính** (local webcam) or **Camera từ xa** (generate QR / 6-digit code, scan on smartphone, approve device).
   - **Strict Liveness V2** (`enforced` by default) verifies real human presence via MiniFASNetV2/V1SE + temporal dynamics or Active Challenges before proposing attendance (3 stable verified frames).
   - Finish the session, review/adjust any pending or flagged rows, click **Xác nhận và lưu**, and export official results to CSV from **Lịch sử**.

---

## Configuration

All configuration is driven by environment variables (see [`.env.example`](.env.example) for the complete reference). Never commit `.env` or secret values to Git, and never prefix secrets with `VITE_`.

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_PATH` | `backend/data/attendance.sqlite3` | SQLite database file path (must be `/data/attendance.sqlite3` inside persistent volume in production) |
| `FACE_DATA_KEY` | *(required for AI)* | 64-character hex AES-256-GCM key used to encrypt face images, embeddings, and HKDF backups |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins (auto-locked to `https://<PUBLIC_HOSTNAME>` in production) |
| `PUBLIC_HOSTNAME` | *(or `RAILWAY_PUBLIC_DOMAIN`)* | Exact production hostname without scheme/port; drives TrustedHost, CORS, and WebSocket origins |
| `ADMIN_COOKIE_SECURE` | `0` (`1` in production) | Enforces HTTPS-only `Secure` session cookies |
| `FACE_RECOGNITION_THRESHOLD` | `0.363` | SFace cosine similarity matching threshold (`[-1, 1]`) |
| `ATTENDANCE_UTC_OFFSET_MINUTES` | `420` | Display timezone offset in minutes (default `420` = UTC+7) |
| `LIVENESS_ENABLED` | `true` | Master toggle for Hybrid / Strict Liveness V2 |
| `LIVENESS_MODE` | `enforced` | Liveness enforcement policy: `off`, `advisory`, or `enforced` (fail-closed) |
| `PASSIVE_LIVENESS_ENABLED` | `true` | Enables MiniFASNetV2/V1SE + signal-level Passive PAD |
| `ACTIVE_LIVENESS_ENABLED` | `true` | Enables server-verified Active Challenge-Response |
| `REMOTE_VISION_ENABLED` | `true` | Master toggle / kill switch for wireless Remote Camera V2 |
| `REMOTE_VISION_PAIRING_TTL_SECONDS` | `300` | Expiry duration (seconds) for QR / 6-digit pairing tokens |
| `REMOTE_VISION_STUN_URLS` | `stun:stun.l.google.com:19302,...` | Comma-separated STUN servers for WebRTC ICE negotiation |
| `REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID` | *(optional)* | Cloudflare Realtime TURN key ID for cross-network NAT traversal |
| `REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN` | *(optional)* | Cloudflare Realtime TURN API token (server-side secret only) |

---

## API Documentation

All backend endpoints are served under `/api` (with WebSocket signaling at `/api/remote-vision/ws` and `/ws/remote-vision`). Interactive OpenAPI/Swagger documentation is available locally at `/api/docs` or `/docs` and automatically stripped in production.

| Domain | Key Endpoints | Auth / Role |
| :--- | :--- | :--- |
| **Health & Status** | `GET /api/health`, `GET /api/liveness/public-status`, `GET /api/remote-vision/public-status`, `GET /api/health/ai` | Public (except `/health/ai`: Admin/Lecturer) |
| **Authentication** | `GET /api/auth/status`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/session`, `POST /api/auth/register`, `POST /api/auth/registration-status` | Public / Session Cookie |
| **Academic & Students** | `/api/majors`, `/api/cohorts`, `/api/subjects`, `/api/classes`, `/api/students` (CRUD, soft delete, trash, restore), `/api/students/import/preview`, `/api/students/import/confirm` | Admin / Scoped Lecturer |
| **Accounts & Reviews** | `/api/accounts/teachers`, `/api/accounts/registrations`, `/api/accounts/class-requests`, `/api/face-reviews` | Admin / Scoped Lecturer / Student |
| **Face Enrollment & AI** | `/api/students/{id}/face-images`, `/api/students/{id}/face-registration`, `POST /api/classes/{id}/face-recognition/test`, `POST /api/liveness/test-challenge`, `POST /api/liveness/test-frame` | Owner Student / Admin |
| **Live Attendance & Liveness** | `/api/attendance/sessions`, `POST /api/attendance/sessions/{id}/actions`, `POST /api/attendance/sessions/{id}/frames`, `PUT /api/attendance/sessions/{id}/liveness-mode`, `POST /api/attendance/sessions/{id}/liveness-challenge`, `POST /api/attendance/sessions/{id}/liveness-manual-verify`, `PUT /api/attendance/sessions/{id}/results`, `GET /api/attendance/sessions/{id}/csv` | Admin / Assigned Lecturer |
| **Remote Vision V2** | `POST /api/remote-vision/pairings`, `POST /api/remote-vision/pairings/join`, `POST /api/remote-vision/pairings/{id}/approve`, `POST /api/remote-vision/pairings/{id}/disconnect`, `GET /api/remote-vision/ice-config`, `WS /api/remote-vision/ws` | Admin / Assigned Lecturer / Paired Sender Credential |
| **Analytics Dashboard** | `GET /api/dashboard/overview` | Admin / Assigned Lecturer |

---

## Testing & Verification

Install test dependencies (`backend/requirements-test.txt`) and run isolated test suites:

```powershell
# Backend & AI Engine tests (run modules separately to isolate SQLite fixtures)
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-test.txt
.\.venv\Scripts\python.exe -m pytest backend/tests/test_hybrid_liveness.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_remote_vision.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_dashboard_analytics.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_student_deletion.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_mobile_face_upload.py -q
.\.venv\Scripts\python.exe -m unittest backend.tests.test_production -v
.\.venv\Scripts\python.exe -m unittest backend.tests.test_face_security -v
.\.venv\Scripts\python.exe -m pytest ai_engine/tests -ra

# Frontend production build & all 9 Node.js unit test suites
cd frontend
npm run build
Get-ChildItem tests\*.mjs | ForEach-Object { node $_.FullName }
cd ..
```

---

## Deployment & Security

- **Containerized Railway Deployment:** Built via multi-stage [`Dockerfile`](Dockerfile) and configured in [`railway.json`](railway.json) (`python -m backend.app.production`, `1 replica`, `overlapSeconds: 0`, `drainingSeconds: 65`, `/api/health` startup check). Requires a mounted persistent volume at `/data`; the server fails closed if `/data` is missing or ephemeral.
- **Security Hardening:** Production enforces HTTPS redirect, HSTS, strict CSP (`connect-src 'self' wss:`), `X-Frame-Options: DENY`, `TrustedHostMiddleware`, same-origin CSRF checks, and encrypted startup volume snapshots.
- **Biometric & Anti-Spoofing Limitations:** While MiniFASNetV2/V1SE combined with Active Challenges and anti-replay checks significantly mitigates printed photo, phone screen, and frozen video attacks, no CPU-only 2D anti-spoofing system guarantees absolute immunity against high-end 3D masks, real-time deepfakes, or virtual camera injection. See [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md) and [`docs/security-setup.md`](docs/security-setup.md) for full details.
- **Additional Documentation:**
  - [Production Deployment Log & Architecture](DEPLOYMENT.md)
  - [Railway Account Migration Runbook](docs/deployment/railway-migration.md)
  - [Remote Vision V2 Architecture & Protocol](docs/remote-vision/architecture.md)
  - [AI Contract Specification](shared/ai_contract.md)

---

## Contributing

Contributions, bug reports, and architecture suggestions are welcome:

1. Fork the repository and create a dedicated feature branch (`git checkout -b feat/your-feature`).
2. Follow existing backend/frontend conventions and avoid committing `.env`, SQLite files, model binaries, or real biometric photos.
3. Run the relevant backend `pytest` / `unittest` suites and `npm run build` + `frontend/tests/*.mjs`.
4. Open a Pull Request describing the problem, technical approach, and verification results.

---

## License

No repository-wide open-source `LICENSE` file is currently included in this project (**All Rights Reserved** by the author unless explicitly stated otherwise).

Third-party pretrained AI models downloaded by `ai_engine.fetch_models` remain under their respective upstream licenses:
- **YuNet** (`face_detection_yunet_2023mar.onnx`, OpenCV Zoo) — MIT License
- **SFace** (`face_recognition_sface_2021dec.onnx`, OpenCV Zoo) — Apache License 2.0
- **MiniFASNetV2 & MiniFASNetV1SE** (Minivision Silent-Face-Anti-Spoofing ONNX) — Apache License 2.0

---

## Author & Contact

- **Author:** [XuanTrong010](https://github.com/XuanTrong010)
- **Repository:** [https://github.com/XuanTrong010/Attendix](https://github.com/XuanTrong010/Attendix)
- **Live Demo:** [https://attendix-production.up.railway.app/](https://attendix-production.up.railway.app/)
