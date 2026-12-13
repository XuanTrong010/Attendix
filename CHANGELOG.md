# Changelog — Attendix (trước đây là CampusCheck)

## [2.8.0] — 2026-12-08 (Attendix — Obsidian Analytics Dashboard Redesign)
- **Nâng cấp toàn diện trang Tổng quan (Dashboard) theo phong cách Premium Dark AI SaaS Obsidian với 100% dữ liệu thực và phân quyền nghiêm ngặt Admin / Giảng viên:**
  - **Backend Read-Only Analytics API (`backend/app/routers/dashboard.py`):** Giữ nguyên 100% các trường phản hồi cũ của `GET /api/dashboard` để bảo đảm tương thích ngược, đồng thời bổ sung tham số `range=7d|30d|6m` theo múi giờ cấu hình (`Asia/Ho_Chi_Minh`) và 5 nhóm dữ liệu thực phân quyền chặt chẽ theo `allowed_classes(actor)`:
    - `trend`: Chuỗi thời gian có thứ tự (`7 ngày`, `30 ngày`, `6 tháng`), tách biệt rạch ròi ngày không có buổi (`rate: null`) với ngày có tỷ lệ `0,0%`, kèm chỉ số `average_rate` từ các bản ghi `AttendanceRecord` đã xác nhận chính thức (không bao giờ tính đề xuất AI chưa xác nhận).
    - `distribution`: Phân bố 4 trạng thái chính thức (`present`, `late`, `absent`, `excused`), tổng lượt và tỷ lệ chuyên cần.
    - `today_sessions`: Các buổi học trong ngày theo lịch địa phương kèm trạng thái (`saved`, `running`, `paused`, `review`, `ready`) và tiến độ xác nhận chính thức.
    - `class_analytics`: Xếp hạng chuyên cần theo lớp giảm dần trong phạm vi khoảng thời gian chọn, đánh dấu cảnh báo `needs_attention` khi `< 75%`.
    - `recent_activities`: 5–6 hoạt động mới nhất thực tế từ hệ thống (hoàn thành phiên, chỉnh sửa điểm danh, sinh viên mới, xóa/khôi phục sinh viên, yêu cầu vào lớp, và sự kiện duyệt khuôn mặt chỉ dành riêng cho Admin — tuyệt đối không rò rỉ sang Giảng viên hay lộ dữ liệu sinh trắc học).
  - **Frontend Modular Obsidian Analytics (`frontend/src/pages/Dashboard.jsx`, `frontend/src/components/dashboard/*`, `frontend/src/utils/dashboard-analytics.js`, `frontend/src/styles/pages.css`):**
    - Xây dựng bộ 7 component nhẹ không phụ thuộc thư viện nặng (`AttendanceTrendCard`, `AttendanceDistributionCard`, `TodaySessionsCard`, `ClassAttendanceCard`, `RecentActivityCard`, `DashboardAnalyticsGrid`, `DashboardEmptyState`, `DashboardLoadingSkeleton`) dùng SVG thuần cho Area Chart Indigo `#818CF8` và Donut Chart 4 màu ngữ nghĩa (`#4ADE80`, `#FBBF24`, `#F87171`, `#38BDF8`), giúp chunk `Dashboard` chỉ `6,80 kB` gzip.
    - Bố cục chuẩn 2 hàng dưới 5 thẻ KPI: Hàng 1 `60% / 40%` (`Xu hướng chuyên cần` + `Tình hình điểm danh`), Hàng 2 `3 cột bằng nhau` (`Phiên điểm danh hôm nay`, `Chuyên cần theo lớp` kèm `Xem thêm`/`Thu gọn`, `Hoạt động gần đây`), giữ dữ liệu mượt không nhấp nháy khi chuyển bộ lọc `7 ngày` / `30 ngày` / `6 tháng`, bổ sung nút `Làm mới`.
    - Responsive chuẩn Desktop (`1440×900`), Tablet (`768×1024`), Mobile (`390×844`) với `0px` tràn ngang và hỗ trợ `prefers-reduced-motion`.
  - **Kiểm thử tự động & trực quan (`frontend/tests/dashboard-analytics.mjs`, `backend/tests/test_dashboard_analytics.py`):** Đạt PASS 100% 7/7 bộ test Node, 20/20 test backend pytest (bao gồm RBAC Admin/Giảng viên/Sinh viên, ngày trống vs `0%`, loại trừ đề xuất AI chưa lưu) và kiểm thử trình duyệt đa màn hình `0` lỗi console.

