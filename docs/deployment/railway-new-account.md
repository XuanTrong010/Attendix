# Attendix — triển khai sang tài khoản Railway mới

Trạng thái: **ĐÃ DEPLOY VÀ KIỂM TRA HTTPS**, chưa xác nhận camera/nhận diện người thật. URL mới: https://attendix-production.up.railway.app/ (public port 8080). Workspace mới được xác minh Limited Trial còn $5/21 ngày khi cấu hình; không nâng gói, không thêm thẻ hoặc mua credit. Project `believable-solace`, service `attendix`, volume `attendix-volume` gắn `/data`. Source Private `XuanTrong010/Attendix/main`, snapshot `d13525b8459223d2ad4fed7ee511d9bf09417300`.

Người dùng đã tự lưu 11 Variables và xác nhận mở HTTPS công khai. Deployment `1d4ebe5c-0426-4c3d-a265-00353017356f` ACTIVE; redeploy kiểm chứng `a05839ed-5777-4b4d-961c-c956689186a0` cũng ACTIVE. Lần đầu thiếu secrets (`2efebfe5-1a4c-4be3-bfb6-d5482e954949`) đã thất bại đúng cơ chế fail-closed; không tắt bảo mật để chạy. Chưa phục hồi dữ liệu cũ hoặc đưa dữ liệu sinh viên local lên cloud. Không suy rằng source, database, Variables hoặc ảnh ở tài khoản cũ còn truy cập được.

Service mới: https://railway.com/project/98cdb3fa-091f-419e-98fb-6e0e180f8207/service/75bf0279-263c-4c86-97a1-2e820bc8c843/variables?environmentId=a8beadf0-cb03-4bd1-8fdf-91659ebdb0c0

Kiểm tra local trước triển khai: frontend build, remote-vision frontend test, 3 production backend tests và `pip check` PASS. Kiểm tra cloud thực: 24 checks trước và 25 checks sau redeploy PASS (49 tổng), cộng 6 đường dẫn nhạy cảm trả 404 và production entry JS trả 200, không chứa URL API localhost. Báo cáo không chứa secrets: `.venv/qa/railway-new-https-results.json`.

Đã xác minh Admin login/logout/session bằng HTTP, cookie Secure/HttpOnly/SameSite Strict, chặn anonymous vào students/classes/attendance/face images/face registration/AI health; Admin đọc API quản lý/dashboard được, yêu cầu ghi từ origin lạ bị chặn. AI runtime thực trả `ready`. Tạo/sửa một ngành QA không chứa dữ liệu cá nhân, redeploy cùng volume, kiểm tra ID/code/name giữ nguyên rồi xóa đúng ngành QA; Admin vẫn đăng nhập sau redeploy. Không tạo học sinh, ảnh, embedding hoặc kết quả điểm danh giả. Trang đăng nhập HTTPS mở được; viewport 390x844 không tràn ngang (document width 390). Tự dán mật khẩu qua clipboard trình duyệt kiểm thử không đồng bộ với clipboard Windows nên kiểm thử login UI không đạt; đã xóa trường và reload, không kết luận lỗi tài khoản vì HTTP login cùng mật khẩu đạt. Đăng nhập UI thủ công, camera Android/iPhone, WSS/WebRTC qua NAT, CRUD sinh viên/buổi/điểm danh thực tế, accuracy và persistence ảnh/embedding **NOT VERIFIED**.

Đã áp dụng: Dockerfile builder, start `python -m backend.app.production`, HTTP health `/api/health` (180 giây), 1 replica, draining 65 giây, On Failure tối đa 3 lần, Serverless bật; 8 biến không bí mật và 3 biến Admin/khóa riêng. Railway thông báo service mới không còn opt-in config-as-code kiểu `railway.json`; thiết lập đã nhập trực tiếp trong Settings. Build Docker frontend/backend/model và cloud runtime đạt. Source nối `main`, auto-deploy đang bật; chưa push thêm các thay đổi local khác, không đổi remote hoặc tài nguyên tài khoản Railway cũ.

## Đăng nhập bản mới

Username: `admin`. Mật khẩu ngẫu nhiên đã lưu DPAPI, không được in ra chat/log. Trên chính tài khoản Windows đã thiết lập, sao chép bằng:

```powershell
Set-Location 'D:\AI FACE'
.\scripts\railway_new_secrets.ps1 -Mode CopyPassword
```

