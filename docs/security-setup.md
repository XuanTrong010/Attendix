# Thiết lập mã hóa ảnh và embedding

## Cập nhật đăng ký 1–5 ảnh và xóa

Upload/thay ảnh yêu cầu consent theo policy hiện hành; backend kiểm tra định dạng thật/EXIF/5 MiB/25 MP, sau đó YuNet/SFace kiểm tra một khuôn mặt, độ nét, ánh sáng và nhất quán toàn bộ bộ ảnh trước khi lưu mã hóa. Vector kiểm tra không lưu; cần bấm xử lý đăng ký và Admin duyệt candidate riêng. Một ảnh vẫn qua toàn bộ quality gate, chỉ không có so sánh liên ảnh.

Admin tìm sinh viên theo MSSV/họ tên/mã lớp, lọc lớp ở **Duyệt khuôn mặt**. API Admin xóa là `DELETE /api/admin/students/{id}/face-images/{image_id}` và `DELETE /api/admin/students/{id}/face-images`. Sinh viên/teacher không được gọi chúng; owner giữ quyền rút consent qua API cũ. Xóa/thay ảnh nguồn luôn thu hồi candidate/approval, không giữ embedding có provenance không chắc chắn. Xóa toàn bộ giữ tài khoản, lớp, lịch sử điểm danh; xóa đề xuất AI chưa lưu. Engine không giữ cache gallery; snapshot được đối soát lại trước ghi/delivery dưới gate một worker. Native job đang chạy có thể tiếp tục dùng RAM/CPU nhưng không phát hành matched cũ sau xóa.

File được đổi tên `.deleting` trước commit và phục hồi khi rollback; startup đối soát thao tác dở dang. Dọn tệp sau commit thất bại trả 503 `photo_cleanup_pending`, ghi nhật ký và nhận diện vẫn bị vô hiệu hóa; cần xử lý quyền ổ đĩa rồi khởi động lại để dọn. Backup hiện có giữ nguyên, ledger xóa/thay ảnh ngăn phục hồi lại sinh trắc học; snapshot sinh trắc học quá 30 ngày hoặc thiếu ledger cần đối soát/quarantine. Chưa tự xóa backup trước khi đơn vị chốt policy.

Kiểm thử bổ sung: `python -B -m backend.tests.face_photo_update_tests` (SQLite tạm, detector/vector tổng hợp; không coi là độ chính xác người thật). Không cần migration schema, không đổi khóa hay reset dữ liệu.

## Cập nhật sau kiểm toán — 20/11/2026 (local)