## [2.7.0] — 2026-12-07 (Attendix — Unrestricted Role-Based Student Deletion, Bulk Delete & Trash/Restore)
- **Xóa hồ sơ sinh viên không bị ràng buộc nghiệp vụ theo phân quyền Admin & Giảng viên:**
  - **Database Additive Migration (`models.py`, `migrations.py`):** Bổ sung 4 cột mềm trên bảng `students` (`is_deleted`, `deleted_at`, `deleted_by`, `deleted_scope`) và bảng nhật ký kiểm toán `student_deletion_events` mà vẫn bật đầy đủ `PRAGMA foreign_keys = ON` và không ảnh hưởng dữ liệu lịch sử.
  - **Gỡ bỏ toàn bộ 7 ràng buộc `409` khi xóa sinh viên (`services/management.py`, `routers/management.py`):** Cho phép Admin và Giảng viên xóa trực tiếp ngay cả khi sinh viên đã có hồ sơ khuôn mặt, embeddings, tài khoản, liên kết lớp học, lịch sử điểm danh hay đang ở trong buổi điểm danh đang mở — không cần xóa thủ công dữ liệu liên quan, không cần phê duyệt và không bắt buộc nhập lý do.
  - **Phân quyền & Cô lập sinh viên đa lớp:** Admin quản lý/xóa/khôi phục toàn hệ thống; Giảng viên xóa/khôi phục sinh viên thuộc lớp mình phụ trách (chặn `403` ngoài phạm vi và chặn hoàn toàn vai trò Sinh viên). Với sinh viên thuộc nhiều lớp, thao tác của giảng viên chỉ gỡ sinh viên khỏi lớp phụ trách, bảo toàn lớp khác và hồ sơ khuôn mặt dùng chung.
  - **Xóa hàng loạt, Thùng rác & Khôi phục, Xóa riêng hồ sơ khuôn mặt:** Bổ sung `POST /api/students/bulk-delete` (kiểm tra quyền từng sinh viên & báo cáo rõ kết quả một phần), `GET /api/students/trash`, `POST /api/students/{id}/restore` (không bao giờ tự kích hoạt lại sinh trắc học đã rút/xóa vĩnh viễn), `DELETE /api/students/{id}/face-profile`, và `GET /api/students/deletion-audit`.
  - **Đồng bộ thời gian thực (`face_ai.py`, `attendance.py`, `dashboard.py`, `face_review.py`):** Gỡ sinh viên đã xóa khỏi danh sách hoạt động, sĩ số lớp, Dashboard, hàng đợi duyệt khuôn mặt, `candidate_rows` AI nhận diện và phiên điểm danh đang mở (tăng `generation` vô hiệu hóa frame đang bay), đồng thời giữ nguyên 100% `AttendanceRecord` & mẫu số thống kê của các phiên lịch sử đã lưu.
  - **Giao diện Obsidian (`Students.jsx`, `student-profile.jsx`, `class-roster.jsx`, `pages.css`):** Bổ sung nút Xóa trực tiếp trên từng dòng/hồ sơ/lớp, thanh xóa hàng loạt màu Danger `#391F26`/`#F87171`, tab `Hồ sơ đã xóa` kèm nút `Khôi phục` 1 chạm, tối ưu Desktop và Mobile (`390×844`, `0px` tràn ngang).