Dán vào trang HTTPS mới. Sau khi dùng, chạy `-Mode ClearClipboard`. Bộ record DPAPI không tự chuyển được sang máy/profile Windows khác; trước khi thay máy, người dùng cần chủ động giữ khóa/mật khẩu trong kho bí mật đáng tin cậy. Hết credit/Trial, website có thể ngừng; chưa đăng ký gói trả phí. Cần kế hoạch backup ngoài volume và kiểm thử restore trước khi dùng thật.

## Nguồn và kiến trúc đã kiểm tra

- GitHub Private `XuanTrong010/Attendix`, branch `main`, commit đã đọc `d13525b8459223d2ad4fed7ee511d9bf09417300`. Remote của thư mục làm việc gốc vẫn là CampusCheck; không đổi remote đó và không push vào nhánh production cũ.
- Local có thay đổi mới hơn snapshot GitHub, gồm production config hỗ trợ Cloud Run và hybrid liveness/MiniFASNet. Chưa tự push tất cả thay đổi này. Cần xác minh bộ nguồn được chọn trước khi gắn nguồn auto-deploy; không trộn file từ hai phiên bản trong một image.
- Một service Docker: React/Vite build bằng `npm ci` + `npm run build`; FastAPI phục vụ SPA và `/api` cùng origin; AI gọi trong Python worker, không cần public AI service riêng.
- Dockerfile nằm tại gốc; root directory để `/`. Start `python -m backend.app.production`; health `/api/health`, 180 giây, một replica/worker. Giữ overlap 0, drain 65 giây theo railway.json.
- Một volume gắn `/data`; SQLite `/data/attendance.sqlite3`, ảnh `/data/attendance.sqlite3.face-images`, embedding mã hóa trong SQLite, backup `/data/backups`. Không đặt data trong image hoặc ổ tạm. Volume chỉ gắn khi runtime nên không chạy migration cần volume trong pre-deploy command.

## Kiểm kê phục hồi (chỉ đọc, không đổi dữ liệu)

Database local `backend/data/attendance.sqlite3` và ba bản SQLite tìm thấy trong `.local-backups` đều có 2 sinh viên, 4 tài khoản, 2 buổi; 0 bản ghi điểm danh, 0 ảnh và 0 face_profiles. Có hai archive backup v2 mã hóa và một bộ lưu bí mật cloud ngoại tuyến được bảo vệ riêng; **sự tồn tại của tệp bí mật không chứng minh có database/ảnh cloud cũ hoặc khóa khớp archive**. Không xuất/đọc giá trị bí mật trong báo cáo và không tự chuyển chúng sang cloud mới.

Chưa xác định bản backup của volume Railway cũ. Sinh viên/lịch sử/ảnh/embedding từng được thêm chỉ trên cloud cũ **chưa thể khôi phục** từ các database local đã kiểm tra. Archive mã hóa chưa được giải mã/đối soát trong lần này; không coi chúng là bản dữ liệu production đã xác minh. Không tự đưa dữ liệu local lên Internet hoặc gọi nó là dữ liệu cloud cũ. Khi có backup hợp lệ, phải đối chiếu khóa cũ, ledger rút consent, trạng thái tài khoản hiện hành và diễn tập restore riêng trước khi kích hoạt.

## Variables trên service mới

Sau đó người dùng đã cho phép tạo mật khẩu Admin và khóa **mới, riêng cho Railway mới**. Đã tạo bằng bộ sinh ngẫu nhiên mật mã; hash scrypt tương thích backend, AES-GCM round-trip đạt. Bộ bí mật được lưu Windows DPAPI CurrentUser tại `.local-backups/railway-new-98cdb3fa/credentials.dpapi`, thư mục ACL chỉ tài khoản Windows hiện tại, Git/Docker/Railway đều loại trừ. Chạy lại `Prepare` giữ nguyên bộ đã tạo. So sánh SHA-256 xác nhận `backend/.env` và SQLite local không đổi. Đây không phải khóa dữ liệu cloud cũ và không phục hồi dữ liệu cũ.

`scripts/railway_new_secrets.ps1 -Mode CopyVariables` sao chép 11 biến vào clipboard để **người dùng tự dán/lưu** trong Railway Raw Editor. Không tự điền thông tin đăng nhập mới qua trình duyệt. Sau khi lưu, dùng `-Mode ClearClipboard`. Để lấy mật khẩu đăng nhập mới sau deploy, chạy `-Mode CopyPassword`, tên đăng nhập `admin`; không in mật khẩu, không lưu plaintext. DPAPI chỉ khôi phục được bằng tài khoản Windows hiện tại; cần sao lưu lâu dài bằng kho mật khẩu do người dùng quản lý trước khi thay máy/profile. Clipboard có thể bị phần mềm khác hoặc lịch sử/sync đọc; không bật đồng bộ và xóa lịch sử sau dùng.

