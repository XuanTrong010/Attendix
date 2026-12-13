# Kiểm toán bảo mật CampusCheck

## Trạng thái triển khai mới nhất — Railway, 20/11/2026

Các bản sửa bảo mật và cập nhật 1–5 ảnh/xóa của các mục local dưới đây **đã được đưa lên Railway** bằng commit runtime `a1b835c5364b330c8a166c0080256b840480e0c3`, deployment `557e8d11-78f9-4814-9f8b-c7adffb11519` SUCCESS. Hai bộ HTTPS kiểm tra auth/account (33 mục) và photo/security (40 mục, có phần trùng) đạt; frontend mới, cookie, origin, AI health và truy cập ẩn danh được xác minh. Giữ service/volume/biến khóa cũ, không chuyển dữ liệu laptop. Số lượng trước/sau giữ 5 sinh viên, 2 lớp, 2 môn, 7 buổi. Chỉ login/logout và đọc cloud, không thử xóa/upload hồ sơ thật. Xem [DEPLOYMENT.md](DEPLOYMENT.md) để biết bằng chứng và giới hạn.

ACL Windows chỉ được áp dụng/kiểm thử trên laptop; nhánh POSIX chạy trên hosting. Chưa kiểm thử phá/xóa/restore bằng dữ liệu production, chưa đọc độc lập ciphertext backup volume. Chưa có chân dung hợp pháp/thiết bị thật để đánh giá PAD/FAR/FRR hoặc xác minh một ảnh người thật. **Kết luận vẫn là chưa đủ điều kiện dùng sinh trắc học thật trên Internet.** Những ghi chú “chưa deploy/local” dưới đây mô tả thời điểm kiểm thử trước rollout, không phải trạng thái cloud mới nhất.

## Cập nhật mới nhất — đăng ký 1–5 ảnh và Admin xóa, local

**Phạm vi:** chỉ sửa và kiểm thử tại repository; chưa push/deploy Railway. Không có migration schema mới, không xóa dữ liệu người dùng, không thay khóa/model/threshold. Backup mã hóa trước sửa ở `.local-backups/face-1to5-.../`: `source.enc` dùng AES-GCM/HKDF context `CampusCheck/face-1to5-backup/v1`, prefix CCF1 + nonce 12 byte; snapshot database theo v2 hiện hành. Khóa vẫn ở cấu hình riêng. Hash dữ liệu/`.env`/model gốc được đối soát giữ nguyên.

- **Đã hoàn thành:** 1–5 ảnh ở UI/API/engine; một ảnh vẫn qua quality gate, nút tải lên hoạt động khi consent hợp lệ. Upload/thay ảnh được kiểm tra định dạng thật/EXIF/5 MiB/25 MP và toàn bộ bộ ảnh đề xuất bằng AI trước khi lưu mã hóa. Không tự duyệt hoặc lưu vector preflight; candidate được xử lý riêng và chờ Admin đối chiếu danh tính. Với nhiều ảnh, kiểm điểm trung bình của từng ảnh với phần còn lại để tránh ảnh khác người lọt qua điểm trung bình toàn bộ; giữ các ngưỡng và centroid cũ.
- **Đã hoàn thành:** Admin tìm MSSV/họ tên/mã lớp, lọc lớp/trạng thái, xem ảnh/ngày đăng ký/nhật ký; xác nhận trước xóa từng ảnh hoặc toàn bộ. API riêng `DELETE /api/admin/students/{id}/face-images[/{image_id}]` chỉ Admin; owner vẫn được rút consent của chính mình qua API cũ. Không có API xuất embedding.
- **Đồng bộ dữ liệu:** thay/xóa một ảnh luôn xóa candidate và approval, cần xử lý/duyệt lại. Xóa toàn bộ xóa ảnh/candidate/approval, rút consent và xóa hits/đề xuất AI chưa lưu; không xóa tài khoản/lớp/kết quả chính thức. Engine không có cache gallery; snapshot hash nội bộ không serialize được đối soát trước ghi/delivery. Thiếu snapshot phải fail-closed, không có ngoại lệ test trong production.
- **Race/timeout:** gate ngắn dùng chung cho xóa/ghi/final response, không giữ trong native AI. Kiểm tra session lại trước upload commit; photo snapshot chặn ghi muộn sau xóa/thay ảnh. Timeout chỉ bỏ native validation; thread bị bỏ không chứa bước ghi. Đã thử xóa trong inference, sau khi tính xong trước response/live write, trong preflight, logout và timeout. Cơ chế gate hỗ trợ một worker/replica; đã gửi hợp lệ trước xóa thì không thể thu hồi byte mạng.
- **Thất bại/backup:** stage `.deleting` trước commit, bù rename khi rollback; startup đối soát dở dang. Lỗi dọn sau commit trả 503 `photo_cleanup_pending`, nhận diện đã thu hồi, event có MSSV/actor/thời gian/kết quả, startup thử dọn lại. Lỗi xóa tệp trước commit có event thất bại riêng sau rollback; không ghi exception/path/ảnh/vector. Nếu chính database không thể ghi, audit cũng có thể không lưu được và có thông báo log tổng quát. Restore replay cả `withdraw_delete/delete_image/replace_image`, loại toàn bộ sinh trắc học của sinh viên đó khỏi bản copy thay vì hồi sinh nguồn đã xóa. Backup hiện có không tự xóa; policy/chuyển đổi/off-volume vẫn là mục vận hành chưa hoàn tất.

### Kiểm thử của cập nhật này

| Bộ kiểm thử | Kết quả và giới hạn |
|---|---|
| Backend toàn bộ | 36 tests: **35 đạt, 1 bỏ qua** vì thiếu chân dung được phép. Auth/duyệt tài khoản, storage/EXIF/mã hóa, class/attendance, migrations trên SQLite tạm đạt. |
| Vòng đời ảnh mới | **14 tests đạt**: upload 1/3/5, từ chối 0/6, MIME/size/blur/đa mặt/không mặt/khác người; JPEG/PNG/WEBP; review riêng; Admin/owner/teacher boundaries; xóa/rollback/cleanup; bảo toàn account/class/history; race/logout/timeout; restore không hồi sinh; snapshot fail-closed. |
| Bảo mật hồi quy | **8 remediation tests + 8 audit probes đạt**; một số probe vẫn ghi nhận rủi ro PAD/legacy expiry/retention/oracle như báo cáo gốc, không có nghĩa mọi rủi ro đã đóng. Stub chỉ trong test, không thay bảo vệ production. |
| AI | **93 đạt, 1 bỏ qua**. Bao gồm đăng ký 1/2/3/5 ảnh và kiểm tra bốn ảnh nhất quán không che một ảnh khác người, dùng detector/vector tổng hợp cho quality/lifecycle tests. YuNet thật từ chối ảnh không mặt trước lưu. |
| Frontend | Production build đạt; browser API localhost thật + SQLite tạm + camera/detector/vector tổng hợp đạt consent/1-photo enabled/3-photo upload/pending/approve/search/single+full delete; desktop và mobile không tràn, ảnh có timestamp và camera được dừng. |
| Dữ liệu người thật | **NOT EVALUATED:** chưa có bộ ảnh hợp pháp để xác minh đăng ký một ảnh người thật, độ chính xác/FAR/FRR, nhiều góc/ánh sáng, PAD. Chưa thử camera Android/iPhone vật lý. Không dùng kết quả fixture giả làm nhận diện thật. |