## [2.6.2] — 2026-12-07 (Attendix — Mobile Face Registration Upload Fix for iPhone & Android)
- **Khắc phục triệt để lỗi `"Không thể kết nối với máy chủ. Hãy thử lại."` khi tải ảnh đăng ký khuôn mặt trên điện thoại (đặc biệt iPhone/Safari):**
  - **Tối ưu ảnh cục bộ trên thiết bị (`frontend/src/utils/face-upload.js`, `face-images.jsx`):** Đọc `arrayBuffer` vào bộ nhớ ngay khi chọn ảnh để tránh lỗi `TypeError: Load failed` do iOS Safari thu hồi handle tệp Photos/Camera; kiểm tra magic bytes thực tế (JPEG/PNG/WEBP/HEIC); tự động chuyển đổi HEIC/HEIF sang JPEG ngay trên trình duyệt khi Safari hỗ trợ (hoặc báo rõ hướng dẫn nếu trình duyệt không giải mã được HEIC); chuẩn hóa EXIF orientation và giảm kích thước tỷ lệ cạnh dài `<= 1600px` JPEG `0.90` (fallback `0.85`), loại bỏ metadata thừa mà không cắt xén khuôn mặt và không gửi ảnh ra dịch vụ bên thứ ba.
  - **Upload `XMLHttpRequest` có tiến trình thực đo & thông báo lỗi chính xác (`frontend/src/api.js`, `face-images.jsx`, `pages.css`):** Tự để trình duyệt sinh `multipart/form-data` boundary, hỗ trợ `withCredentials`, timeout `65s`, hiển thị các giai đoạn thực (`Đang tối ưu ảnh…` → `Đang tải lên X%…` → `AI đang kiểm tra khuôn mặt…`), giữ nguyên ảnh đã chọn khi lỗi có thể khôi phục kèm nút `Thử lại tải lên`, phân tách rõ lỗi mất mạng / hết phiên `401` / vượt `5 MiB` `413` / sai định dạng `415` / lỗi AI `422` / máy chủ bận `429/502/503` / quá thời gian `504`.
  - **Gia cố Backend (`backend/app/services/face_images.py`, `routers/face_images.py`, `errors.py`, `main.py`):** Downscale an toàn cạnh dài `<= 1600px` với EXIF transpose chịu lỗi, trả lỗi `415` cụ thể cho chữ ký HEIC/HEIF, nâng `PHOTO_VALIDATION_TIMEOUT_SECONDS` lên `45s`, bắt `MemoryError` và thêm fallback JSON exception handler tránh trả plain-text 500.
  - **Kiểm thử tự động mới (`frontend/tests/face-upload.mjs`, `backend/tests/test_mobile_face_upload.py`):** Xác minh magic bytes, HEIC, EXIF orientation, ảnh 12 MP `4032×3024` và giữ PASS 100% 14/14 `face_photo_update_tests` cùng kiểm thử mobile E2E `390×844`.

## [2.6.1] — 2026-12-05 (Attendix — Remote Vision V2 Above-Camera Selector & Production Activation)
- **Khắc phục hiển thị & kích hoạt có kiểm soát Remote Vision V2 trên Production:**
  - **Camera Source Selector ngay phía trên khung camera (`CameraSourceSelector.jsx`, `live-attendance.jsx`, `BottomControlDock.jsx`, `pages.css`):** Đặt bộ chọn `Camera máy tính` | `Camera từ xa` nổi bật ngay phía trên `SmartCameraWorkspace` trên cả Desktop và Mobile, kèm bảng ghép nối QR Code / mã 6 chữ số / đếm ngược / thẻ phê duyệt thiết bị / trạng thái kết nối / ngắt kết nối ngay tại chỗ (tự thu gọn còn thanh 1 dòng khi video đang truyền để ưu tiên 70%+ diện tích cho khung camera AI). Khi `REMOTE_VISION_ENABLED=false`, hiển thị trạng thái chưa kích hoạt trung thực thay vì ẩn hoàn toàn hoặc hiện nút giả.
  - **Kích hoạt an toàn `REMOTE_VISION_ENABLED=true` mặc định (`backend/app/config.py`, `.env.example`):** Sau khi vượt qua toàn bộ kiểm thử bảo mật, RBAC, WSS signaling, thu hồi phiên và truyền video WebRTC 2-tab thực tế (`21 FPS · RTT 0ms`), bật mặc định Remote Vision cho kết nối trực tiếp cùng Wi-Fi (STUN), hỗ trợ sẵn Cloudflare Realtime TURN miễn phí `1.000 GB/tháng` qua biến môi trường Railway và giữ `REMOTE_VISION_ENABLED=false` làm kill-switch tức thì.