- Đã bảo vệ ACL gốc dự án, `.env`, dữ liệu SQLite/WAL/SHM, kho ảnh, backups và QA riêng: tài khoản chạy + Administrators + SYSTEM. Startup bảo vệ data directory trước tạo file; file mới kế thừa ACL riêng. `protect_paths` không nhận symlink, giữ quyền quản trị và xác minh lại sau sửa. Linux dùng 0700/0600. Khóa hiện có không thay đổi.
- Mọi teacher, kể cả legacy, cần `TeacherClass` ở database. Không tự chuyển mã lớp từ `.env` thành quyền; Admin phân công qua giao diện sẵn có. Tham số compatibility legacy không còn cấp quyền.
- `create_snapshot` tạo **backup v2** gồm `backup.enc` và manifest; toàn bộ SQLite cùng kho ảnh được mã hóa GCM theo stream. Khóa riêng được HKDF từ FACE_DATA_KEY hiện có với context `CampusCheck/backup/v2`, nonce mới cho từng backup, AAD gắn tên snapshot; không ghi khóa vào backup. SQLite backup vào RAM (mặc định tối đa 64 MiB, giới hạn cấu hình 1–256 MiB), không ghi bản SQL plaintext khi tạo snapshot. Thiếu khóa/chỗ/RAM limit thì từ chối, không thay dữ liệu gốc.
- `BACKUP_RETENTION_DAYS=30` là đề xuất kỹ thuật cho demo, **chưa phải phê duyệt lưu giữ dữ liệu thật**. Không có job tự xóa. `python -m backend.app.backup_retention --volume <private-root> --days 30` chỉ lập kế hoạch. Xóa cần `--approve-delete <IDs>` cụ thể, Admin hiện hành nhập mật khẩu kín, snapshot v2 đã hết hạn, xác thực ciphertext và ghi audit. V1/unknown/symlink không tự xóa. Trong đợt này không xóa backup hiện có.
- `python -m backend.app.restore_backup --snapshot <path> [--volume <private-root>]` mặc định chỉ xác minh. `--restore` cần Admin đăng nhập lại (nhập kín), ledger hiện tại tin cậy, khóa cũ, kiểm checksum/GCM/path/SQLite và chỉ tạo thư mục mới. Giữ dừng dịch vụ trong lúc đối soát/chuyển bản phục hồi; không chép đè SQLite đang chạy. CLI có volume lock; replay security ledger giữ khóa SQLite không ghi dữ liệu để tránh thay quyền/mật khẩu đồng thời.
- Restore lấy **status/role/hash hiện hành**, gỡ phân công cũ, chỉ giữ phân công/lớp còn khớp ledger hiện tại, xóa mã kích hoạt và tăng credentials_version cho mọi account. Hash trong backup không tự sống lại; identity không đối soát được bị disabled với hash ngẫu nhiên không biết mật khẩu. Phiên cũ không dùng được. Withdrawals được áp dụng vào bản copy, giữ file gốc.
- Backup V1 chỉ khôi phục với `--allow-legacy` có xác nhận rõ và quyền Admin. Nếu mất ledger, `--quarantine-without-ledger` chỉ phục hồi dữ liệu vào vùng riêng: mọi account disabled, consent/matching không hoạt động. Không xóa marker hoặc tự kích hoạt; cần đối soát danh tính/consent và ledger tin cậy trước tạo bản phục hồi hoạt động. App từ chối copy incomplete/quarantined. File ảnh/embedding đã mã hóa vẫn giữ khóa/ID/ngữ cảnh để giải mã khi có cơ sở phục hồi hợp lệ.
- Restore phải giải mã tạm trong thư mục riêng, dọn khi hoàn tất bình thường; DB bản vận hành vẫn là SQLite thông thường với ACL riêng. Sau crash có thể còn staging riêng cần đối soát; backup cũ chưa mã hóa toàn bộ vẫn được giữ ACL và cần kế hoạch chuyển đổi, không tự xóa.
- Camera kiểm tra role/status/version/lớp trước AI, trước ghi và ngay trước phát hành JSON; API sửa teacher/password/logout dùng gate cùng tài khoản. Gate chỉ ở đoạn ngắn, giới hạn gửi 2 giây, không giữ trong native AI. Mô hình hỗ trợ một worker/replica; không tự tăng worker. Nếu revoke thắng trước commit/delivery thì không ghi/không trả danh tính; dữ liệu mạng đã gửi hợp lệ trước revoke không thể thu hồi. Native OpenCV không bị kill thread; request timeout/thu hồi sẽ bỏ kết quả.
- Liveness/PAD và độ chính xác thật vẫn **NOT EVALUATED**. Không dùng báo cáo benchmark tổng hợp để cho phép dữ liệu người thật. Giao diện tiếp tục nhắc xác nhận trực tiếp và cho phép điểm danh thủ công.

Backup trước sửa ở `.local-backups/security-fixes-.../`, gồm `source-and-data.enc` (prefix CCPF1, nonce 12 byte, AES-GCM/HKDF context `CampusCheck/pre-fix-backup/v1`), manifest hash và SDDL ACL cũ. Đã kiểm tra một backup v2 mới bằng khóa hiện có. Không đưa cả thư mục này vào Git hoặc frontend. Các mục bên dưới mô tả nền tảng/các đợt trước; phần cập nhật này thay thế hướng dẫn restore chưa đối soát tài khoản.

CampusCheck dùng `FACE_DATA_KEY` gồm 64 ký tự hexadecimal, tương ứng khóa 256 bit. `cryptography.hazmat.primitives.ciphers.aead.AESGCM` mã hóa ảnh và embedding bằng AES-256-GCM. Mỗi đối tượng có nonce riêng và dữ liệu xác thực gắn với sinh viên, tên tệp hoặc phiên bản mô hình. SQLite lưu embedding đã mã hóa. Ảnh nằm ở kho riêng cạnh SQLite, ngoài thư mục frontend.