Log và screenshot chỉ trong `.venv/qa/face-1to5-*`/`photos-ui-*`, không đóng gói công khai. Cảnh báo OpenCV target, Starlette deprecation và một số ResourceWarning SQLite của test vẫn tồn tại.

### File chính sửa trong cập nhật

- AI: `ai_engine/config.py`, `enrollment.py`, `pipeline.py`, `tests/test_enrollment.py`, README; không đổi trọng số.
- API/storage: `backend/app/routers/face_images.py`, `face_review.py`, `face_ai.py`, `attendance.py`; `services/face_images.py`, `face_ai.py`, `face_review.py`, `ai_runtime.py`, `management.py`; `schemas/face_ai.py`, `main.py`.
- An toàn đồng thời/phục hồi: `backend/app/biometric_guard.py` (mới), `response_guard.py`, `restore_backup.py`.
- Frontend: `frontend/src/components/face-images.jsx`, `student-profile.jsx`, `pages/FaceRegistration.jsx`, `styles.css`.
- Kiểm thử/tài liệu: `backend/tests/face_photo_update_tests.py` (mới), `test_face_security.py`, `security_audit_probes.py`, `security_remediation_tests.py`; `shared/ai_contract.md` v4, README và `docs/security-setup.md`.

**Kết luận vẫn giữ:** tiếp tục thử nghiệm có giám sát bằng dữ liệu giả. **Chưa đủ điều kiện đưa sinh trắc học thật lên Internet**; chưa có PAD/liveness được đánh giá, policy backup và các mục audit khác còn mở. Phần khắc phục/kiểm toán dưới đây là lịch sử đối chiếu, không phải bằng chứng triển khai cloud của bản mới.

## Cập nhật khắc phục sau kiểm toán — 20/11/2026, local

**Kết luận hiện tại:** đủ điều kiện tiếp tục kiểm thử có giám sát bằng dữ liệu giả trong mô hình một worker/replica. **Chưa đủ điều kiện dùng sinh trắc học thật trên Internet.** Các bản sửa dưới đây chưa push/deploy Railway; không suy rằng production đã được khắc phục. Database hiện có, nội dung `.env`, ảnh và trọng số AI được đối chiếu hash và giữ nguyên; không reset hoặc tự migration dữ liệu thật trong đợt này.

| Vấn đề yêu cầu | Trạng thái | Bằng chứng / phần còn lại |
|---|---|---|
| 1. Windows permissions | **Đã khắc phục local** | Sao lưu mã hóa + SDDL trước thay đổi. Áp dụng/xác minh trên hơn 7.100 đối tượng, thêm bảo vệ gốc dự án để chống sửa mã lấy khóa. Chỉ tài khoản chạy, Administrators, SYSTEM; kiểm file mới/WAL/SHM/ảnh/backup và ghi SQLite trong thư mục dữ liệu thật bằng database giả. Không khóa Admin/SYSTEM, không in khóa. |
| 2. Teacher legacy | **Đã khắc phục mã nguồn** | Mọi teacher dùng TeacherClass ở DB, bỏ quyền mặc định từ legacy flag/env. Không có phân công thì từ chối. Kiểm cả lớp nguồn/đích và lớp thực tế của sinh viên; không tin role/teacher_id/class_id tự khai. Không tự cấp thêm quyền cho tài khoản cũ. |
| 3. Backup/restore | **Đã khắc phục cơ chế mới; vận hành chưa kiểm chứng đầy đủ** | Backup v2 mã hóa toàn bộ với khóa dẫn xuất từ khóa cũ, ACL riêng, TTL đề xuất cấu hình được, prune chỉ sau Admin xác thực + ID cụ thể + hết hạn + xác thực cipher + audit. Restore rebase status/role/hash/phân công hiện hành, tăng version và bỏ mã cũ; không hồi sinh hash từ backup. Không có ledger thì quarantine, không account active, app không mở copy incomplete/quarantined. V1 vẫn khôi phục có xác nhận, ảnh mã hóa giải mã được bằng khóa gốc. **Không xóa backup hiện có; policy tổ chức, chuyển đổi V1, off-volume backup và diễn tập hosting vẫn chưa hoàn tất.** |
| 4. Revoke trong AI | **Đã khắc phục với một worker/replica** | Revalidate trước AI và trong transaction ghi; check lại session/status/role/version/lớp trước gửi. Gate ngắn dùng chung với sửa teacher/password/logout; không giữ trong native AI; gửi bị nghẽn có timeout 2 giây. Đã thử disable/gỡ lớp/đăng xuất song song với inference, request thứ hai bị busy, không danh tính/hits/proposal trái phép. |
| 5. PAD/độ chính xác | **Chưa kiểm chứng; chưa triển khai liveness** | Có protocol/harness hợp pháp, kiểm tra tách enrollment/probe và chỉ xuất số liệu tổng hợp. Thiếu ảnh người/tập tấn công có quyền nên FAR/FRR/PAD/ánh sáng/góc mặt thật **NOT EVALUATED**, metrics null. Chỉ đo CPU với ảnh tổng hợp không người; giữ xác nhận giảng viên/thủ công, không thay threshold/model. |

### Thay đổi kỹ thuật và giới hạn

- ACL helper dùng API Windows, atomic DACL giữ tài khoản chạy/Admins/SYSTEM; thư mục dữ liệu được bảo vệ trước tạo file. Root/SDDL cũ nằm trong backup riêng, không đưa lên Git. Bản sao trước sửa `source-and-data.enc` được AES-GCM/HKDF với khóa hiện có; đã tạo và xác minh thêm backup v2 của database thật bằng chế độ chỉ đọc.
- Backup v2 streaming AES-GCM + HKDF `CampusCheck/backup/v2`, ngữ cảnh xác thực gắn snapshot; nonce riêng. SQLite backup vào RAM, giới hạn mặc định 64 MiB (cấu hình giới hạn 1–256 MiB) để tránh tạm ghi SQL plaintext trong lúc tạo backup. Không đủ điều kiện thì dừng an toàn. Không có tự động prune trên hosting/laptop; TTL 30 ngày chỉ là đề xuất demo, chưa thay quyết định lưu giữ của đơn vị.
- Restore xác thực Admin hiện hành, giữ reserved SQLite lock của ledger khi đối soát để tránh thay quyền/mật khẩu đồng thời; chỉ tạo bản copy mới và không đổi DATABASE_PATH. Hash hiện hành chỉ được giữ sau đối soát tin cậy, hash cũ trong snapshot không tự dùng. Identity không đối soát được bị disabled với hash ngẫu nhiên. Phiên cũ bị version bump vô hiệu; cần đăng nhập lại. Quarantine giữ ciphertext có khả năng giải mã nhưng không cho matching/login; không xóa marker để lách quy trình.
- Snapshot read-only dùng immutable cho **bản snapshot đã checkpoint**, không áp dụng immutable cho ledger đang hoạt động; đã kiểm cả WAL/SHM để tránh đưa sidecar tạm vào manifest. Backup V1 còn nguyên, có ACL; không tự xóa/chuyển đổi bản cũ. Restore có vùng giải mã tạm riêng, không phải mã hóa toàn bộ database vận hành.
- Thu hồi và phát hành kết quả có điểm tuần tự: revoke commit trước final check thì từ chối; nếu response đã phát hành hợp lệ trước commit thì không thể thu hồi byte mạng đã gửi. Gate giới hạn hai giây tránh client chậm giữ quyền vô hạn. Native OpenCV không bị kill thread, nhưng kết quả timeout/thu hồi không đi vào ghi/response. Không bảo đảm cùng cơ chế nếu tự tăng nhiều process/replica ngoài cấu hình đã kiểm tra.
- Những mục kiểm toán khác như MFA, rate-limit/public registration oracle, image SBOM/CI, governance và xử lý legacy consent vẫn chưa được đóng chỉ bởi năm bản sửa này.