## [2.6.0] — 2026-12-05 (Attendix — Remote Vision V2: Secure Wireless Camera Streaming)
- **Triển khai đầy đủ tính năng Attendix Remote Vision V2 (mặc định an toàn `REMOTE_VISION_ENABLED=false` trên production cho đến khi cấu hình hạ tầng TURN và kiểm thử thiết bị thực tế):**
  - **Backend Signaling, Pairing & Security (`backend/app/models.py`, `services/remote_vision.py`, `services/remote_vision_hub.py`, `routers/remote_vision.py`, `schemas/remote_vision.py`, `production.py`):**
    - Bổ sung 2 bảng additive-only (`remote_vision_pairings`, `remote_vision_audit_events`), giữ nguyên 100% schema và dữ liệu hiện hữu.
    - Máy trạng thái ghép nối 11 trạng thái, QR token đặt trong `#fragment` và mã 6 chữ số dùng một lần (lưu băm SHA-256, chống replay, khóa 15 phút sau 5 lần nhập sai).
    - Kênh WebSocket signaling bảo mật tại `/api/remote-vision/ws` (kèm alias `/ws/remote-vision`) sử dụng cookie phiên `campuscheck_session` (`path=/api; HttpOnly; SameSite=Strict`) + memory-only credential, kiểm tra `Origin` chống CSWSH, giới hạn gói `64KB`, heartbeat `15s`, hỗ trợ **Cloudflare Realtime TURN** (gói miễn phí `1.000 GB/tháng` qua `generate-ice-servers` + lọc `ICE_URL_RE` + fallback STUN an toàn) lẫn ephemeral `coturn` HMAC-SHA1 (RFC 5766) và thu hồi tức thì khi kết thúc buổi điểm danh.
    - Mở rộng CSP `connect-src 'self' wss:` và bổ sung dependency `websockets>=14,<17`.
  - **Frontend Camera Source Abstraction & Mobile Sender (`RemoteCameraSender.jsx`, `RemoteVisionPanel.jsx`, `use-remote-vision.js`, `utils/remote-vision.js`, `live-camera.js`, `BottomControlDock.jsx`, `SmartCameraWorkspace.jsx`, `live-attendance.jsx`):**
    - Trang gửi camera độc lập theo theme Obsidian tại `/remote-camera/join` (không cần đăng nhập, không lộ danh sách sinh viên, xóa `#token=` khỏi thanh địa chỉ ngay khi đọc, bắt buộc tick đồng ý trước khi gọi `getUserMedia({ video, audio: false })`, hỗ trợ đổi camera mượt qua `RTCRtpSender.replaceTrack()`, Screen Wake Lock tùy chọn và cảnh báo chuyển nền).
    - Tích hợp bộ chọn nguồn camera (`Camera thiết bị` | `Camera từ xa`), hộp thoại QR Code (`qrcode`), thẻ phê duyệt thiết bị thời gian thực, đo thông số WebRTC thật qua `getStats()`, bảo vệ khung hình đứng (`frozen-frame guard`) trước khi đẩy frame vào pipeline điểm danh AI hiện có.
    - Ẩn sạch toàn bộ điều khiển Remote Vision khi `REMOTE_VISION_ENABLED=false`.
  - **Kiểm thử & Tài liệu (`backend/tests/test_remote_vision.py`, `frontend/tests/remote-vision.mjs`, `docs/remote-vision/*`):**
    - Bổ sung kiểm thử tự động backend (RBAC, replay/expiry/lockout, ephemeral TURN, WS CSWSH/routing/revocation/audit non-leakage) và frontend, cùng kiểm thử trình duyệt E2E 2-tab xác nhận luồng ghép nối → phê duyệt thời gian thực → cổng đồng ý bật camera → ngắt kết nối.