## Tạo khóa cho hệ thống mới

Mở PowerShell tại dự án và chạy lệnh sau.

```powershell
Set-Location 'D:\AI FACE'
.\.venv\Scripts\python.exe -m backend.app.setup_security --face-key
.\.venv\Scripts\python.exe -m backend.app.setup_security --check-face-key
```

Lệnh đọc SQLite ở chế độ chỉ đọc, kiểm tra cả metadata ảnh, embedding và tệp trong kho trước khi cho tạo khóa. Nếu đã có dữ liệu mà thiếu khóa, lệnh dừng và yêu cầu khôi phục khóa gốc. Nếu đã có khóa, lệnh xác minh và giữ nguyên. Hai cấu hình khác nhau trong môi trường và `.env` cũng làm lệnh dừng để quản trị viên kiểm tra. Các lệnh chỉ hiển thị trạng thái, không xuất giá trị khóa.

Giữ bản sao khóa trong nơi lưu trữ bí mật được bảo vệ riêng khỏi database và kho ảnh. Thực hiện sao lưu SQLite và kho ảnh theo quy trình vận hành khi cần phục hồi đầy đủ.

## Nạp cấu hình và áp dụng

FastAPI đọc đúng `.env` ở thư mục gốc dự án theo đường dẫn tuyệt đối khi tiến trình khởi động. File UTF-8 có BOM do PowerShell tạo được hỗ trợ. Biến môi trường có giá trị được ưu tiên. Với `FACE_DATA_KEY` rỗng trong shell, backend dùng khóa trong `.env` nếu có.

Sau khi tạo hoặc khôi phục khóa, dừng backend bằng Ctrl+C trong cửa sổ chạy nó và khởi động lại.