### Kết quả kiểm thử khắc phục

| Kiểm thử | Kết quả |
|---|---|
| Backend regression/production | 36 tests: **35 đạt, 1 bỏ qua** vì thiếu chân dung được phép. Bao gồm login/logout, duyệt tài khoản, upload/EXIF/mã hóa/xóa, AI no-face, trạng thái điểm danh, phân quyền và migrations trên SQLite tạm. |
| Probe kiểm toán trước/sau | Bộ 8 probe đã tái hiện lỗi trước sửa; sau sửa các probe legacy/revoke/restore đổi sang kỳ vọng fail-closed. Các probe document còn lại tiếp tục ghi nhận giới hạn PAD, legacy expiry, oracle/lockout và giữ backup chờ policy; không coi tất cả passing là hết rủi ro. |
| Hồi quy chuyên sâu mới | **8 tests đạt**: ACL/file mới/WAL/SHM/ảnh; GCM tamper kể cả sửa checksum, sai khóa; TTL chỉ xóa v2 giả có phê duyệt, giữ V1; restore legacy/khóa cũ; current security/session invalidation/quarantine; quyền hai lớp và chống giả source; disable/unassign/logout trong AI song song; tuần tự delivery/revoke và giải phóng gate khi timeout. |
| Frontend | Build + proxy/private-files test đạt. Browser dùng API thật với dữ liệu giả đạt đăng ký → duyệt hàng loạt/từ chối → đăng nhập không mã; consent/camera tổng hợp/3 preview/upload/NO_FACE/xóa/audit; mobile/desktop cùng origin. |
| AI regression + protocol | **89 đạt, 1 bỏ qua**; bao gồm protocol/định nghĩa tỷ lệ/đường dẫn/trùng dữ liệu. Không dùng số liệu unit giả làm độ chính xác thật. |
| CPU benchmark thật | 10 frame tổng hợp mỗi độ phân giải, 30 vector giả, faces=0: median/p95 640×480 **8,2/9,4 ms**, 800×600 **10,0/10,5 ms**, 1280×720 **10,4/10,8 ms**, 1920×1080 **17,7/18,4 ms**. SFace crop noise **3,15/3,80 ms**. Chỉ chi phí đường tổng hợp, không phải hiệu năng nhận diện lớp thật. |
| Dữ liệu thật | Hash `.env`, SQLite, ảnh/model trong inventory trước sửa giữ nguyên. Actual data-directory đã thử SQLite tổng hợp riêng; backup v2 thật xác thực được bằng khóa cũ. Không thay dữ liệu/secret/triển khai production. |