## [2.5.0] — 2026-12-04 (Attendix — Obsidian Mobile-First & Tablet Optimization)
- **Tối ưu trải nghiệm Mobile-First & Tablet cho toàn bộ Attendix và AI Command Center:**
  - **Mobile App Shell & Role-Aware Bottom Navigation (`MobileBottomNav.jsx`, `Header.jsx`, `navigation.js`):** Bổ sung logo Attendix gọn trên header di động, thanh điều hướng cố định dưới cùng phân quyền theo vai trò (Admin: `Tổng quan`, `Điểm danh`, `Sinh viên`, `Tài khoản`, `Thêm`; Giảng viên: `Tổng quan`, `Điểm danh`, `Lớp học`, `Lịch sử`, `Thêm`; Sinh viên: `Lớp học`, `Khuôn mặt`, `Thêm`), vùng chạm `>=44px`, hỗ trợ `viewport-fit=cover` và `safe-area-inset-*`.
  - **Expandable Student Roster Bottom Sheet (`RosterBottomSheet.jsx`):** Bảng danh sách sinh viên dạng Bottom Sheet hỗ trợ 2 mức mở rộng (nửa/toàn màn hình) không phụ thuộc thao tác kéo, giữ nguyên luồng camera và phiên điểm danh.
  - **Portrait & Landscape + Mobile Focus Mode:** Chế độ ngang (Landscape `844×390`) tự động đặt Camera và Roster song song mà không tải lại trang hay khởi động lại camera; Focus Mode trên di động ẩn cả Header lẫn Bottom Navigation.
  - **Vòng đời Camera di động & Đổi camera (`live-camera.js`):** Bổ sung xử lý `NotReadableError` (camera đang bị ứng dụng khác dùng), fallback `OverconstrainedError`, chuyển camera theo `deviceId`/`facingMode`, và tự tắt camera an toàn khi chuyển ứng dụng sang nền (`visibilitychange`).
  - **Optional Haptic Feedback (`haptics.js`) & Mobile Tables/Forms:** Phản hồi rung nhẹ `30ms` qua Vibration API khi có sự kiện điểm danh thành công mới (có công tắc bật/tắt lưu `localStorage`, bỏ qua an toàn nếu không hỗ trợ); chuẩn hóa `min-width` bảng dữ liệu di động chống vỡ cột và giữ `font-size: 16px` tránh tự zoom iOS.
  - **Kiểm thử tự động mới (`frontend/tests/mobile-ux.mjs`):** Kiểm thử phân quyền Bottom Navigation và Haptic Feedback; đạt `0px` tràn ngang trên 10/10 mốc viewport (`320px`–`1440px`) và bảo toàn 100% Desktop Command Center.

## [2.4.0] — 2026-12-04 (Attendix — Obsidian AI Command Center)
- **Nâng cấp trang Điểm danh trực tiếp thành Obsidian AI Command Center:**
  - **Compact Session Header & Isolated `SessionTimer` (`CommandSessionHeader.jsx`):** Thanh thông tin phiên gọn `52px` hiển thị môn học, lớp, trạng thái phiên, đồng hồ `HH:MM:SS` cô lập (không gây re-render camera/roster mỗi giây), chuyển lớp/buổi, Kiểm thử frame (Admin) và nút Focus Mode.
  - **Live Progress Bar (`LiveProgressBar.jsx`):** Thay KPI card cồng kềnh bằng thanh tiến độ trực quan đồng bộ với dữ liệu điểm danh thực tế (`X/N sinh viên — P%`, xử lý an toàn sĩ số `0`).
  - **Smart Camera Workspace & Smart Bounding Box (`SmartCameraWorkspace.jsx`):** Bố cục Desktop `71.1%` camera / `27.7%` danh sách (`#090D14`), khung nhận diện 4 góc (corner-bracket) với 4 trạng thái thực tế (Confirmed, Recorded/Pending Confirm, Recognized Tracking, Unknown), chống chồng nhãn đa khuôn mặt, HUD tối giản chỉ hiển thị khi camera bật (`LIVE`, tên camera thật, số khuôn mặt, độ trễ đo thực tế) và banner Success Feedback gọn tự biến mất sau `5s`.
  - **Live Student Roster (`LiveRosterSidebar.jsx`):** Danh sách sinh viên cuộn độc lập bên phải kèm tìm kiếm không dấu tiếng Việt và 3 tab lọc phân đoạn (`Tất cả`, `Đã điểm danh`, `Chưa điểm danh`) không làm thay đổi tổng tiến độ.
  - **Bottom Control Dock (`BottomControlDock.jsx`):** Tập trung toàn bộ điều khiển thực tế (Bắt đầu/Tiếp tục/Tạm dừng/Đổi camera, Cấu hình, popover Âm thanh Modern Success Chime mở hướng lên trên, Focus Mode, Toàn màn hình, Xác nhận thủ công / Kết thúc phiên có hộp thoại xác nhận).
  - **Focus Mode & Fullscreen Mode (`AppLayout.jsx`, `live-attendance.jsx`):** Mở rộng tối đa không gian điểm danh mà không tải lại trang hay khởi động lại camera; Fullscreen hỗ trợ cả Browser Fullscreen API gốc và CSS viewport fallback kèm ngăn kéo `Danh sách` trượt ngang và thoát bằng `Esc`.
  - **Kiểm thử tự động mới (`frontend/tests/command-center.mjs`):** Kiểm thử đơn vị cho tiến độ, bộ lọc danh sách, đồng hồ phiên, phân loại 4 trạng thái Smart Bounding Box và chống chồng nhãn đa khuôn mặt.