| Biến | Cách cấu hình |
|---|---|
| DATABASE_PATH | `/data/attendance.sqlite3` |
| RAILWAY_VOLUME_MOUNT_PATH | Railway tự cấp khi gắn volume `/data`; không giả lập mount bằng biến |
| RAILWAY_PUBLIC_DOMAIN | Railway cấp sau Generate Domain; backend dùng làm hostname mặc định |
| PUBLIC_HOSTNAME | Có thể bỏ hẳn để dùng RAILWAY_PUBLIC_DOMAIN. Nếu đặt phải là hostname **mới** chính xác, không URL cũ/wildcard |
| FACE_DATA_KEY | Người dùng tự nhập trực tiếp Variables: 64 ký tự hex. Phục hồi ciphertext phải dùng khóa tương ứng cũ; không tạo/thay khóa tự động |
| ADMIN_USERNAME | Người dùng tự chọn và nhập; chỉ dùng bootstrap khi DB mới chưa có Admin |
| ADMIN_PASSWORD_HASH | Người dùng tự nhập hash scrypt hợp lệ, không phải mật khẩu thô. Định dạng `scrypt:<32 hex salt>:<64 hex digest>`; code dùng N=2^17/r=8/p=1 |
| ADMIN_COOKIE_SECURE | `1`; production cũng ép cookie HTTPS |
| PORT | Railway cấp; target public port 8080 nếu giữ cấu hình image hiện tại |
| FRONTEND_DIST | `/app/frontend/dist` (Docker đặt sẵn) |
| FACE_DETECTOR_PATH / FACE_RECOGNIZER_PATH | Docker đặt model YuNet/SFace trong `/app/ai_engine/models` |
| AI_CPU_THREADS / OMP_NUM_THREADS / OPENBLAS_NUM_THREADS | `1` cho instance CPU nhỏ |
| ATTENDANCE_UTC_OFFSET_MINUTES | `420` |
| REMOTE_VISION_ENABLED | `true` nếu dùng camera từ xa |
| REMOTE_VISION_ALLOWED_ORIGINS / CORS_ORIGINS | Production đặt thành `https://<hostname mới>`; không sao chép origin cũ hoặc localhost |
| REMOTE_VISION_TURN_URLS + REMOTE_VISION_TURN_SHARED_SECRET | Tùy chọn, chỉ nhập khi có TURN được phép sử dụng |
| REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID + REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN | Phương án TURN tùy chọn khác; không tạo tài khoản/token hoặc dịch vụ trả phí tự động |
| FACE_PAD_V2_PATH / FACE_PAD_V1SE_PATH, LIVENESS_* | Chỉ áp dụng nếu chọn bộ nguồn local mới có hybrid liveness; cần cả model PAD và kiểm thử tương ứng, không tắt bảo vệ để vượt healthcheck |

Không copy `.env` laptop, không đặt secrets trong Git/build args/VITE_*. Không mang các biến Cloud Run `K_SERVICE`, `DATA_VOLUME_MOUNT_PATH`, `STORAGE_LOCK_MODE=cloud_run_single_instance`, `CLOUD_RUN_ALLOW_ASSIGNED_HOST` sang Railway. Railway dùng `posix` lock và volume thật.

## Thao tác tài khoản cần người dùng thực hiện

1. Đăng nhập Railway bằng **tài khoản mới** ở tab đã mở. Tự xử lý xác minh/2FA/điều khoản nếu có; không gửi credentials vào chat.
2. Kết nối GitHub, chỉ cấp repository Private Attendix. Nếu repo không xuất hiện: Configure GitHub App → chọn Attendix. Chỉ chủ tài khoản có thể cấp quyền này.
3. Xác minh workspace/credit/Trial. Chưa có phê duyệt dùng tiền: dừng nếu phải chọn gói trả phí, thêm thẻ hoặc mua credit.
4. Sau khi project/service trống và volume đã tạo trong đúng tài khoản: người dùng nhập FACE_DATA_KEY, ADMIN_USERNAME, ADMIN_PASSWORD_HASH trực tiếp ở service Variables. Chưa có secrets thì không công khai bootstrap hoặc vô hiệu hóa mã hóa/xác thực để chạy được.