Artifact riêng: `D:\AI FACE\.venv\qa\security-fixes-*.log/json`, backup `D:\AI FACE\.local-backups\security-fixes-...\`. Một số cảnh báo OpenCV target/Starlette và ResourceWarning test tồn tại; không coi là kết quả accuracy hoặc che log thành “không có cảnh báo”. Không đưa thư mục QA/backup vào gói công khai.

### File đã sửa trong đợt khắc phục

- [storage_permissions.py](<D:/AI FACE/backend/app/storage_permissions.py>), `D:\AI FACE\backend\app\main.py`, `D:\AI FACE\backend\app\setup_security.py`: ACL/file mới và bootstrap bảo vệ dữ liệu.
- [accounts.py](<D:/AI FACE/backend/app/services/accounts.py>), `D:\AI FACE\backend\app\config.py`, `D:\AI FACE\backend\app\routers\auth.py`: scope mọi teacher, ngừng quyền legacy, gate các cập nhật thông tin xác thực.
- [account_guard.py](<D:/AI FACE/backend/app/account_guard.py>), [response_guard.py](<D:/AI FACE/backend/app/response_guard.py>), `D:\AI FACE\backend\app\security.py`, hai router attendance/face_ai và service attendance: revoke/transaction/delivery.
- [backup_archive.py](<D:/AI FACE/backend/app/backup_archive.py>), [backup_retention.py](<D:/AI FACE/backend/app/backup_retention.py>), [storage_backup.py](<D:/AI FACE/backend/app/storage_backup.py>), [restore_backup.py](<D:/AI FACE/backend/app/restore_backup.py>), database/production entrypoints: backup v2, TTL có xác nhận, restore và marker.
- Frontend: `D:\AI FACE\frontend\src\App.jsx`, `D:\AI FACE\frontend\src\pages\Accounts.jsx`, `D:\AI FACE\frontend\src\components\live-attendance.jsx` — bỏ UX đặc quyền legacy, nhắc giới hạn liveness.
- [security_remediation_tests.py](<D:/AI FACE/backend/tests/security_remediation_tests.py>), bộ audit probes/backend/production tests; [security_evaluate.py](<D:/AI FACE/ai_engine/security_evaluate.py>), `D:\AI FACE\ai_engine\tests\test_security_evaluation.py`, [manifest mẫu](<D:/AI FACE/shared/ai_security_protocol.example.json>), [quy trình AI](<D:/AI FACE/docs/ai-security-evaluation.md>), `.env.example`, README và tài liệu bảo mật.

**Ưu tiên tiếp:** chốt chính sách lưu/xóa/chuyển đổi backup và diễn tập restore offline; chuẩn bị dữ liệu có quyền và đánh giá PAD/FAR/FRR; xử lý các mục còn lại của audit trước vận hành thật. Không nâng hosting, không tự triển khai Railway hoặc thu hồi/đổi khóa trong lần này. Phần bên dưới là **bản kiểm toán gốc trước sửa**, được giữ để đối chiếu lịch sử; trạng thái hiện tại nằm ở mục cập nhật này.

---

**Ngày kiểm tra: 20/11/2026. Kết luận: CHƯA ĐẠT điều kiện cho sinh viên sử dụng dữ liệu sinh trắc học thật trên Internet.**

Ứng dụng có nhiều kiểm soát đúng và đã được kiểm thử, đặc biệt là phân quyền API, mã hóa ảnh/embedding và tách static files. Tuy nhiên vẫn có lỗi phân quyền theo nhánh legacy, quyền truy cập file local quá rộng, các khoảng trống về lưu giữ/khôi phục và chưa có chống giả mạo khuôn mặt được đánh giá. Nên tiếp tục demo bằng dữ liệu tổng hợp; không coi hệ thống hiện tại là dịch vụ sinh trắc học đã được chứng nhận an toàn.

## 1. Phạm vi, phương pháp và giới hạn kết luận

- Kiểm tra repository `D:\AI FACE`, schema SQLite hiện có bằng kết nối **read-only**, các module authentication/accounts/roster/attendance/face registration, frontend, Docker/Vite/Railway và hợp đồng AI.
- Đối chiếu **95 file nguồn/cấu hình không phải Markdown** với nhánh GitHub `codex/railway-production`: không khác hash Git blob sau chuẩn hóa newline. HEAD nhánh khi kiểm tra: `894a543a54fc4a4b7446f923b1aa8ebf928e8ac0`. Điều này đối chiếu nguồn nhánh, không phải chứng thực độc lập toàn bộ nội dung image đang chạy.
- Metadata cuối phiên ghi nhận deployment `0ee620fb-eaa7-4059-8dac-c335be99390f` SUCCESS từ cùng commit trên, tạo lúc 12:56 UTC. Audit không kích hoạt deployment này. Bundle công khai có các luồng account/face review mới nhưng **không trùng hash build Windows local** (`index-ETUcINoF.js` so với `index-DN8Zjn9q.js`); chưa xác định nguyên nhân khác biệt môi trường/build, không tự kết luận bị can thiệp. Đây cũng là lý do chưa chứng nhận build tái lập hoặc SBOM runtime.
- Rà soát luồng nhạy cảm thủ công, tìm các điểm thực thi/SQL/log/static/HTML nguy hiểm, chạy regression tests, probe mới, browser XSS và tra cứu dependencies trực tuyến. Không phải fuzzing toàn diện hoặc penetration test độc lập.
- Chỉ dùng SQLite tạm, tài khoản tổng hợp, ảnh màu và vector tổng hợp trong tests. AI stub được ghi rõ, không dùng làm bằng chứng độ chính xác/khả năng chống giả mạo.
- Với production chỉ đọc cấu hình/metadata và gửi GET nhẹ tới domain được phép; **không đăng nhập, phê duyệt, tải ảnh thật, thay dữ liệu, deploy, restart, đổi quyền hoặc đổi khóa** trong lần kiểm toán này.
- Không sửa mã ứng dụng. Chỉ thêm báo cáo, probe kiểm toán và các artifact QA. Các lỗi/rủi ro dưới đây **chưa được khắc phục**.

### Hiện trạng quan sát được

| Hạng mục | Bằng chứng |
|---|---|
| Database local | `quick_check=ok`, không thấy vi phạm foreign key; 18 bảng thuộc schema trước các migration review mới. Không chạy migration vào database này. |
| Schema trong mã nguồn | Thêm các bảng duyệt khuôn mặt và `account_review_events`; tests migration kiểm tra giữ trạng thái/mật khẩu/Admin. Local cần backup rồi migration trước khi dùng luồng mới. |
| Hosting | Service hiện có, volume `/data` **500 MB**, một replica, giới hạn 1 vCPU/1 GB RAM, có sleep; không có TCP proxy công khai trong metadata đã đọc. |
| HTTPS | Domain hiện tại trả **200** cho `/`, `/api/health`, `/api/auth/status`; HTTP chuyển sang HTTPS bằng 301. TLS được client xác minh, không tắt xác thực chứng chỉ. |
| Trạng thái trong phiên | Railway MCP ban đầu báo Offline/không có active deployment; sau đó HTTPS trả 200 và đọc được deployment SUCCESS mới từ cùng nhánh. Trạng thái hosting đã thay đổi giữa các lần quan sát; không chứng minh lỗi monitoring hoặc kết luận site vẫn offline. Audit chỉ đọc metadata, không deploy/restart để tạo thay đổi này. |

## 2. Danh sách phát hiện theo mức độ

Mức độ là đánh giá tác động và điều kiện khai thác trong CampusCheck, không phải điểm CVSS chính thức. Phân biệt rõ lỗi đã tái hiện, điều kiện legacy và khoảng trống sẵn sàng vận hành.

| ID | Mức | Phát hiện | Tình trạng bằng chứng |
|---|---|---|---|
| C-00 | Critical | Chưa chứng minh được lỗi Critical trong phạm vi đã kiểm tra | Không đồng nghĩa không tồn tại lỗi khác |
| H-01 | High | Nhóm Windows Users có quyền đọc/ghi `.env` và SQLite | DACL thực tế; cần quyền truy cập máy Windows, không phải truy cập HTTP |
| H-02 | High | Giảng viên legacy bỏ qua giới hạn lớp trong quản lý sinh viên | Tái hiện GET/chuyển lớp ngoài phân công; local hiện không có teacher legacy |
| H-03 | High | Chưa có PAD/liveness được đánh giá; cùng JPEG có thể tích lũy đề xuất ổn định | Code + probe logic với AI stub; chưa thử tấn công khuôn mặt thật |
| H-04 | High | Backup sinh trắc học không có hạn xóa tự động; cùng volume nhỏ, chưa chứng minh DR độc lập | Tái hiện bản sao còn ảnh mã hóa sau khi rút đồng ý; rủi ro riêng tư/khả dụng |
| M-01 | Medium | Khóa tài khoản giảng viên trong lúc inference không chặn kết quả frame đang xử lý | Tái hiện 200 trả danh tính; request sau đó bị 401 |
| M-02 | Medium | Bản restore có thể chứa trạng thái/quyền/mật khẩu tài khoản đã lỗi thời | Tái hiện trên bản sao, không kích hoạt restore |
| M-03 | Medium | Ảnh legacy không có hạn lưu vẫn xem được sau thời hạn thông thường | Tái hiện dữ liệu tổng hợp 400 ngày tuổi |
| M-04 | Medium | Có thể gây khóa tạm tài khoản bằng đăng nhập sai; rate counters dùng RAM | Tái hiện mật khẩu đúng vẫn 429 sau 8 lần sai |
| M-05 | Medium | Đăng ký trả 409 tạo oracle tồn tại MSSV/email | Tái hiện với MSSV tổng hợp; đây là đánh đổi của UX báo trùng |
| M-06 | Medium | Thiếu MFA/step-up cho Admin và audit truy cập ảnh | Khoảng trống kiểm soát đặc quyền, không phải bypass đã chứng minh |
| M-07 | Medium | Python/container chưa khóa build đầy đủ; chưa có SBOM/scan image cloud và test gate bắt buộc | Kiểm tra Docker/requirements/cấu hình source |
| L-01 | Low | Container chưa khai báo user không đặc quyền | Hardening; không có bằng chứng container escape/RCE |

### H-01 — Quyền file local quá rộng

**Vị trí:** `D:\AI FACE\.env`, `D:\AI FACE\backend\data\attendance.sqlite3`. [Thiết lập khóa](<D:/AI FACE/backend/app/setup_security.py:62>) và [bảo vệ thư mục backup](<D:/AI FACE/backend/app/storage_backup.py:13>).

DACL của cả hai file có Allow kế thừa cho `BUILTIN\Users` (SID `S-1-5-32-545`): `Write, ReadAndExecute, Synchronize`, không có entry Deny. `.env` có cấu hình khóa; SQLite chứa dữ liệu tài khoản/PII. Người dùng Windows khác thuộc nhóm này có thể được phép đọc/ghi, làm mất tác dụng bảo vệ của khóa nếu họ đọc được cả khóa và ciphertext. Chưa đăng nhập bằng một tài khoản Windows thứ hai để thử truy cập; bằng chứng ở đây là DACL thực tế. Không suy rộng rằng Railway Variables có cùng lỗi.

**Khắc phục:** sao lưu DACL và dữ liệu trước; giới hạn chính xác `.env`, thư mục dữ liệu/ảnh và các file liên quan cho SID chủ sở hữu cùng SYSTEM, giữ quyền quản trị cần thiết. Kiểm tra cả file mới tạo và thư mục cha. Không sửa ACL toàn ổ D:, không thay khóa để xử lý lỗi quyền file. Các thư mục backup mới có helper bảo vệ riêng không tự bảo vệ `.env`/database hiện tại.

### H-02 — Ngoại lệ giảng viên legacy vượt phạm vi lớp

**Vị trí:** [restricted_teacher/require_teacher_classes](<D:/AI FACE/backend/app/services/accounts.py:213>), [roster routes](<D:/AI FACE/backend/app/routers/management.py:46>).

Khi `legacy_roster=True`, teacher không bị áp dụng `TeacherClass` trong danh sách/chi tiết sinh viên, enrollments và chuyển lớp. Probe tạo teacher legacy không có bất kỳ phân công nào nhưng GET hồ sơ/lớp trả 200, chuyển sinh viên giữa hai lớp thành công. API ảnh vẫn trả 403; không chứng minh teacher đọc được ảnh/embedding. Ngoại lệ này khác với attendance scope vốn còn kiểm tra mã lớp cấu hình.

**Điều kiện:** database local quan sát có **0 teacher legacy**. Chưa đọc database production nên chưa xác định số tài khoản có cờ này trên cloud. `migrate_legacy_accounts` vẫn có thể tạo teacher legacy từ cấu hình cũ; đây là lỗi trong nhánh tương thích cần loại bỏ trước mở rộng sử dụng.

**Khắc phục:** mọi teacher phải đi qua cùng kiểm tra phạm vi lớp. Migration có backup để chuyển phân công legacy sang `TeacherClass` theo dữ liệu đã đối soát; không có phân công thì từ chối. Không chuyển teacher thành admin, không tự cấp toàn bộ lớp và không xóa tài khoản cũ.

### H-03 — Chống giả mạo và đánh giá nhận diện chưa đủ

**Vị trí:** [FaceEngine](<D:/AI FACE/ai_engine/pipeline.py:60>), [đăng ký AI](<D:/AI FACE/ai_engine/enrollment.py:32>), [reserve/apply frame](<D:/AI FACE/backend/app/services/attendance.py:230>), [camera client](<D:/AI FACE/frontend/src/hooks/live-camera.js:120>).

YuNet/SFace phát hiện/căn chỉnh/trích xuất/so khớp; các kiểm tra độ nét, ánh sáng, nhất quán không phải PAD. Backend nhận JPEG từ client, không chứng minh JPEG đến từ camera sống. Probe gửi cùng byte JPEG với frame_id tăng dần và thời điểm hợp lệ; với AI stub trả matched, frame thứ ba tạo đề xuất present. Không có bản ghi điểm danh chính thức trước xác nhận của giảng viên. Việc chặn frame_id cũ, yêu cầu ba lần nhận diện và phê duyệt embedding là các lớp giảm rủi ro, không thay thế chống trình ảnh/video.

**Giới hạn:** chưa dùng ảnh thật, chưa chứng minh ảnh giấy/video đánh lừa model thực tế, chưa đo FAR/FRR/precision/recall hoặc hiệu quả chống deepfake. Ngưỡng hiện có không được thay đổi. NIST là tham chiếu kỹ thuật về rủi ro/PAD, không phải chứng nhận hoặc quy định pháp lý tự áp dụng cho điểm danh. [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html).

**Khắc phục:** trước sử dụng sinh trắc học thật, đánh giá bằng tập dữ liệu được phép, tách đăng ký/đánh giá và thử các kiểu trình ảnh/video có kiểm soát. Thiết kế PAD/liveness cùng quy trình camera được giám sát; vẫn giữ giảng viên xác nhận và lựa chọn thủ công. Thêm hash/nonce hoặc đổi frame_id đơn thuần không giải quyết được giả mạo khuôn mặt.

### H-04 — Lưu giữ backup và khả năng phục hồi chưa hoàn chỉnh

**Vị trí:** [create_snapshot](<D:/AI FACE/backend/app/storage_backup.py:61>), [startup production](<D:/AI FACE/backend/app/production.py:31>), [retention worker](<D:/AI FACE/backend/app/services/face_retention.py:10>).

Mỗi startup có database tạo snapshot mới; code cố ý không xóa snapshot. Rút đồng ý xóa ảnh/embedding trong kho hoạt động nhưng không xóa ciphertext đã nằm trong backup. Probe xác nhận ảnh mã hóa vẫn ở snapshot sau khi API xóa hoàn tất. Chưa có hạn lưu backup được đơn vị sử dụng phê duyệt hoặc cơ chế hết hạn tự động. Backup không nằm trong public/static và ảnh trong backup vẫn mã hóa: **không phát hiện API đọc backup công khai**.

Snapshot nằm trên cùng volume 500 MB. Chúng không phải bản phục hồi độc lập khi mất volume. Khi thiếu chỗ, startup từ chối để giữ dữ liệu, đồng thời làm ứng dụng không khởi động được. Chưa kiểm chứng quota/khả năng phục vụ một lớp với ảnh thực tế, lịch backup định kỳ, provider backup, RPO/RTO hay restore từ mất toàn bộ hosting. Không chạy thử làm đầy disk hoặc xóa volume. Trial cũng không phải lưu trữ dài hạn: Railway công bố xóa volume Trial sau 30 ngày tính từ khi credit hết hạn. [Railway Free Trial](https://docs.railway.com/pricing/free-trial).

**Khắc phục:** thống nhất lịch lưu/xóa backup và legal hold nếu có; bổ sung pruning có bảo vệ, quota/cảnh báo dung lượng, backup nhất quán định kỳ và bản sao mã hóa độc lập với volume. Giữ khóa và ledger rút đồng ý an toàn, tách khỏi dữ liệu backup. Diễn tập phục hồi và xác định nguồn lực hosting được chủ dự án phê duyệt; không tự nâng gói hoặc xóa backup thật để sửa nhanh.

### M-01 — Chưa tái xác thực quyền sau inference frame

**Vị trí:** [record_inference/frames](<D:/AI FACE/backend/app/routers/attendance.py:83>), [apply_frame](<D:/AI FACE/backend/app/services/attendance.py:248>).

Session được đối chiếu database lúc vào request. Sau inference, luồng kiểm tra session/lớp dùng actor đã chụp từ đầu, không đối chiếu lại trạng thái/role/credentials_version của tài khoản. Probe khóa một teacher tổng hợp ngay trong stub inference; response vẫn 200 có student_id, request `/auth/session` tiếp theo mới 401. Đây là cửa sổ của request đang xử lý, không phải teacher bị khóa có thể tiếp tục đăng nhập vô hạn.

**Khắc phục:** kiểm tra tài khoản sống ở transaction reserve/apply và trước trả danh tính; tái kiểm tra role, status, credentials_version và phân công. Khi quyền bị thu hồi không ghi hits/proposal hoặc trả danh tính. Bổ sung regression test kỳ vọng fail-closed sau bản sửa.

### M-02 — Restore chưa đối soát trạng thái bảo mật tài khoản

**Vị trí:** [restore_snapshot](<D:/AI FACE/backend/app/restore_backup.py:73>).

Restore có xác minh checksum/SQLite, chặn path/symlink, giới hạn tuổi backup sinh trắc học và replay ledger rút đồng ý. Tuy nhiên chưa replay khóa tài khoản, đổi mật khẩu/role hoặc phân công teacher sau thời điểm snapshot. Probe tạo snapshot rồi khóa/đổi mật khẩu tài khoản tổng hợp; bản copy restore vẫn ACTIVE và giữ hash cũ. Bản gốc vẫn disabled và không bị thay thế. Lỗi chỉ thành ảnh hưởng vận hành nếu quản trị viên kích hoạt bản copy mà không đối soát; CLI hiện không tự đổi DATABASE_PATH, là một rào chắn hữu ích.

**Khắc phục:** đánh dấu bản restore chưa sẵn sàng kích hoạt; đối soát identity/account status, hash/version, role/phân công với ledger hiện tại hoặc nguồn trường tin cậy. Không cho mật khẩu/quyền đã thu hồi sống lại. Kiểm thử cả account và biometric withdrawals trong diễn tập phục hồi, bao gồm trường hợp database hiện tại không còn.

### M-03 — Ảnh legacy chưa có hạn lưu vẫn truy cập được

**Vị trí:** [migration legacy](<D:/AI FACE/backend/app/migrations.py:42>), [purge_expired](<D:/AI FACE/backend/app/services/face_retention.py:10>), [require_face_owner](<D:/AI FACE/backend/app/face_access.py:28>).

Migration giữ hồ sơ cũ pending_review với consent/expiry NULL để không tự duyệt hoặc xóa dữ liệu. Retention chỉ dọn hàng có photo_expires_at đến hạn; access guard cũng chỉ dọn theo trường này. Probe mô phỏng ảnh legacy 400 ngày, chạy migration/retention: ảnh vẫn tồn tại và API xem của admin trả 200. Không chứng minh nhận diện sử dụng embedding legacy; candidate matching đã fail-closed nếu chưa có approval/consent phù hợp.

**Khắc phục:** sau backup, lập danh sách legacy để đối soát và cách ly quyền xem/xử lý khi chưa có căn cứ đồng ý; đặt lịch giải quyết và thời hạn được phê duyệt. Không tự gán consent hoặc xóa hàng loạt ảnh cũ chỉ để đạt kiểm thử.

### M-04 — Rate limiting có thể gây khóa tạm cho người hợp lệ

**Vị trí:** [AdminSecurity.limit/login](<D:/AI FACE/backend/app/security.py:74>), [status limiter](<D:/AI FACE/backend/app/services/accounts.py:102>).

Có giới hạn thực sự: 60 login/phút toàn instance, 8 theo tài khoản và các cap cho upload/import/AI. Nhưng tám lần sai vào tài khoản tổng hợp làm lần mật khẩu đúng tiếp theo bị 429; counter nằm trong RAM, không phân biệt nguồn ở các cap này và mất khi process thay đổi. Không thực hiện brute force hoặc stress production. Đây là rủi ro khả dụng/độ bền limiter, không phải bằng chứng tìm được mật khẩu. OWASP lưu ý tránh thiết kế lockout thành công cụ DoS. [OWASP Authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html).

**Khắc phục:** giới hạn công bằng kết hợp tài khoản/nguồn đáng tin cậy, backoff và kiểm soát bot có đánh giá; bảo vệ IP proxy đúng tại edge, không tin header tùy ý. Lưu trạng thái cần thiết qua restart trong phạm vi single instance, cảnh báo tấn công và thiết kế cơ chế hỗ trợ người hợp lệ.

### M-05 — Oracle đăng ký tồn tại

**Vị trí:** [register](<D:/AI FACE/backend/app/services/accounts.py:55>).

Anonymous có thể phân biệt đăng ký mới 202 với MSSV/email đã có 409 mà không chứng minh sở hữu mã/email. Probe dùng dữ liệu tổng hợp xác nhận chênh lệch. Không có họ tên/ảnh/embedding trả về từ oracle này, và status/lý do từ chối vẫn cần mật khẩu. Đây là đánh đổi do yêu cầu UX báo trùng MSSV, cần quyết định rõ trước public.

**Khắc phục:** dùng phản hồi tiếp nhận chung cho public và cho chủ sở hữu email kiểm tra trạng thái bằng mật khẩu; nếu bắt buộc báo trùng, chỉ hiển thị chi tiết sau xác minh quyền sở hữu hoặc qua Admin. Không tự kích hoạt tài khoản chỉ vì MSSV trùng.

### M-06 — Bảo vệ đặc quyền và audit đọc ảnh chưa đủ

**Vị trí:** [password login/session](<D:/AI FACE/backend/app/security.py:101>), [thời hạn phiên](<D:/AI FACE/backend/app/security.py:21>), [API ảnh](<D:/AI FACE/backend/app/routers/face_images.py:145>).

Admin có thể truy cập mọi hồ sơ bằng phiên password-only, thời hạn tuyệt đối 8 giờ; chưa có MFA, idle timeout/re-auth cho thao tác đặc biệt hoặc sự kiện audit đọc ảnh. Nhật ký duyệt tài khoản/khuôn mặt và sửa điểm danh là các điểm tốt nhưng không bao phủ việc xem ảnh. Không chứng minh bypass password/cookie trong kiểm thử. Các event cùng database cũng không phải log chống sửa bởi người có quyền ghi database.

**Khắc phục:** ưu tiên MFA/step-up cho Admin, idle timeout phù hợp máy giảng đường, re-auth cho thay đổi tài khoản/xử lý sinh trắc học nhạy cảm; audit tối thiểu ai xem hồ sơ nào/thời điểm/kết quả, không ghi ảnh/vector/token. Có chính sách truy cập/lưu giữ và bảo vệ tính toàn vẹn audit. [OWASP MFA](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html).

### M-07 — Build/runtime dependencies chưa được kiểm chứng đầy đủ

**Vị trí:** [Dockerfile](<D:/AI FACE/Dockerfile:1>), [backend requirements](<D:/AI FACE/backend/requirements.txt:1>), [AI requirements](<D:/AI FACE/ai_engine/requirements.txt:1>) và Railway source `checkSuites=false`.

Frontend có lockfile và npm ci. Python dùng khoảng phiên bản; base image dùng tag không khóa digest. Build Docker chạy build frontend nhưng không chạy backend/AI tests; chưa thấy CI bắt buộc trước auto-deploy trong nhánh nguồn đã xem. Local là Python 3.14/Windows, image khai báo Python 3.12/Linux, nên không thể suy rằng tập package local chính là tập package cloud. Không có SBOM hay kết quả scan hệ điều hành/native libraries của image đang chạy. Chưa phát hiện CVE trong các tập package đã quét; phát hiện này là khoảng trống kiểm soát release, không phải khẳng định có CVE cloud.

**Khắc phục:** tạo lock/hash dependencies cho đúng nền Linux/Python deployment, pin base image digest có lịch cập nhật, sinh SBOM và scan image, kiểm soát nguồn model (download hiện đã kiểm SHA-256/size). Bắt buộc tests/security checks trước cập nhật nhánh deploy; tiếp tục review quyền GitHub/Railway. Không chạy audit fix hoặc nâng dependency không kiểm thử.

### L-01 — Container chạy với user mặc định

Dockerfile không có USER, kế thừa user mặc định của base image. Chưa xác minh effective UID trong container production nên không tuyên bố đã kiểm tra runtime uid. Dù có giới hạn CPU/RAM/replica, nên tạo user riêng ít quyền, model/source chỉ đọc và quyền ghi chỉ cho dữ liệu cần thiết. Điều chỉnh ownership volume phải có backup và thử trên volume tạm; không chown dữ liệu thật trong audit. Không có bằng chứng RCE hoặc thoát container.

## 3. Ma trận kiểm soát đã kiểm tra

| Nội dung | Kết quả và giới hạn |
|---|---|
| 1. Xác thực/phiên | scrypt salt riêng, N=2^17/r=8/p=1; token ngẫu nhiên và chỉ lưu digest ở RAM; logout/đổi password/status/role/version được tests kiểm tra. Còn M-01/M-04/M-06. Tham số scrypt phù hợp một cấu hình khuyến nghị của [OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). |
| 2. Phân quyền vai trò | Admin/teacher/student kiểm tra ở backend; teacher mới có phạm vi lớp, student không sửa kết quả; H-02 là ngoại lệ cần sửa. |
| 3. IDOR | Tests chặn student xem/sửa/process hồ sơ khác, truy cập audit/quyết định và raw ảnh của teacher. Chưa tìm thấy đường lộ embedding ra response. |
| 4. Duyệt tài khoản | Admin-only, xác minh độc lập bắt buộc khi approve, student_id unique, transaction duyệt hàng loạt, audit, duplicate/state guards; không tự ACTIVE tài khoản cũ; endpoint code cũ 410. |
| 5. Duyệt embedding | 3–5 ảnh/consent; candidate khác snapshot đã duyệt; kiểm revision và cảnh báo trùng; chỉ approval còn hạn/đúng lớp/model/tài khoản hoạt động dùng matching. Cảnh báo trùng tối đa 2.000 approval/20 cảnh báo, không bảo đảm phát hiện mọi trùng ở quy mô lớn. |
| 6. Mã hóa | AES-256-GCM, nonce ngẫu nhiên 12 byte, AAD theo student/file hoặc student/model; tamper/wrong-context/wrong-key tests. Chỉ ảnh/embedding được mã hóa, **không phải toàn bộ SQLite**; PII và metadata vẫn là dữ liệu SQLite thông thường. |
| 7. Secrets | Có FACE_DATA_KEY qua môi trường/.env, fail-closed khi thiếu/sai khóa, không tạo lại trong production; không phát hiện giá trị secret local đã cấu hình trong 98 file release và 229 file log/JSON QA đã quét. H-01 vẫn tồn tại. Không đọc giá trị Railway Variables. |
| 8. API/static/log/backup | HTTPS chưa đăng nhập bị 401 trên session/registration/face APIs; `.env`, `.git/config`, source backend, SQLite, backup, OpenAPI, source map thử nghiệm trả 404. API no-store; source không log ảnh/vector/password/token. Backup còn H-04/M-02; không chứng minh mọi log/provider backup đều sạch. |
| 9. Upload | Kiểm decode JPEG/PNG/WEBP thật, 5 MiB/25 MP, chỉ ảnh tĩnh, tái mã hóa bỏ EXIF/metadata, tên UUID, không nhận arbitrary filesystem path. Probe thêm SVG/PDF/executable giả và polyglot trailing script; không thực thi/giữ payload. Chưa fuzz codec hoặc tải đồng thời tại mức tài nguyên tối đa. |
| 10. SQLi/XSS/CSRF/CORS | SQLAlchemy bind params và search autoescape; probe SQLi không đổi truy vấn thành toàn bộ dữ liệu; CSV có phòng công thức phổ biến. React browser test hiển thị payload HTML như text, không chạy onerror; không thấy dangerouslySetInnerHTML/storage token. Origin lạ/null/cross-site bị tests chặn; cookie Strict, production CORS exact origin. Không coi thiếu CSRF token riêng là bypass khi Origin/SameSite đang hiệu lực. |
| 11. Giới hạn request | Có cap JSON/multipart/frame, semaphore upload và lock AI; rate limits có hiệu lực; M-04 và chưa benchmark DoS/OOM vẫn cần xử lý. |
| 12. Giả mạo/điểm danh hộ | H-03; chưa đánh giá thực tế. Giảng viên phải xác nhận, Pending không tự Absent, unique session/student và revision bảo vệ kết quả. |
| 13. HTTPS/proxy | Live GET thấy TLS hợp lệ, HTTP 301, HSTS, CSP, X-Frame-Options DENY, nosniff, camera self. Production exact TrustedHost/CORS; local production tests kiểm cookie Secure/HttpOnly/SameSite và host lạ. Không công khai Vite theo cấu hình hiện tại. |
| 14. SQLite/durability | Production có persistent volume, 1 worker/replica, lock/snapshot/quick_check trước migration; local startup chưa tự tạo snapshot như production, cần backup trước migration. Còn H-04/M-02, chưa diễn tập mất toàn bộ hosting. |
| 15. Build/source exposure | Multi-stage build chỉ serve dist; ảnh/database/.env bị exclude. 95 source/config khớp nhánh nguồn; zip cũ được track có 103 entries, không thấy .env/database/raster/key files trong danh mục đã kiểm tra. Không tìm thấy đường nhạy cảm ở tên file trong 1 commit local đã có; không phải scan toàn bộ lịch sử GitHub hoặc binary image. |
| 16. Dependencies | npm audit lockfile toàn bộ: 0 cảnh báo; OSV 29 package runtime local: 0 advisory trả về. Còn M-07 và giới hạn nêu dưới. |
| 17. Consent/lưu/xóa | Có mục đích, quyền truy cập, opt-out thủ công, consent actor/time/version, expiry ảnh/candidate 30 ngày/approval 180 ngày và rút đồng ý xóa kho hoạt động. H-04/M-03; chưa có xác nhận chính sách backup, người chịu trách nhiệm, xử lý sự cố và căn cứ sử dụng của đơn vị triển khai. Không đưa kết luận tuân thủ pháp luật. |

## 4. Kết quả kiểm thử thực tế

| Lệnh/phương pháp | Kết quả |
|---|---|
| `.\.venv\Scripts\python.exe -B -m unittest discover -s backend/tests` | 36 tests: **35 đạt, 1 bỏ qua** do thiếu ảnh chân dung được phép. |
| `.\.venv\Scripts\python.exe -B -m backend.tests.security_audit_probes` | **8/8 hoàn thành**; 7 probe `test_document_*` xác nhận các rủi ro đã mô tả, 1 probe kiểm tra guard SQL/CSRF/upload/AES. Passing các reproducer không đồng nghĩa hệ thống an toàn. |
| `.\.venv\Scripts\python.exe -B -m pytest ai_engine/tests -q -o addopts= --tb=short` | **84 đạt, 1 bỏ qua**; không có số đo độ chính xác/PAD trên sinh viên thật. |
| `npm run build` tại frontend | Đạt. |
| Browser XSS với API/local DB thật, dữ liệu tổng hợp | Payload img/onerror được render thành văn bản, không tạo img và không thực thi script. Test một payload đại diện, không phải bằng chứng không có mọi XSS. |
| `npm audit --package-lock-only --ignore-scripts --json` | 0 advisory cho lockfile, gồm dev dependencies; không chạy audit fix hoặc sửa lockfile. |
| OSV querybatch cho dependency closure runtime local | 29 tên/phiên bản package, 0 advisory. Chỉ gửi metadata package công khai. [API OSV](https://google.github.io/osv.dev/post-v1-querybatch/). |
| HTTPS read-only | Root/health/auth-status 200; 5 endpoint bảo vệ thử nghiệm 401; 7 private paths 404; origin lạ không được ACAO; HTTP chuyển HTTPS; header bảo vệ hiện diện. Không đăng nhập hoặc fuzz production. |
| Integrity/secret scan | Local SQLite quick_check OK, foreign_key_check 0; 95 file source/config khớp nhánh; 0 known local secret matches trong tập đã quét. |

Probe tái hiện được lưu tại [security_audit_probes.py](<D:/AI FACE/backend/tests/security_audit_probes.py>). Tên `document_*` ghi nhận hành vi chưa an toàn hiện tại; sau khi sửa, cần đổi sang kỳ vọng fail-closed và chạy lại, không dùng các assertion này làm tiêu chí an toàn.

Artifact QA nằm trong `D:\AI FACE\.venv\qa\security-audit-20261120\`: probes.log, backend.log, ai.log, frontend-build.log, xss.log, npm-all.json, python-osv.json, https-boundary.json, git-path-audit.json, windows-acl.json và các inventory đã giới hạn nội dung. Không đưa cả thư mục QA/backup vào file nộp công khai; trong đó có hash/inventory nội bộ dù không chứa khóa/ảnh thật. Report này không chứa mật khẩu, token, khóa, vector hoặc ảnh sinh viên.

## 5. Những phần chưa kiểm chứng được

- Độ chính xác/false match/Unknown theo giới, ánh sáng, góc mặt; PAD ảnh giấy/màn hình/video/deepfake; camera Android/iPhone thật và consent của người đi ngang. **NOT EVALUATED**.
- Khả năng chịu tải/DoS, OOM với ảnh gần giới hạn, disk-full, race/fault injection đầy đủ, hiệu năng hàng trăm sinh viên. Không chủ động làm hỏng hosting để thử.
- SBOM/package/native libraries/OS CVE và effective UID của image cloud; branch protection/CI bắt buộc, quyền cộng tác viên và MFA tài khoản GitHub/Railway. Không đọc secret values để xác minh.
- Audit toàn bộ lịch sử GitHub, tất cả file log/backup cũ, ACL từng backup, provider backups và thử khôi phục ngoài volume. Quét tên file/secret đã biết không phát hiện được mọi secret chưa biết.
- Trạng thái từng tài khoản/consent/retention trong database production, vì không đọc database/ảnh thật hoặc đăng nhập production. Không suy từ fixtures sang dữ liệu thật.
- Cơ chế escrow/khôi phục khóa khi mất máy, key rotation/versioning, xử lý token dịch vụ cũ đã từng bị lộ ngoài repository; chưa xác minh chúng đã được thu hồi. Không tự thu hồi hoặc thay khóa.
- Chính sách của nhà trường, căn cứ sử dụng sinh trắc học, thời hạn backup, kênh xử lý quyền riêng tư/sự cố và yêu cầu với người chưa đủ tuổi nếu áp dụng. Cần đơn vị chịu trách nhiệm phê duyệt, không chỉ checkbox trong phần mềm.

## 6. Đề xuất bản sửa theo thứ tự ưu tiên

1. **P0 — Giữ phạm vi demo, bảo vệ dữ liệu trước:** backup an toàn và kiểm kê khóa/DACL; sửa H-01 tại đúng file/thư mục; đối soát teacher legacy và sửa H-02. Chỉ thay migration/quyền sau khi có bản sao và thử khôi phục trên dữ liệu tổng hợp. Không reset SQLite hoặc tự tạo khóa mới.
2. **P0 — Giới hạn sử dụng sinh trắc học:** chưa nhận ảnh sinh viên thật công khai trước khi có quy trình xác minh/đồng ý, đánh giá H-03 và cơ chế thủ công được chấp nhận. Không sửa threshold chỉ để test pass.
3. **P1 — Khép vòng đời dữ liệu:** chính sách retention/backup được phê duyệt; quota/cảnh báo/backup độc lập, kế hoạch legacy và restore đối soát cả tài khoản lẫn withdrawals (H-04, M-02, M-03). Chưa được xóa backup thật hoặc mua hosting tự động.
4. **P1 — Sửa frame authorization:** revalidate actor sau inference, không trả danh tính/ghi đề xuất khi teacher đã bị khóa; thêm test race kỳ vọng từ chối (M-01).
5. **P1 — Bảo vệ đặc quyền/public auth:** MFA/step-up/audit truy cập cho Admin; rate limiting chống khóa người khác, xử lý oracle đăng ký với UX phù hợp (M-04 đến M-06).
6. **P2 — Bảo đảm release/vận hành:** khóa dependencies/image, SBOM/scan, CI bắt buộc, user container tối thiểu, kiểm thử tải/DR và đối chiếu trạng thái hosting bằng cả metadata lẫn HTTP thực tế (M-07, L-01).

**Tiêu chí xem xét lại:** các High đã sửa hoặc có kiểm soát thay thế được đơn vị triển khai chấp thuận; có kiểm thử fail-closed cho quyền và restore; chính sách dữ liệu/backup và nguồn lực vận hành rõ ràng; đánh giá nhận diện/PAD bằng dữ liệu hợp pháp có kết quả thật; có giám sát, diễn tập phục hồi và kiểm toán lại trên đúng image triển khai. Đến khi đạt các điều kiện đó, khuyến nghị **không cho sinh viên dùng sinh trắc học thật qua Internet**.