## [2.3.0] — 2026-12-04 (Attendix Obsidian Premium Dark Theme)
- **Thiết kế lại toàn bộ giao diện theo theme Obsidian (Premium Dark AI SaaS):**
  - Áp dụng bảng màu Graphite Black + Indigo Accent (`#101114` nền chính, `#151619` Sidebar/Header `56px`, `#1C1E23` Card/Surface, `#24262C` Elevated Surface, `#272930` Hover, `#090D14` khung camera, `#818CF8` Primary với chữ `#101114` đạt `6.79:1` WCAG AA+).
  - Triệt tiêu hoàn toàn hiện tượng lóe trắng (white flash) qua `<html data-theme="obsidian">`, `color-scheme: dark`, `theme-color="#101114"` và nền tối inline trong `frontend/index.html`.
  - Đồng bộ toàn bộ hệ thành phần tái sử dụng (`tokens.css`, `components.css`, `layout.css`, `pages.css`, `styles.css`, canvas overlay `live-attendance.jsx`): Compact Dark DataTable, form controls nền lõm, Switch/Slider, Audio Controls popover `#24262C`, Dialog backdrop và semantic status badges tối.
  - Đạt `0px` tràn ngang trên cả 8 mốc màn hình (`320px`–`1920px`), `0` lỗi console và giữ nguyên 100% thương hiệu Attendix, bố cục Live Attendance 70/30, Modern Success Chime, phân quyền RBAC, API, CSDL và pipeline AI.
  - Bổ sung bộ tài liệu Obsidian tại `docs/ui/obsidian-design-system.md`, `docs/ui/obsidian-implementation-report.md`, `docs/ui/obsidian-acceptance.md` và `docs/deployment/obsidian-release.md`.

## [2.2.0] — 2026-12-04 (Attendix Official Rebranding & Modern Success Chime)
- **Đổi thương hiệu chính thức sang Attendix (`Attendix – AI Attendance System`):**
  - Tạo cấu hình thương hiệu tập trung (`frontend/src/config/brand.js`), logo SVG nhận diện khuôn mặt + dấu tick màu Indigo `#6366F1` (`BrandLogo.jsx`, `frontend/public/favicon.svg`, `frontend/public/attendix-logo.svg`).
  - Cập nhật đồng nhất giao diện đăng nhập, Sidebar, Header/Breadcrumb, màn hình tải/lỗi phiên, `<title>` động theo từng trang (`Đăng nhập | Attendix`, `Tổng quan | Attendix`, `Điểm danh trực tiếp | Attendix`, …), Open Graph metadata và tài liệu người dùng (ghi rõ tiền thân là CampusCheck).
  - Bảo toàn 100% các mã định danh kỹ thuật nội bộ (`campuscheck_session`, `localStorage` keys, env vars, Railway service/domain, DB schema, API routes, AI pipeline).
- **Modern Success Chime & Audio Controls (`frontend/src/utils/attendance-sound.js`, `live-attendance.jsx`):**
  - Bổ sung âm thanh xác nhận hai nốt Web Audio API (`880 Hz` 100ms → `1318 Hz` 190ms, delay 105ms, attack 6ms, exponential decay, mặc định 90% bật), chống phát trùng theo phiên/sinh viên, gom xung burst và popover điều khiển bật/tắt, âm lượng 0–100%, nghe thử lưu trong `localStorage`.