```powershell
Set-Location 'D:\AI FACE'
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Đăng nhập lại sau khi backend khởi động. Admin mở hồ sơ và tải 1–5 ảnh có đồng ý. API kiểm tra định dạng thật, dung lượng và pixel, chuẩn hóa ảnh rồi mã hóa trước khi lưu. Xem ảnh qua API có quyền và giải mã trong bộ nhớ. Xử lý đăng ký AI đọc cùng nhóm ảnh đã giải mã, tạo vector và mã hóa embedding trước khi ghi SQLite.

## Chạy localhost

Dùng `start-campuscheck-local.ps1` tại thư mục gốc. Script giữ API và Vite trên `127.0.0.1`, frontend gọi `/api` qua proxy Vite. Cookie HttpOnly/SameSite và phân quyền được giữ; Secure cookie được đặt phù hợp với HTTP localhost trong tiến trình chạy, không sửa `.env`. Camera laptop hoạt động ở `localhost` theo quyền trình duyệt.

## Phạm vi chia sẻ cấu hình

`.env`, khóa riêng và SQLite được loại qua `.gitignore`. Không đưa `FACE_DATA_KEY` vào biến có tiền tố `VITE_`, log, câu lệnh in giá trị hoặc tệp frontend. Vite chặn phục vụ `.env`, khóa riêng, SQLite và kho ảnh qua đường dẫn file. Giữ các trường khóa trong `.env.example` rỗng.

Kiểm thử tự động kiểm tra origin localhost được cho phép và origin ngoài danh sách, cùng upload, mã hóa, giải mã và dữ liệu gửi cho AI. Kết quả nhận diện đúng người còn cần ảnh chân dung được phép sử dụng.

## Tự đăng ký và duyệt — 20/11/2026

- Sinh viên đăng ký PENDING; chỉ Admin đã xác thực/đối chiếu danh tính mới chuyển ACTIVE. Không còn bước nhập mã kích hoạt; endpoint legacy trả 410 và không sửa mật khẩu/trạng thái. Tài khoản đang ACTIVE, Admin và dữ liệu cũ được giữ nguyên; pending/approved cũ không tự kích hoạt. Trạng thái/lý do từ chối chỉ được xem sau khi kiểm tra email và mật khẩu bằng scrypt, có giới hạn request và không tạo session. Đăng ký trùng MSSV/email bị chặn trong BEGIN IMMEDIATE; các xung đột cũ được cảnh báo cho Admin, không tự hợp nhất/xóa. Duyệt hàng loạt tối đa 50 ID, yêu cầu xác minh và xác nhận, cùng một transaction. Bảng bổ sung account_review_events ghi ID Admin/tài khoản, thời gian, trạng thái trước/sau, lý do; chỉ Admin đọc chi tiết/lịch sử. Không ghi mật khẩu/token vào nhật ký.
- Cookie/session tiếp tục HttpOnly/SameSite strict, Secure bắt buộc ở production; HTTP loopback local có cấu hình riêng. Hash scrypt hiện có (N=2^17, r=8, p=1, salt riêng) được giữ vì là hàm băm mật khẩu phù hợp; không thêm dependency hoặc tự đổi hash/khóa. Phiên bị vô hiệu khi role/status/credentials_version trong DB đổi.
- `face_access.check_actor` đối chiếu Account.student_id ở DB, không tin MSSV/role/id frontend. Sinh viên chỉ xem/upload/process/xóa của mình, teacher bị chặn. Sau native inference kiểm tra lại Account và snapshot ảnh trước khi ghi. Admin-only queue/decision/events; reason trim 5–500 ký tự, cờ xác minh strict bool và revision chống xử lý stale.
- `face_profiles` là candidate mã hóa; `face_approvals` là snapshot ACTIVE độc lập. Chỉ approval còn hạn/consent, đúng model/lớp, tài khoản không bị khóa mới vào matching. Rejection/update không tự thay active snapshot. Duplicate warning chỉ cho admin; cùng threshold hiện có, tối đa 2.000 approval/20 cảnh báo. Xác minh trực tiếp là điều kiện duyệt; chưa có liveness đã đánh giá.
- Upload yêu cầu `consent=true` và `policy_version=biometrics-2026-11-20`, 1–5 ảnh JPEG/PNG/WEBP tĩnh, 5 MiB/25 MP mỗi ảnh. Kiểm nội dung thật, chuẩn hóa EXIF, tên ngẫu nhiên, spool chỉ trong RAM, storage private, AES-GCM AAD chống tráo ảnh/student/model. Không trả vector, đường dẫn lưu, key, hash mật khẩu. Per-account quota 12 writes/100 reads mỗi phút, global quota AI/upload và một enrollment worker, timeout 20 giây; không commit sau timeout. Native job không thể bị kill an toàn trong thread: vẫn chiếm slot đến khi xong, có thể tiếp tục dùng CPU; chưa kiểm thử tải đối kháng.
- Consent ghi actor/time/version/revision vào review và event. Ảnh/candidate hết hạn 30 ngày từ ảnh cũ nhất; approval 180 ngày từ consent. Dọn mỗi giờ và khi truy cập hồ sơ hết hạn; matching/approval chặn ngay khi hết hạn. Legacy không có deadline được giữ dữ liệu, khóa matching cho tới khi consent/duyệt mới. Audit tối đa 365 ngày, không chứa ảnh/vector.
- Rút consent xóa ngay ảnh, candidate và approved embedding, chờ admin ghi nhận; không xóa lịch sử điểm danh. SQL transaction và staged file removal bảo toàn khi lỗi, giữ guard integrity/GCM tag. Startup/key check xác thực cả candidate và approval để không nhận nhầm khóa khi ảnh đã hết hạn.

### Backup và phục hồi

`storage_backup` giới hạn thư mục snapshot/restore: Linux mode 0700; Windows ACL user hiện tại/SYSTEM. Backup vẫn chứa hồ sơ/tài khoản trong SQLite dù ảnh/embedding đã mã hóa; phải bảo vệ như dữ liệu chính và giữ khóa ở nơi khác. **SQLite toàn bộ chưa được mã hóa.**

Restore chỉ tạo bản sao mới, không ghi đè DB hiện có. Snapshot sinh trắc học yêu cầu ledger rút đồng ý hiện hành và tuổi snapshot không quá 30 ngày; snapshot legacy thiếu ledger bị từ chối để đối soát thủ công. Rút đồng ý hiện tại/từng ghi nhận được áp dụng vào bản sao phục hồi: xóa ảnh/candidate/approval, không khôi phục hiệu lực cũ. CLI dùng DATABASE_PATH hiện hành làm ledger; nếu mất ledger phải dừng và đối soát độc lập, không lách kiểm tra. Phục hồi account status/password/nhân sự cũng cần vận hành đối soát trước khi mở lại.

Chưa tự xóa backup cũ hoặc bật backup off-volume; làm vậy có thể ảnh hưởng dữ liệu cũ/quota cloud. Đơn vị vận hành phải chốt lịch/retention backup, thử phục hồi và cơ chế quyền xóa trong backup trước khi dùng dữ liệu thật. Chưa thử restore/migration phiên này trên Railway.

### Kiểm thử và giới hạn đánh giá

Backend regression gồm migration, cấp ACTIVE bởi admin, IDOR, tài khoản pending/disabled và bị khóa ngay trong inference, pending embedding không vào matching, candidate update/rejection giữ active snapshot, cảnh báo trùng, stale review, upload/EXIF/path traversal/encryption, expiry, timeout/busy không ghi muộn và restore áp dụng withdrawals. Fixture vector dùng trong test logic được đánh dấu tổng hợp; không được coi là kết quả nhận diện người thật.

Browser QA dùng SQLite/khóa tạm, camera mô phỏng với ảnh không có người: consent/capture 3 preview/upload, AI thật trả `NO_FACE`, dừng camera, rút consent, admin ghi nhận xóa/audit, 390×844 và 1440×1000, API cùng origin. Không có request thử lên cloud hoặc upload dữ liệu thật. Camera Android/iPhone vật lý, bộ ảnh có đồng ý, precision/recall/false match và chống ảnh giấy/màn hình: **NOT EVALUATED**. Không tự kết luận bảo mật toàn diện hoặc chống giả mạo tuyệt đối.

Kết quả đợt trước sửa: backend **29 đạt, 1 bỏ qua** (30 tests, thiếu portrait fixture hợp pháp); AI **84 đạt, 1 bỏ qua**; frontend build/proxy protection/browser flow đạt. Kết quả khắc phục mới nằm trong `SECURITY_AUDIT.md`; có bổ sung harness/test đánh giá AI, không sửa thuật toán hoặc threshold. Unit/integration approval dùng vector giả để kiểm tra phân quyền/gate, không giả làm nhận diện thật. Checksum toàn bộ `.env`, SQLite/data/model gốc giữ nguyên; chưa migrate database người dùng hoặc push/deploy Railway.

### Đối chiếu pháp lý trước dữ liệu thật

Đã xác minh nguồn Chính phủ: [Luật 91/2025/QH15](https://vanban.chinhphu.vn/?docid=214590&pageid=27160&typegroupid=3) và [Nghị định 356/2025/NĐ-CP](https://vanban.chinhphu.vn/?classid=1&docid=216387&orggroupid=2&pageid=27160), cùng hiệu lực 01/01/2026. [Thông tin của Báo Chính phủ về consent, quyền rút lại và đánh giá tác động](https://baochinhphu.vn/chi-dao-dieu-hanh-cua-chinh-phu-thu-tuong-chinh-phu-ngay-22-8-2026-102260823060636776.htm) là nguồn đối chiếu bổ sung. Không coi triển khai kỹ thuật là chứng nhận tuân thủ pháp luật.

Trước khi xử lý sinh trắc học thật, nhà trường/bộ phận pháp lý cần xác nhận đơn vị kiểm soát và đầu mối liên hệ, căn cứ xử lý, chính sách nhạy cảm/consent tự nguyện có thể chứng minh, thời hạn lưu, quy trình rút/xóa và lựa chọn điểm danh thủ công. Cần rà soát đánh giá tác động xử lý, xử lý người chưa thành niên khi có, hợp đồng/nhà cung cấp/vị trí lưu và nghĩa vụ chuyển dữ liệu xuyên biên giới nếu dùng Railway region ngoài Việt Nam. Chưa lập/nộp hồ sơ pháp lý, chưa cho phép đưa dữ liệu thật lên cloud. Các nội dung này cần đơn vị có thẩm quyền xác minh trước vận hành.
