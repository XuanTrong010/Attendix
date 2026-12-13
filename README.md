# Attendix – AI Attendance System

Bản mã nguồn Private để lưu trữ và tái dựng: `XuanTrong010/Attendix`, nhánh `main`. Xem [hướng dẫn checkout mới và bảo toàn Railway](docs/deployment/github-source-backup.md). Remote/nhánh triển khai CampusCheck hiện có được giữ riêng; upload nguồn Attendix không tự đổi service, volume hay khóa production.

**Attendix** *(trước đây có tên là **CampusCheck**)* là **hệ thống điểm danh thông minh bằng AI** — *Điểm danh thông minh – Quản lý hiệu quả*.

Ứng dụng hỗ trợ quản lý sinh viên, lớp sinh hoạt, môn học, đăng ký khuôn mặt và điểm danh bằng camera thời gian thực kèm âm thanh xác nhận *Modern Success Chime*. Giảng viên đối chiếu và xác nhận kết quả trước khi lưu vào lịch sử.

Bản demo cloud: [Attendix HTTPS](https://campuscheck-production.up.railway.app) *(giữ nguyên domain Railway hiện hành và toàn bộ mã định danh kỹ thuật nội bộ để bảo toàn phiên đăng nhập và dữ liệu)*. Xem thêm [DEPLOYMENT.md](DEPLOYMENT.md) và [docs/deployment/railway-deployment.md](docs/deployment/railway-deployment.md). Chạy bằng Railway Trial/credit miễn phí, không cần bật laptop; có thể offline khi hết credit/hạn dùng. Cloud và dữ liệu localhost độc lập, không tự đồng bộ ảnh/database từ laptop. Các giới hạn PAD/liveness và sử dụng dữ liệu sinh trắc học thật vẫn được nêu trong [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

Triển khai cloud production: xem [DEPLOYMENT.md](DEPLOYMENT.md). Cấu hình Railway dùng frontend build và `/api` cùng origin, volume riêng và nhánh nguồn đã lọc dữ liệu; không dùng development server hoặc tunnel. Trạng thái triển khai/những bước chưa kiểm chứng được ghi rõ trong tài liệu này. Cách chạy localhost bên dưới vẫn giữ nguyên.

## Chạy trên Windows

Cần Node.js từ 22.12 và Python 3.12–3.14. Mở PowerShell tại thư mục dự án.

**Cài đặt lần đầu**

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
.\.venv\Scripts\python.exe -m backend.app.setup_security
```

**Cửa sổ 1 · FastAPI**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log
```

Có thể dùng `py -3.14` thay cho `python` khi máy có Python Launcher. Các lệnh gọi trực tiếp Python trong `.venv`, nên không cần kích hoạt môi trường.

Chạy `setup_security` trong PowerShell trên máy chủ để tạo quản trị viên đầu tiên. Lệnh hỏi mật khẩu hai lần qua lời nhắc ẩn, lưu hash scrypt trong SQLite và từ chối chạy lại khi đã có admin. Mặc định đăng nhập bằng `admin`, có thể dùng `--username <ten-dang-nhap>` khi khởi tạo. Nếu đã cấu hình hash quản trị cũ trong `.env`, backend chuyển tài khoản đó vào SQLite và giữ lại mật khẩu.

Nếu dùng đăng ký khuôn mặt, chuẩn bị AI trước buổi demo.

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\ai_engine\requirements.txt
.\.venv\Scripts\python.exe -m ai_engine.fetch_models --directory backend/data/ai-models
.\.venv\Scripts\python.exe -m backend.app.setup_security --face-key
```

Bộ tải xác minh kích thước và SHA-256 của cả hai trọng số. Chạy `--face-key` cho cài đặt mới và khởi động lại FastAPI. Lưu khóa tách khỏi bản sao lưu. Khi đã có dữ liệu khuôn mặt, cần giữ hoặc khôi phục khóa gốc.

Vào **Tài khoản → Tạo giảng viên** để đặt tên đăng nhập, mật khẩu và phân công lớp. Quản trị viên có thể chỉnh sửa hoặc vô hiệu hóa tài khoản, thao tác lưu thu hồi các phiên cũ. **Mọi giảng viên, kể cả legacy, chỉ có quyền với lớp được phân công trong database**; không có phân công thì không được quản lý/điểm danh lớp. `LECTURER_ATTENDANCE_CLASSES` đã ngừng cấp quyền. Chuyển sinh viên cần quyền cả lớp nguồn và lớp đích, đồng thời backend kiểm tra lớp nguồn thực tế. Giờ buổi học hiển thị theo `ATTENDANCE_UTC_OFFSET_MINUTES`, mặc định UTC+7.

Kiểm tra API tại [trang health](http://127.0.0.1:8000/api/health) hoặc [Swagger UI](http://127.0.0.1:8000/docs). SQLite mặc định nằm tại `backend/data/attendance.sqlite3`. Backend tự cập nhật schema khi khởi động. Sao lưu SQLite cùng kho ảnh khi backend đã dừng trước lần nâng cấp đầu. Có thể dùng `DATABASE_PATH` ở ngoài thư mục `frontend/`.

**Cửa sổ 2 · Frontend**

```powershell
Set-Location frontend
npm ci
npm run dev
```

Mở [CampusCheck](http://localhost:5173). Để kiểm tra bản build, dừng Vite dev rồi chạy `npm run build` và `npm run preview` trong `frontend`.

## Chạy localhost bằng một lệnh

Dependencies chỉ cần cài lần đầu theo phần trên. Với hệ thống đang có dữ liệu, giữ nguyên `.env`, SQLite, kho ảnh, embedding, tài khoản và model; không chạy lại lệnh tạo khóa hoặc bootstrap admin đã tồn tại.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'D:\AI FACE\start-campuscheck-local.ps1'
```

Mở [CampusCheck trên localhost](http://localhost:5173). Script dùng Vite trên `127.0.0.1:5173`, FastAPI trên `127.0.0.1:8000`; browser gọi `/api` qua proxy Vite sẵn có. HTTP localhost dùng được camera laptop khi trình duyệt được cấp quyền. Không cần hostname, DNS, tài khoản dịch vụ hoặc token ngoài ứng dụng.

Script chỉ đặt origin, cookie HTTP local và cổng trong môi trường các tiến trình con; `.env` được giữ nguyên. Nó bỏ cấu hình HTTPS/hostname ngoài khỏi lượt chạy local để tránh cấu hình môi trường cũ gây lỗi. Mật khẩu, mã hóa ảnh/embedding và phân quyền vẫn hoạt động.

Kiểm tra trước mà chưa chạy server:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'D:\AI FACE\start-campuscheck-local.ps1' -CheckOnly
```

Dừng bằng Ctrl+C hoặc từ PowerShell khác:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'D:\AI FACE\stop-campuscheck-local.ps1'
```

Script chỉ dừng PID khớp đúng thời điểm tạo và executable của lượt chạy, không dừng chương trình khác. Backend hoàn tất request đang xử lý trước khi thoát; log/registry riêng nằm trong `.campuscheck-local/`, bị Git bỏ qua. Không có access log chứa request ảnh. Nếu cổng bận, dừng cửa sổ cũ hoặc truyền hai cổng trống: `-BackendPort 18000 -FrontendPort 15173`. Thông báo khởi động sẽ in URL đúng cổng.

Để kiểm tra build frontend:

```powershell
Push-Location 'D:\AI FACE\frontend'
npm run build
Pop-Location
```

Có thể dùng hai cửa sổ FastAPI/Vite riêng theo phần đầu. `npm run dev` và `npm run preview` mặc định chỉ bind loopback. Điện thoại không truy cập máy Windows qua địa chỉ localhost của chính nó; lần dọn dẹp này chỉ phục vụ localhost, chưa triển khai Internet mới.

## Sao lưu cấu hình trước dọn dẹp

Bản sao nguồn/cấu hình cũ, danh sách file và log triển khai được giữ trong `.local-backups/20261118-203827-93b7b99d/`. Thư mục bị Git bỏ qua, Vite chặn truy cập và ACL giới hạn cho user Windows/SYSTEM. `DANH-SACH.md` liệt kê file đã xét trước khi xóa; `manifest.json` ghi checksum để đối chiếu. Không phục hồi cả thư mục lên mã nguồn đang chạy nếu chưa kiểm tra các file riêng cần lấy lại. Database, `.env`, kho ảnh và model không bị chuyển vào thư mục này.

## Đăng ký sinh viên và tham gia lớp

1. Từ trang đăng nhập, chọn **Đăng ký sinh viên** và điền mã, họ tên, email và mật khẩu.
2. Quản trị viên mở **Duyệt tài khoản**, xem MSSV, tên, lớp trong hồ sơ trường (nếu có), email, ngày đăng ký. Mở **Xem chi tiết**, đối chiếu danh tính trực tiếp hoặc qua kênh chính thức rồi **Duyệt tài khoản** hoặc **Từ chối đăng ký**, ghi lý do tùy chọn (3–500 ký tự). Không coi MSSV khớp là bằng chứng danh tính. Có thể chọn tối đa 50 tài khoản trong một yêu cầu duyệt hàng loạt; giao diện chọn theo trang 20 dòng và bắt buộc xác nhận đã xác minh từng người. Một dòng lỗi làm toàn bộ đợt không được lưu. Mỗi quyết định ghi Admin, thời gian, tài khoản, trạng thái và ghi chú trong lịch sử chi tiết.
3. Sau khi Admin duyệt ACTIVE, sinh viên đăng nhập ngay bằng email và mật khẩu đã đăng ký, **không có bước nhập mã kích hoạt**. Tại **Kiểm tra trạng thái đăng ký** (`/trang-thai-dang-ky`), nhập email/mật khẩu để xem chờ duyệt, hoạt động, từ chối và lý do; không công khai lý do chỉ qua MSSV/email. Mã và endpoint kích hoạt cũ đã ngừng hoạt động (HTTP 410), đường dẫn `/kich-hoat` mở trang kiểm tra trạng thái. Các tài khoản `pending`/`approved` cũ không tự ACTIVE. Tài khoản Admin, tài khoản đang hoạt động và mật khẩu cũ giữ nguyên. MSSV/email trùng đăng ký chưa bị từ chối được chặn dưới transaction; xung đột MSSV tồn tại từ trước vẫn giữ dữ liệu và cảnh báo Admin, không tự hợp nhất.
4. Hồ sơ đã có lớp giữ nguyên lớp chính. Sinh viên chưa có lớp chọn ngành, khóa và lớp trong **Lớp của tôi** để gửi yêu cầu. Duyệt tài khoản không tự đăng ký khuôn mặt hoặc tự thêm lớp.
5. Quản trị viên hoặc giảng viên phụ trách lớp duyệt tại **Yêu cầu vào lớp**.

### Sinh viên tự đăng ký khuôn mặt — cập nhật ngày 20/11/2026

Luồng tự đăng ký khuôn mặt đã được triển khai Railway; xem trạng thái và giới hạn kiểm chứng trong [DEPLOYMENT.md](DEPLOYMENT.md). **Bản khắc phục bảo mật và cập nhật 1–5 ảnh đã triển khai Railway; bằng chứng mới nhất nằm đầu DEPLOYMENT.md.** Không nhập dữ liệu người thật vào demo cloud để thử. Local dùng `start-campuscheck-local.ps1`; backend tự migration bổ sung bảng review/approval/event và `account_review_events`, không thay khóa, không reset database. Backup trước sửa nằm trong `.local-backups/`, được bảo vệ cho tài khoản chạy, Administrators và SYSTEM. Database hiện có không bị reset/migration trong đợt khắc phục này; kiểm thử ghi dữ liệu dùng SQLite riêng. Xem [SECURITY_AUDIT.md](SECURITY_AUDIT.md) và [security-setup.md](docs/security-setup.md) về ACL, backup v2/restore và giới hạn PAD.

Sinh viên ACTIVE mở **Đăng ký khuôn mặt**, đọc chính sách và đồng ý, chọn/chụp 1–5 ảnh rồi gửi. **Mở camera** hỗ trợ getUserMedia trên HTTPS/localhost; smartphone có thể chọn **Chụp ảnh** từ thiết bị. Camera dừng khi đóng form, bỏ đồng ý hoặc gửi xong. Ảnh chỉ phục vụ đăng ký, không dùng điểm danh bằng upload. **Xử lý đăng ký** kiểm tra YuNet/SFace và gửi candidate chờ admin duyệt, không báo đăng ký thành công nếu AI trả lỗi.

Admin mở **Duyệt khuôn mặt**, tìm MSSV/họ tên/mã lớp, lọc lớp/trạng thái, xem ảnh/ngày đăng ký/cảnh báo/nhật ký, xác minh trực tiếp rồi duyệt hoặc từ chối. Có **Xóa ảnh** và **Xóa toàn bộ hồ sơ khuôn mặt**, đều xác nhận trước xóa. Thay/xóa một ảnh vô hiệu hóa candidate và embedding đã duyệt; xử lý và duyệt lại ảnh còn lại trước khi nhận diện. Xóa toàn bộ rút đồng ý và giữ nguyên tài khoản/lớp/lịch sử điểm danh. Upload kiểm tra toàn bộ bộ ảnh qua YuNet/SFace trước khi lưu mã hóa; chưa tự phê duyệt. Embedding duyệt có hạn 180 ngày, ảnh/candidate 30 ngày. Hồ sơ cũ không tự duyệt. Cảnh báo trùng tối đa 2.000 hồ sơ cùng model không phải kết luận gian lận hoặc liveness. Thay đổi 1–5 ảnh/xóa đã triển khai cloud; các kiểm thử xóa/upload thành công dùng dữ liệu tổng hợp local, không phá dữ liệu production.

Sinh viên có thể **Rút đồng ý và xóa dữ liệu**; backend xóa ngay ảnh/candidate/approval, admin ghi nhận yêu cầu xóa. Điểm danh thủ công và lịch sử vẫn giữ. Chỉ sinh viên sở hữu hồ sơ và admin được xem ảnh; teacher không được tải/xem/xóa ảnh hoặc duyệt khuôn mặt. Xem [phạm vi bảo mật, kiểm thử và điều kiện dùng dữ liệu thật](docs/security-setup.md).

## Quản lý hồ sơ và ảnh đăng ký

1. Đăng nhập quản trị. Vào **Lớp sinh hoạt → Danh mục đào tạo** để tạo ngành, khóa tuyển sinh và môn. Tạo lớp theo ngành và khóa, sau đó gán môn và quản lý các buổi của từng môn.
2. Mở danh sách **Sinh viên** của một lớp để xem tổng số, tìm theo tên hoặc mã, và thêm trực tiếp vào lớp. Từ trang **Sinh viên** cũng có thể tạo hồ sơ và chọn lớp chính. Dùng **Chuyển lớp** để chọn lớp mới và xác nhận, lịch sử điểm danh được giữ. Với dữ liệu cũ, dùng bộ lọc **Cần chọn lớp chính** để xử lý hồ sơ chưa có lớp hoặc từng ghi danh nhiều lớp.
3. Khi người được chụp đã đồng ý, chọn 1–5 ảnh JPEG, PNG hoặc WEBP, xác nhận đồng ý rồi tải lên. Trên smartphone, **Chụp ảnh** dùng camera của thiết bị nếu trình duyệt hỗ trợ. **Chọn ảnh để tải** mở bộ chọn tệp. Mỗi ảnh tối đa 5 MiB và 25 megapixel. Hồ sơ có ít nhất 1 ảnh hiển thị **Chờ AI xử lý**. Có thể thay hoặc xóa từng ảnh.

**Xóa dữ liệu đăng ký** xóa nhóm ảnh và embedding liên quan nếu có. Backend lưu ảnh đã bỏ metadata trong kho riêng cạnh SQLite và mã hóa bằng `FACE_DATA_KEY`. Ảnh cũ trong kho được chuẩn hóa và mã hóa tự động khi backend khởi động với khóa cấu hình. Bản sao lưu chứa ảnh cũ cần được bảo vệ riêng.

**Nhập Excel** đọc trang tính đầu tiên của tệp `.xlsx` tối đa 2 MiB và 1.000 dòng. Dòng 1 cần `student_code`, `full_name`, `major`, `cohort`, `class_code` theo thứ tự tùy ý. Ngành và khóa nhận mã hoặc tên đã có. Định dạng mã sinh viên dưới dạng văn bản để giữ số 0 đầu. Xem trước báo lỗi theo số dòng Excel. Khi toàn bộ dòng hợp lệ, bấm **Xác nhận nhập** để lưu cùng lúc. Nếu mở import từ một lớp, mọi dòng phải thuộc lớp đó. Đăng ký ảnh thực hiện riêng sau khi sinh viên đồng ý.

## Demo AI Giai đoạn 4

1. Cài phụ thuộc AI và xác minh hai tệp ONNX bằng lệnh trong phần cài đặt. Có thể cấu hình `FACE_DETECTOR_PATH` và `FACE_RECOGNIZER_PATH` tới các tệp đã xác minh. Xem [hướng dẫn AI Engine](ai_engine/README.md).
2. Dùng tài khoản quản trị và khóa `FACE_DATA_KEY` đã thiết lập. Tại hồ sơ sinh viên, thêm 1–5 ảnh có đồng ý rồi chọn **Xử lý đăng ký**. Sau khi thành công có thể chọn **Đăng ký lại** hoặc xóa toàn bộ dữ liệu.
3. Vào **Điểm danh → Kiểm thử frame cho quản trị viên**, chọn lớp và một JPEG để xem kết quả. Đây là kiểm thử từng frame trong bộ nhớ, kết quả không ghi vào điểm danh.

Để bật bài kiểm thử nhận diện người thật, đặt `CAMPUSCHECK_FACE_TEST_DIR` tới thư mục thử nghiệm riêng chứa `member/enroll/` và `outside/enroll/` (mỗi thư mục 1–5 ảnh có đồng ý), cùng `member/probe.jpg`, `outside/probe.jpg` và `unknown/probe.jpg`. Dùng ba người khác nhau và ảnh probe tách biệt khỏi ảnh đăng ký.

## Demo điểm danh Giai đoạn 5

1. Gán môn cho lớp, thêm sinh viên và hoàn tất đăng ký khuôn mặt như trên. Vào **Điểm danh**, chọn ngành, khóa, lớp và môn. Tạo buổi với giờ bắt đầu, số phút cho phép đến trễ và cửa sổ nhận diện ổn định.
2. Xác nhận sự đồng ý sử dụng camera, bấm **Bắt đầu** và cấp quyền trình duyệt. Tạm dừng khi cần ngắt camera, rồi tiếp tục hoặc kết thúc để duyệt. Nếu camera không khả dụng, dùng **Xác nhận thủ công** để mở danh sách duyệt.
3. Kiểm tra các đề xuất và xử lý mọi dòng chờ duyệt. Chọn **Xác nhận và lưu**. Vào **Lịch sử** để xem số lượng theo trạng thái, chi tiết buổi, nhật ký và tải CSV.

## Kiểm thử và xử lý sự cố

Kiểm tra sau dọn dẹp ngày 18/11/2026: frontend build đạt; backend 20 đạt/1 bỏ qua; AI 84 đạt/1 bỏ qua. Test Vite localhost/proxy/quyền đọc tệp riêng, quản lý tiến trình và luồng đăng nhập–camera tổng hợp–xác nhận điểm danh–đăng xuất đạt trên SQLite tạm. Checksum `.env`, database, kho ảnh và model hiện có giữ nguyên. Chưa đánh giá camera vật lý hoặc nhận diện người thật với bộ ảnh được phép sử dụng.

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-test.txt
# Separate processes keep module-level settings isolated between test fixtures.
.\.venv\Scripts\python.exe -m unittest backend.tests.test_face_security -v
.\.venv\Scripts\python.exe -m unittest backend.tests.test_production -v
.\.venv\Scripts\python.exe -m pytest backend/tests/test_dashboard_analytics.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_student_deletion.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_remote_vision.py -q
.\.venv\Scripts\python.exe -m pytest backend/tests/test_mobile_face_upload.py -q
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/tests/Local.Process.Tests.ps1
Push-Location frontend
node tests/local-config.mjs
Pop-Location
.\.venv\Scripts\python.exe -m pytest ai_engine/tests -ra
.\.venv\Scripts\python.exe -m ai_engine.benchmark --frames 25 --candidates 300
```

- **Chưa có tài khoản quản trị** · Chạy bootstrap trong PowerShell tại thư mục dự án. Kiểm tra `DATABASE_PATH` trỏ cùng SQLite mà FastAPI đang dùng. Nếu lệnh báo đã có quản trị, đăng nhập bằng tài khoản hiện có.
- **AI chưa sẵn sàng** · Cài `ai_engine/requirements.txt`, xác minh ONNX bằng lệnh `fetch_models`, kiểm tra các đường dẫn trong `.env` và khởi động lại backend.
- **Camera không kết nối** · Kiểm tra quyền camera, origin HTTPS, chứng chỉ được thiết bị tin cậy và cấu hình proxy. Thử localhost trên laptop. Có thể xác nhận thủ công để tiếp tục nghiệp vụ.
- **Cổng đã được dùng** · Xác định tiến trình đang chiếm cổng. Nếu dùng cổng khác, đồng bộ `API_PROXY_TARGET`, `CORS_ORIGINS` và URL frontend.

## Nộp và trình diễn

- [Báo cáo tiểu luận](docs/report/Bao-cao-CampusCheck.docx)
- [Slide thuyết trình](docs/report/Thuyet-trinh-CampusCheck.pptx)
- [Kịch bản demo 6 phút 30 giây](docs/report/Kich-ban-demo.md)
- [Kết quả kiểm thử và danh sách bàn giao](docs/report/Kiem-thu-va-ban-giao.md)

Gói nộp dùng `.env.example` và cơ sở dữ liệu khởi tạo tại máy người chạy. Giữ `.env`, SQLite thực tế, kho ảnh, embedding và khóa riêng ngoài gói chia sẻ. Tải và xác minh lại trọng số ở máy demo.

## Tài liệu

- [Kiến trúc và cơ sở dữ liệu](docs/architecture.md)
- [Hợp đồng Python cho Claude Code](shared/ai_contract.md)
- [Cấu hình môi trường](.env.example)
- [Lịch sử phiên bản CampusCheck 2.0](CHANGELOG.md)
- [Design System & Component Guide (CampusCheck 2.0)](docs/ui/design-system.md)
- [Báo cáo nghiệm thu Phase 05 & Release Gate](docs/ui/phase-05-acceptance.md)
- [Hướng dẫn triển khai Railway](docs/deployment/railway-deployment.md)
- [Kế hoạch sao lưu và Rollback](docs/deployment/rollback-plan.md)
- [Checklist kiểm chứng hậu triển khai](docs/deployment/production-verification.md)