- **Live Attendance 70/30 & Ẩn badge API/AI khi hoạt động bình thường (`2.1`):**
  - Mở rộng khung camera 16:9 bên trái (70%) kết hợp bảng danh sách sinh viên 2 nhóm **Đã điểm danh / Chưa điểm danh** cuộn độc lập bên phải (30%), ẩn nhãn `API hoạt động` / `AI sẵn sàng` khi khỏe nhưng vẫn giữ polling và cảnh báo lỗi.

## [2.0.0-rc.1] — 2026-12-03 (UI/UX Redesign — Phases 01–05)

### Thiết kế & Giao diện (Phases 00–03)
- **Design System tập trung (`frontend/src/styles/tokens.css`, `components.css`, `src/components/ui/*`):** Chuẩn hóa phong cách Modern EdTech SaaS (`#2563EB` Primary, `#122039` Sidebar, `#F4F7FB` Background, `#16A34A` Success, `#F59E0B` Warning, `#DC2626` Danger, font tự host `@fontsource/be-vietnam-pro` hỗ trợ đầy đủ tiếng Việt).
- **Application Shell & Xác thực (`frontend/src/components/layout/*`, `admin-area.jsx`):** Sidebar thu gọn được kèm mobile drawer, Header kèm breadcrumb, chỉ báo trạng thái API/AI và `UserMenu`, màn hình Đăng nhập/Đăng ký chia đôi hiện đại có bật/tắt hiển thị mật khẩu.
- **Toàn bộ 13 nhóm trang chức năng:** Nâng cấp nhất quán Dashboard, Điểm danh trực tiếp, Kiểm thử frame, Quản lý sinh viên (hồ sơ, nhập Excel, chuyển lớp, ảnh khuôn mặt), Quản lý lớp & danh mục đào tạo, Lịch sử điểm danh, Duyệt khuôn mặt, Quản lý tài khoản, Duyệt đăng ký, Yêu cầu vào lớp và Cổng Sinh viên — bảo toàn 100% business logic, API, auth và pipeline AI.

### Tối ưu Responsive, Accessibility & Hiệu năng (Phase 04)
- **Route-level Code Splitting (`React.lazy` + `Suspense`):** Giảm entry JS production từ `432.68 kB` (`127.90 kB` gzip) xuống `318.42 kB` (`99.92 kB` gzip) (`-26.4%` raw / `-21.9%` gzip) với `21` chunks và fallback skeleton.
- **Responsive toàn dải (`320px`–`1920px`):** Đạt `0px` tràn ngang trên cả 8 mốc màn hình; khắc phục kéo giãn chiều cao card trên các trang ít nội dung (`align-content: start`).
- **Accessibility (WCAG 2.2 AA):** Nâng độ tương phản chữ phụ trên nền `#F4F7FB` lên `7.08:1` (`#475569`), hoàn thiện điều hướng bàn phím/focus cho `UserMenu`, bổ sung `aria-live="polite"` cho vùng nhận diện camera.
- **Camera & Dọn mã nguồn:** Cô lập re-render bằng `React.memo` (`CameraPreview`, `RecentRecognitions`, `Sidebar`), bổ sung guard `srcObject` và dọn tường minh `srcObject = null`, xóa 2 tệp prototype chết (`demo.js`, `attendance-table.jsx`) và ~125 dòng CSS legacy (`-5.8%` CSS).

### Kiểm thử & Sẵn sàng Production (Phase 05)
- Hoàn thiện hồi quy đầy đủ (Auth, Admin, Giảng viên RBAC, Sinh viên, Live Attendance, FrameTest), rà soát bảo mật/quyền riêng tư, kiểm tra đồng bộ `package-lock.json` & `scripts.prepare_release` (`151` tệp sạch, `0` lỗ hổng `npm audit`), và bổ sung bộ tài liệu vận hành/rollback tại `docs/ui/` và `docs/deployment/`.

---

## [1.x] — 2026-11-18 → 2026-11-20 (Production hiện hành trên Railway)
- Triển khai Railway ban đầu (`af5e923b`), luồng sinh viên tự đăng ký khuôn mặt & Admin duyệt (`5ed27874`), duyệt tài khoản không cần mã kích hoạt (`ec275700`), và bản cập nhật bảo mật + đăng ký 1–5 ảnh / Admin xóa (`557e8d11`, commit `a1b835c5`). Xem chi tiết tại `DEPLOYMENT.md` và `SECURITY_AUDIT.md`.