Không in hash/mật khẩu/khóa ra chat hoặc log. Nếu chưa có hash scrypt, cần bước nhập mật khẩu kín và đưa hash vào Railway bằng kênh do người dùng kiểm soát; chưa thực hiện bước tạo giá trị nào trong tài liệu này.

Helper Windows chỉ chạy khi người dùng chủ động nhập, không sửa `.env` hoặc database, không tự tạo khóa mã hóa:

```powershell
Set-Location 'D:\AI FACE'
.\.venv\Scripts\python.exe scripts\railway_secret_clipboard.py admin-hash
```

Nhập mật khẩu hai lần (ẩn); dán clipboard vào `ADMIN_PASSWORD_HASH`, không dán mật khẩu thô. Chọn `ADMIN_USERNAME` trực tiếp trên Railway. Nếu chủ động dùng khóa local hiện có cho bộ dữ liệu mới, chạy lệnh sau rồi dán vào `FACE_DATA_KEY`:

```powershell
.\.venv\Scripts\python.exe scripts\railway_secret_clipboard.py existing-face-key
Set-Clipboard -Value '' # chỉ chạy sau khi đã dán và lưu
```

Helper không xuất bí mật ra console/file; clipboard vẫn là vùng nhạy cảm trên Windows. Không dùng clipboard đồng bộ/ghi lịch sử; xóa lịch sử clipboard nếu hệ điều hành đã lưu. Khóa local không được coi là khóa dữ liệu Railway cũ nếu chưa đối chiếu backup. Nếu helper báo không có khóa hợp lệ, dừng và tự cung cấp khóa phù hợp; không ghi đè khóa cũ.

## Trình tự triển khai sau khi có quyền

Tạo project mới trong tài khoản đã xác minh; một service trống và một volume `/data`, không tạo tài nguyên trong tài khoản cũ. Chọn bộ source thống nhất và pin commit khi deploy lần đầu. Chỉ provision tài nguyên trong mức credit miễn phí đã kiểm tra; không tạo preview/replica phụ.

Trong **Settings → Networking → Public Networking → Generate Domain**, tạo hostname mới `*.up.railway.app`, target port 8080. Có thể tạo domain trước khi app healthy để có RAILWAY_PUBLIC_DOMAIN; domain chưa healthy không phải URL đã hoạt động. Nhập secrets, kiểm tra hostname/volume rồi deploy. Nếu đặt PUBLIC_HOSTNAME thủ công, chỉ dùng hostname Railway vừa cấp.

Frontend gọi `/api` tương đối. WebSocket chọn `wss:` từ `window.location`, QR camera dùng origin của trang; không cần hardcode URL laptop hoặc URL cũ. Không thấy OAuth callback ngoài dùng cookie đăng nhập ứng dụng trong các đường auth đã kiểm tra. STUN không đảm bảo kết nối qua mọi NAT: camera từ xa cần hai thiết bị thật, có thể cần TURN và giới hạn chi phí được phê duyệt. HTTPS là điều kiện cần của getUserMedia, không chứng minh camera đã chạy.

## Điều kiện xác nhận hoàn thành

- Railway deployment SUCCESS và mở được URL mới qua HTTPS; assets production, `/api/health`, cookie Secure/HttpOnly, API/ảnh/embedding không truy cập ẩn danh.
- Đăng nhập bằng tài khoản do người dùng thiết lập; CRUD và điểm danh trong đúng phạm vi quyền. Dữ liệu thử phải được đánh dấu thử nghiệm, không trình bày là phục hồi.
- Camera laptop/điện thoại: getUserMedia, QR đúng host mới, WSS signaling/WebRTC, nhận frame/timeout/ngắt kết nối; đánh dấu NOT VERIFIED nếu chưa có thiết bị/thông tin truy cập.
- Redeploy có kiểm soát cùng volume/khóa; đối chiếu bản ghi được phép trước/sau để chứng minh persistence. Không suy persistence chỉ từ tên mount hoặc healthcheck.
- Nguồn phục hồi và dữ liệu không phục hồi được được nêu riêng; giữ nguyên database, ảnh, khóa local và không push chúng lên GitHub.

Tham chiếu: [Railway Domains](https://docs.railway.com/networking/domains/working-with-domains), [Volumes](https://docs.railway.com/volumes), [Services](https://docs.railway.com/services).
