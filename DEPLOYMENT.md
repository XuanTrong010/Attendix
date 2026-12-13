# CampusCheck — triển khai Railway

## Cập nhật đã xác minh — bảo mật và đăng ký 1–5 ảnh, 20/11/2026

Đã đưa toàn bộ mã ứng dụng hiện tại, tests và tài liệu đã lọc lên nhánh riêng `codex/railway-production` của repository private `XuanTrong010/CampusCheck`. Commit runtime `a1b835c5364b330c8a166c0080256b840480e0c3`, deployment `557e8d11-78f9-4814-9f8b-c7adffb11519` **SUCCESS**. Website giữ nguyên [CampusCheck HTTPS](https://campuscheck-production.up.railway.app). Gói 133 file nguồn + manifest không có `.env`, SQLite, ảnh/embedding/model laptop hoặc bản backup/secrets.

Bản mới gồm scope teacher không còn bypass legacy, kiểm tra session/quyền/snapshot trước AI delivery hoặc ghi, backup v2 mã hóa/restore đối soát, đăng ký 1–5 ảnh có quality/consistency preflight, Admin tìm kiếm/xóa từng ảnh/toàn bộ với journal, thu hồi approval và chống race. ACL Windows là biện pháp riêng của laptop; hosting áp dụng nhánh POSIX của helper, không suy rằng Railway sử dụng Windows ACL.

Giữ nguyên service `64ac0db8-e1ad-430b-8714-34d3f4322e70`, volume `38cdd632-1190-4584-b176-d53829e36eb8` tại `/data`, hostname, cấu hình một worker/replica/1 vCPU/1 GB, các biến bí mật và khóa cloud. Không tạo dịch vụ/volume mới, nâng gói hoặc đổi biến khóa. Người dùng xác nhận đang Trial và còn credit miễn phí ngay trước rollout; connector không cung cấp billing và kiểm tra UI bị dừng vì không xác định chắc URL, nên không ghi nhận đây là xác minh Dashboard độc lập. Chỉ dùng credit Trial hiện có.

Kiểm thử trước rollout: backend 36 (35 đạt/1 bỏ qua), lifecycle ảnh mới 14 đạt, security regression 8 + audit probes 8 đạt, AI 93 đạt/1 bỏ qua, frontend build/browser synthetic desktop/mobile đạt. Chạy lại riêng **3 production tests đạt** sau đóng gói. Kiểm thử cloud **33 mục auth/account + 40 mục photo/security HTTPS đạt** (có nội dung trùng giữa hai bộ): frontend mới 1–5 ảnh và Admin delete/search, API cùng origin, cookie Secure/HttpOnly/SameSite, session/login/logout, origin ngoài bị chặn, AI ready, anonymous không gọi API ảnh/xóa/AI/attendance, private paths không công khai, queue/filter hoạt động và không trả vector/đường dẫn kho.

Mốc đọc trước/sau: **5 sinh viên, 2 lớp, 2 môn, 7 buổi**, trạng thái tài khoản chờ duyệt trong baseline giữ nguyên. Đây là đối chiếu số lượng/trạng thái API, không phải checksum mọi bảng hoặc xác minh độc lập từng tệp volume. Không tạo/sửa/xóa bản ghi nghiệp vụ hoặc upload chân dung thật để QA cloud; chỉ login/logout. Startup thành công đi qua bước backup mã hóa trước migration theo source; chưa tải/khôi phục snapshot cloud để thử. Log kiểm tra riêng trong `.venv/qa/railway-security-*.log` và `railway-photo-update-https.log`, không đưa lên Git.

**Giới hạn còn nguyên:** chưa kiểm chứng chân dung một ảnh người thật, FAR/FRR/PAD/liveness, camera Android/iPhone vật lý, diễn tập restore/off-volume backup và policy lưu giữ được đơn vị phê duyệt. Role teacher/student và thao tác xóa thành công được kiểm thử trên SQLite tổng hợp local; không thử phá dữ liệu thật trên cloud. Không coi rollout thành công là đã an toàn cho sinh trắc học thật. Sau redeploy, phiên nằm trong RAM phải đăng nhập lại. Các mục dưới là lịch sử triển khai trước đó.

## Duyệt tài khoản không cần mã — đã triển khai 20/11/2026

Đã đưa lên [CampusCheck](https://campuscheck-production.up.railway.app): commit nguồn `83ae65d1f83d0aad1c0f4b57e75eda63154dd80f`, deployment `ec275700-7a73-4882-b45c-df11879e8324` **SUCCESS**, một replica Online, không có lỗi rollout. Sinh viên đăng ký PENDING; Admin mở **Duyệt tài khoản** để xem MSSV/tên/lớp/email/ngày đăng ký, xem chi tiết, duyệt riêng/hàng loạt sang ACTIVE hoặc từ chối có lý do. Bảng account_review_events ghi Admin/thời gian/tài khoản/kết quả. Sinh viên kiểm tra trạng thái bằng email/mật khẩu tại `/trang-thai-dang-ky`; sau khi duyệt đăng nhập ngay bằng mật khẩu đã đăng ký. Endpoint mã cũ trả 410; `/kich-hoat` mở trang trạng thái. Pending/approved cũ không tự kích hoạt.

Kiểm thử: backend 36 tests (35 đạt/1 bỏ qua vì thiếu ảnh chân dung được phép), 3 bài liên kết/migration chạy lại đạt sau chuẩn hóa MSSV; AI 84 đạt/1 bỏ qua; frontend build và test proxy/private paths đạt. Browser dùng API thật trên SQLite tổng hợp riêng đã đạt đăng ký/trạng thái/duyệt hàng loạt/từ chối/lịch sử/đăng nhập không mã, quyền điều hướng và responsive mobile/desktop. Teacher/student/anonymous không duyệt được; duyệt trùng/sai trạng thái và danh sách có một tài khoản lỗi không ghi dở dang; lý do từ chối không lộ khi mật khẩu sai.

HTTPS thực tế **31 kiểm tra đạt**: bundle production có trang mới, API cùng origin, đăng nhập/đăng xuất Admin hiện có, Secure/HttpOnly/SameSite cookie, queue/filter/detail/audit đọc được, API ảnh/quyết định/hàng chờ chặn anonymous, đường dẫn dữ liệu/secrets/OpenAPI không công khai, mã cũ 410 và status không chấp nhận mật khẩu sai; SQLite và YuNet/SFace sẵn sàng. Chỉ đọc cloud, không duyệt/từ chối tài khoản thật để thử. Dashboard đọc lại 4 sinh viên, 2 lớp, 2 môn, 6 buổi. Trước rollout website cũ trả 404 nên không lấy được baseline ngay trước migration; không coi số lượng này là phép đối chiếu đầy đủ mọi bản ghi trước/sau.

Giữ nguyên service, volume `38cdd632-1190-4584-b176-d53829e36eb8` tại `/data` và variables/khóa cloud; chỉ bổ sung bảng audit. Backend snapshot trên volume trước migration là bước bắt buộc trước startup thành công. Backup nguồn/SQLite/ảnh local trước sửa nằm trong `.local-backups/account-approval-.../`, giới hạn ACL; checksum các file dữ liệu/.env/model đã bảo vệ giữ nguyên. Không đổi AI hoặc tự đăng ký khuôn mặt. Camera thiết bị thật và độ chính xác nhận diện không được đánh giá lại trong lần cập nhật tài khoản này.

Trước deploy đã xác minh Dashboard vẫn Trial, còn 28 ngày / khoảng 4,99 USD credit; không nâng gói. Chỉ cập nhật service có sẵn, giữ nguyên volume và variables. Không upload database, ảnh hoặc embedding laptop.

## Cập nhật đã xác minh ngày 20/11/2026

Đã triển khai luồng sinh viên tự đăng ký và admin duyệt (AI contract v3) lên đúng service/hostname hiện có. Commit nguồn `a51f932abaab0bffd2ab9b9f92b47492afe5c981`, deployment `5ed27874-779c-44c8-9814-7cde7a2d0f89` **SUCCESS**, ứng dụng đã khởi động và trả HTTPS 200. Nguồn gồm 98 file đã lọc; không đưa dữ liệu hoặc secrets từ laptop lên cloud. Dashboard xác minh Trial còn 29 ngày / khoảng 4,99 USD credit trước triển khai; không nâng gói hoặc thêm dịch vụ tính phí.

Giữ nguyên service, volume `/data`, variables và khóa cloud. Khi khởi động, backend phải xác thực storage rồi tạo snapshot SQLite/ảnh mã hóa trên volume trước migration; nếu bước này thất bại sẽ không khởi động. Migration chỉ thêm cấu trúc duyệt; dữ liệu khuôn mặt cũ không bị tự xóa hoặc tự duyệt. Hồ sơ cũ cần đồng ý theo chính sách hiện hành và admin xác minh trước khi dùng nhận diện. Xem [security-setup.md](docs/security-setup.md).

Kiểm tra HTTPS thực tế: **28 kiểm tra đạt** — frontend production có giao diện mới; policy `biometrics-2026-11-20`; API cùng origin, không gọi localhost; database và YuNet/SFace sẵn sàng; đăng nhập admin hiện có, session, logout; cookie Secure/HttpOnly/SameSite; API duyệt chỉ cho người đã xác thực; admin không giả vai sinh viên qua API hồ sơ cá nhân; đường dẫn `.env`, database, backup và OpenAPI không công khai. Dashboard hiện có 4 sinh viên, 2 lớp, 2 môn, 6 buổi; chỉ đọc số lượng, không tải ảnh/embedding hoặc thay đổi bản ghi nghiệp vụ để test cloud.

Kiểm thử mã nguồn trước triển khai: backend 30 tests (29 đạt, 1 bỏ qua do thiếu ảnh được phép), AI 84 đạt/1 bỏ qua, frontend build đạt. Chạy lại riêng 3 tests production đạt; lần đầu trong sandbox timeout, chạy lại ngoài sandbox trên SQLite tạm đạt trong 2,33 giây. Không sửa assertion để vượt lỗi. Luồng đăng ký/duyệt đã kiểm tra bằng dữ liệu tổng hợp trong môi trường local cô lập; chưa đăng ký người thật hoặc đánh giá độ chính xác/camera Android/iPhone trên cloud. Chưa xác nhận thời hạn lưu backup được đơn vị sử dụng phê duyệt; chưa có liveness đã đánh giá. Không coi những nội dung này là đã hoàn thành.

Các thông tin bên dưới mô tả lần triển khai 18/11, được giữ làm lịch sử; số lượng dữ liệu QA ngày đó không mô tả toàn bộ dữ liệu hiện tại.

## Trạng thái ngày 18/11/2026

**Đã triển khai và kiểm thử HTTPS thực tế:** [CampusCheck](https://campuscheck-production.up.railway.app). Frontend production, FastAPI, SQLite trên persistent volume và YuNet/SFace đều hoạt động. Website chạy trên Railway, không phụ thuộc laptop. Deployment đầu tiên `af5e923b-5c23-4a0f-bc5b-f074f68a93d7` đã SUCCESS; kiểm tra HTTP/TLS và restart container thực tế đã đạt.

Đã xác minh Dashboard tài khoản ở gói **Trial, 5 USD credit/30 ngày** trước khi kích hoạt. Người dùng chỉ duyệt dùng credit miễn phí. Không nâng gói, không nhập thẻ, không mua credit hoặc bật dịch vụ trả phí. Credit vẫn bị trừ theo tài nguyên chạy thử; đây không phải hosting miễn phí không giới hạn. Khi hết hạn/credit website có thể dừng. Theo [chính sách Railway](https://docs.railway.com/pricing/plans), dữ liệu volume Free/Trial có thể bị xóa 30 ngày sau expiry sau khi cảnh báo; không coi volume Trial là kho lưu trữ lâu dài.

Nguồn đã đưa lên: [nhánh riêng codex/railway-production](https://github.com/XuanTrong010/CampusCheck/tree/codex/railway-production) trong repository riêng `XuanTrong010/CampusCheck`, gồm 91 file nguồn đã lọc. Không ghi đè `main`. Không chuyển dữ liệu laptop lên cloud; bản cloud phải bắt đầu bằng SQLite trống. Không sử dụng tunnel hoặc Vite development server.

Project [Railway CampusCheck](https://railway.com/project/c974f85a-f641-405f-bd11-1cf7ab2b528e): environment `production` (`a9757df5-c97b-4fea-808f-ad3e703e54d2`), service `campuscheck` (`64ac0db8-e1ad-430b-8714-34d3f4322e70`), volume `campuscheck-data` (`38cdd632-1190-4584-b176-d53829e36eb8`) 500 MB tại `/data`. Một replica ở region sfo/us-west2. Domain cố định do Railway cấp; `PUBLIC_HOSTNAME` là chính xác `campuscheck-production.up.railway.app`, port 8080. Repo riêng đã kết nối nhánh triển khai; không có dữ liệu laptop trong source/image.

Đã xác minh giới hạn service 1 vCPU, 1.000.000.000 byte RAM; một replica, tracing tắt, cấu hình sleep khi idle bật. `railway.json` cung cấp Docker build, start command, health, overlap 0 và drain 65 giây. Trong thời gian QA, mẫu đo RAM trên Railway khoảng 0,182 GB; đây không phải đánh giá tải nhiều người dùng hoặc đỉnh RAM được bảo đảm.

Cloud khởi tạo database mới và admin `campus-admin`; không sao chép tài khoản, hồ sơ hoặc dữ liệu sinh trắc học từ SQLite laptop. Kiểm duyệt tự động đã từ chối xuất khóa laptop. Đã dùng phương án an toàn hơn: tạo khóa riêng **chỉ cho cloud trống**, giữ nguyên khóa laptop. Bí mật mới được đưa qua Railway Variables, không nằm trong Git/frontend/log; bản sao ngoại tuyến được bảo vệ Windows DPAPI và ACL chỉ user hiện tại/SYSTEM tại `.local-backups/railway-20261118-210851-ef1d12/cloud-private/`. Thông tin đăng nhập admin nằm trong `CampusCheck-login.private.txt` ở cùng thư mục riêng; tệp này không chứa khóa mã hóa, không upload.

Cloud hiện có bản ghi QA ghi rõ `QA SYNTHETIC`: một lớp, một sinh viên tổng hợp, môn, hai buổi xác nhận thủ công `excused`, một teacher đã disable và đăng ký sinh viên chờ duyệt. Đây là dữ liệu test, không phải người thật hoặc kết quả nhận diện chính xác. Ba ảnh màu phẳng QA đã được xóa qua API sau thử nghiệm persistence. Không có ảnh/embedding sinh viên thật được đưa lên cloud.

## Kiến trúc và dữ liệu

- Một container, một Uvicorn worker, một replica: FastAPI phục vụ frontend đã build và `/api` cùng origin HTTPS. Frontend tiếp tục gọi API tương đối; không cần public cổng 8000/5173 riêng.
- `Dockerfile` build React bằng Node 22, chạy Python 3.12 trên Debian. Model YuNet/SFace được tải từ nguồn chính thức và đối chiếu SHA-256 trong bước build bằng `ai_engine.fetch_models`; không lấy model hoặc dữ liệu trong `backend/data` của laptop.
- Railway cấp `PORT`; lệnh chạy `python -m backend.app.production`. Health check `GET /api/health`, timeout 180 giây; AI phải load thật trước khi ứng dụng ready. Không bật tracing hoặc access log.
- Bắt buộc gắn persistent volume tại `/data`. `DATABASE_PATH=/data/attendance.sqlite3`; ảnh mã hóa ở `/data/attendance.sqlite3.face-images`; embedding mã hóa trong SQLite. Thiếu mount thật thì server từ chối chạy, không tạo database trên ổ tạm.
- Chỉ cho phép đúng hostname cấp cho service và host kiểm tra sức khỏe chính thức của Railway. Host health check chỉ được đọc `/api/health`. HTTPS chuyển tiếp từ Railway edge; không đặt entrypoint production sau proxy không tin cậy.
- Tài nguyên đã cấu hình: 1 vCPU, 1 GB RAM, một volume 500 MB. Cần theo dõi RAM, CPU, dung lượng và credit thực tế; không scale nhiều replica với SQLite/session trong bộ nhớ. Không tự nâng gói khi hết credit.

## Cấu hình bí mật

Các giá trị sau thuộc Railway Variables riêng của service, không thuộc Git, Docker build arguments, `VITE_*`, frontend hay log:

| Biến | Yêu cầu |
| --- | --- |
| `FACE_DATA_KEY` | Khóa AES-256-GCM 64 ký tự hex của đúng instance. Cloud mới có khóa riêng, không dùng khóa laptop. Khi cloud đã có dữ liệu phải giữ nguyên khóa cloud; không sinh/thay khi restart hoặc redeploy. Sao lưu ngoại tuyến riêng, không đặt trong volume cùng ciphertext. |
| `ADMIN_USERNAME` | Tài khoản quản trị cho cloud mới. |
| `ADMIN_PASSWORD_HASH` | Hash scrypt hợp lệ được tạo kín, dùng để bootstrap cloud mới trước khi mở truy cập. Không dùng mật khẩu mặc định hoặc upload SQLite laptop. |
| `DATABASE_PATH` | `/data/attendance.sqlite3`; không đổi sang đường dẫn tạm. |
| `PUBLIC_HOSTNAME` | Hostname Railway cấp, không có `https://`, port hoặc wildcard. Có thể để trống và dùng `RAILWAY_PUBLIC_DOMAIN` do Railway cấp. |

`RAILWAY_VOLUME_MOUNT_PATH` do Railway cấp khi mount volume thật. `ADMIN_COOKIE_SECURE=1`, origin HTTPS chính xác được entrypoint áp dụng trước khi import settings. Không đặt `PUBLIC_HOSTNAME` thành chuỗi rỗng nếu đang dùng fallback tự động. Model và frontend nằm trong image, ngoài `/data`. Không thay `.env` trên laptop để cấu hình cloud.

Admin phải ở trạng thái active trước khi server ready. Không công khai bootstrap admin qua web. Hash legacy chỉ import một lần khi database cloud chưa có admin; thay biến hash không đổi mật khẩu tài khoản đã tồn tại. Quản trị tài khoản tiếp tục dùng chức năng ứng dụng hiện có.

## Quy trình triển khai do Codex thực hiện

1. Kiểm thử, build và tạo gói nguồn allowlist bằng `scripts.prepare_release`. Gói không chứa `.env`, DB, ảnh, embeddings, khóa, archive, model laptop hoặc lịch sử backup. Manifest SHA-256 phục vụ đối chiếu. Không upload cả thư mục dự án bằng cách kéo thả.
2. Đưa gói nguồn đã rà soát lên nhánh `codex/railway-production` trong repo riêng. Không chạy CI trả phí hoặc gắn nguồn vào service đang live khi chưa duyệt chi phí.
3. Tạo project riêng, service và volume bằng chế độ staged nếu được hỗ trợ; đặt giới hạn một replica, không PR preview, overlap 0, graceful drain 65 giây. Staged chưa provision volume hoặc chạy máy chủ.
4. Xác minh tài khoản/gói/credit hoặc nhận phê duyệt chi phí trước bước kích hoạt. Không coi việc kết nối ứng dụng là phê duyệt thanh toán. Gắn repo/nhánh, cấu hình bí mật bằng kênh riêng và domain Railway; chỉ commit staged deployment khi đủ quyền.
5. Theo dõi build, model download và health. Xác minh HTTPS thực tế, assets/React routes, đăng nhập/đăng xuất, quyền admin/teacher/student, AI health, ảnh không được truy cập ẩn danh, chặn static đường dẫn dữ liệu, đăng ký chờ duyệt và điểm danh bằng dữ liệu thử được phép.
6. Khởi động lại container và kiểm tra lại dữ liệu cloud thử nghiệm để chứng minh persistent volume. Chỉ sau đó ghi URL và kết quả thực tế vào tài liệu; không dùng dữ liệu thật của laptop để thử.

Người dùng không cần chạy lệnh kỹ thuật. **Chỉ dùng credit miễn phí; dừng trước mọi khoản phí.** Không cam kết website miễn phí 24/7: [Railway Free Trial](https://docs.railway.com/pricing/free-trial) giới hạn credit/thời gian. Không tự nâng lên Hobby hoặc mua credit. Có thể kiểm tra Usage trong Dashboard; khi hết credit/hạn gói cần sao lưu dữ liệu trước khi dịch vụ bị dừng/xóa theo chính sách, không mặc định chuyển sang trả phí.

## Sao lưu, phục hồi và rollback

`production_lifespan` lấy lock độc quyền volume trước khi đọc dữ liệu, xác minh khóa giải mã, tạo snapshot **trước migration** rồi mới khởi động ứng dụng. SQLite dùng backup API với `quick_check`; kho ảnh ciphertext được copy khi không có request ghi. Snapshot ở `/data/backups/<UTC-id>/`, có manifest SHA-256. Nếu lock bận, khóa không giải mã được hoặc thiếu chỗ sao lưu, server dừng thay vì tiếp tục migration. Khóa không được copy vào snapshot.

Snapshot trên cùng volume chỉ giúp rollback ứng dụng; **không bảo vệ mất cả volume/tài khoản** và không phải backup liên tục. Trước vận hành dữ liệu thật cần bật Railway Volume Backups/backup ngoài máy chủ theo chính sách và chi phí đã duyệt, thử khôi phục, theo dõi dung lượng, chọn lịch và thời hạn lưu. Chưa thiết lập tự động các phần này. Không tự xóa snapshot để giải phóng chỗ.

Rollback chỉ mã: dừng lưu lượng/hoàn tất request, giữ nguyên volume/biến khóa rồi redeploy image/commit đã biết tốt. Không rollback schema bằng cách xóa SQLite. Kiểm tra tương thích migration; phiên cũ có thể không đọc schema mới.

Phục hồi dữ liệu do người vận hành/Codex thực hiện trong maintenance có cùng volume và môi trường bí mật, khi service đã dừng:

```text
python -m backend.app.restore_backup --snapshot /data/backups/<UTC-id>
python -m backend.app.restore_backup --snapshot /data/backups/<UTC-id> --restore
```

Lệnh đầu chỉ kiểm tra hash, đường dẫn, symlink và SQLite. Lệnh thứ hai chỉ tạo bản sao đã xác minh tại `/data/restored/<id>/`, không ghi đè file đang có. Giữ snapshot và database hiện tại. Sau khi đối chiếu, trỏ `DATABASE_PATH` tới file SQLite trong thư mục phục hồi, giữ `FACE_DATA_KEY` gốc của cloud rồi redeploy; entrypoint xác minh dữ liệu mã hóa trước khi chạy. Muốn quay lại cấu hình cũ chỉ đổi lại đường dẫn cũ, không xóa dữ liệu. Đã thử persistence sau restart volume cloud; chưa chạy thao tác restore trên volume cloud thật, mới kiểm thử restore bằng dữ liệu tạm trên Windows.

## Cập nhật những lần sau

Codex kiểm thử thay đổi, tạo gói nguồn mới không mang dữ liệu, rồi cập nhật nhánh triển khai với kiểm tra expected commit (không force-push `main`). Sau khi kết nối nhánh vào Railway, push lên nhánh đó có thể tự build/deploy và sử dụng credit: chỉ bật khi được duyệt. Volume, khóa và hostname service giữ nguyên qua redeploy; không tạo service/volume mới cho mỗi bản cập nhật. Kiểm tra health, quyền truy cập và persistence sau mỗi lần nâng cấp. Commit lỗi thì rollback về image/commit đã biết tốt, giữ snapshot trước migration.

## Kết quả đã đo trên máy phát triển

- Frontend production build: đạt. Kiểm tra Vite loopback, API proxy tương đối, chặn hostname lạ và file riêng: đạt.
- Pip dry-run giải quyết đầy đủ dependencies bằng wheel Python 3.12/manylinux x86-64: đạt; không thay cho kiểm thử runtime Linux. Gói nguồn allowlist 91 file và đối chiếu checksum `.env`, SQLite, model trên máy: đạt, dữ liệu gốc giữ nguyên.
- Backend: 23 đạt, 1 bỏ qua vì chưa có bộ ảnh chân dung được phép; bao gồm 3 test production (cấu hình đóng khi thiếu volume/key, đăng nhập HTTPS + AI thật + dữ liệu tạm qua khởi động lại ASGI, backup/restore/chống sửa file/đường dẫn).
- Đã sửa trang chủ production 404 do StaticFiles chuẩn hóa `/` thành `.`. Kiểm tra lại trang chủ HTTPS, HTTPS qua header proxy, chuyển hướng HTTP và giới hạn host health check: đạt. Backup/restore từ chối thư mục symlink và kiểm tra dung lượng trước khi copy.
- AI: 84 đạt, 1 bỏ qua vì thiếu bộ ảnh đánh giá hợp pháp. Không công bố độ chính xác.
- CPU Windows, OpenCV một thread, 30 frame tổng hợp mỗi kích thước, 40 vector ngẫu nhiên: load model 91 ms; SFace crop tổng hợp median 17,28 ms/p95 19,95 ms; frame 640×480 không có mặt median 14,5 ms/p95 15,6 ms; 1920×1080 median 24,2 ms/p95 25,8 ms. Working set sau load 79 MB, chưa gồm đỉnh RAM runtime + scrypt. Đây không phải benchmark Railway hoặc nhận diện người thật.
- **Railway/Linux thực tế đạt:** Docker multi-stage build, tải model/checksum, startup AI, HTTPS trang chủ và assets, SPA route, API cùng origin; 401 khi chưa đăng nhập; Secure/HttpOnly/SameSite cookie; chặn CSRF/role injection; teacher không được xem ảnh hoặc điểm danh lớp ngoài quyền; student pending không đăng nhập; logout thu hồi quyền.
- **Railway dữ liệu/điểm danh thực tế đạt:** tạo ngành/khóa/lớp/môn/sinh viên QA; từ chối trùng mã, ảnh giả; upload/xem ba ảnh màu phẳng; AI trả NO_FACE thật và trạng thái failed, giữ ảnh; frame thật qua OpenCV trả không có khuôn mặt, Pending không tự thành Absent; start/pause/resume/finish, xác nhận excused thủ công và CSV. Sau restart container, roster, ảnh giải mã trùng SHA-256, trạng thái AI và kết quả chính thức còn nguyên. Sau xóa ảnh QA, list rỗng, trạng thái no_images và view cũ 404.
- **UI HTTPS thực tế đạt:** Chrome QA sạch, viewport 390×844 và 1440×1000 không tràn ngang; login/logout, cookie Secure, CSP không lỗi, mọi API đúng origin HTTPS; getUserMedia từ camera mô phỏng gửi frame tổng hợp tới AI thật, pause giải phóng camera, xác nhận/lưu qua UI. Ảnh chụp giao diện tại `.venv/qa/cloud-dashboard-mobile.png` và `cloud-dashboard-desktop.png`, chỉ chứa dữ liệu QA.
- Chưa kiểm chứng: camera Android/iPhone/laptop vật lý, nhận diện/embedding từ bộ ảnh chân dung có đồng ý, precision/recall và độ chính xác, tải đồng thời, backup off-volume và phục hồi volume cloud. Không tự tạo số liệu danh tính. Railway CLI vẫn bị Windows Application Control chặn; triển khai qua connector, không vượt lớp bảo vệ. Billing Trial đã được xác minh bằng browser đăng nhập thông thường, không điều khiển Chrome qua đường bị chặn.

Cookie Secure/HttpOnly/SameSite, CSRF/origin checks, rate limits và phân quyền API được giữ nguyên. Ảnh/embedding AES-256-GCM; **toàn bộ SQLite không được mã hóa**, thông tin hồ sơ khác vẫn cần bảo vệ bằng volume riêng/quyền tài khoản. Không tuyên bố có mã hóa toàn database. `/docs`, OpenAPI, source map và đường dẫn private không được phục vụ ở production. Chưa triển khai MFA, WAF hoặc bảo đảm chống giả mạo khuôn mặt; không dùng demo làm bằng chứng xác minh danh tính an toàn tuyệt đối.
