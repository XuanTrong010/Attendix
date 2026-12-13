# Attendix — bản mã nguồn GitHub độc lập

Mục đích của repository Private `XuanTrong010/Attendix`, nhánh `main`, là giữ đầy đủ mã nguồn có thể dựng lại ứng dụng. Nó không chứa dữ liệu vận hành hoặc lịch sử Git của repository CampusCheck. Thư mục dự án gốc vẫn giữ nguyên lịch sử, các nhánh, remote `origin`, database và khóa hiện có. Commit khởi tạo của Attendix được tạo trong một checkout riêng từ bản chụp nguồn đã lọc, không force-push hoặc viết lại lịch sử CampusCheck.

## Tách biệt Railway đang chạy

Nguồn Railway ghi nhận trong GitHub Deployments là `XuanTrong010/CampusCheck`, nhánh `codex/railway-production`. Mốc remote kiểm tra trước upload: `1e960e65f2f4a8d495999aba4342dfa41fd55dad`, deployment GitHub `8377703589` có trạng thái `success`. Cấu hình live trong Railway Dashboard và billing chưa được xác minh độc lập trong công việc upload này. Không kết nối Attendix với Railway, đổi nhánh source, chỉnh Variables, service, volume, DNS hoặc hostname.

Push `Attendix/main` là lưu trữ mã nguồn, không phải lệnh triển khai CampusCheck. Trước khi cấu hình một nguồn tự deploy hoặc đẩy vào nhánh production cũ phải đánh giá và xin xác nhận riêng. Không giả định Trial còn credit, không tự nâng gói hoặc mua dịch vụ. Giữ URL hiện tại `https://campuscheck-production.up.railway.app/`.

## Tạo bản dựng từ checkout mới trên Windows

```powershell
git clone https://github.com/XuanTrong010/Attendix.git
Set-Location Attendix
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-test.txt
Copy-Item .env.example .env
Push-Location frontend
npm ci
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m ai_engine.fetch_models --directory backend/data/ai-models
```

Chỉ trên **cài đặt trống mới**, khởi tạo Admin và khóa qua lời nhắc ẩn bằng `python -m backend.app.setup_security` và `--face-key`. Khi phục hồi hệ thống cũ phải dùng đúng khóa cũ tương ứng với ciphertext; không sinh khóa thay thế. Dữ liệu SQLite, ảnh và khóa phải được phục hồi qua kênh riêng, không qua repository. Sau khi cấu hình, dùng `start-campuscheck-local.ps1`. Xem README và `docs/security-setup.md` để biết quyền file, tài khoản và mã hóa.

## Chạy kiểm thử cô lập

Một số bộ backend dùng settings/module toàn cục; chạy các nhóm trong **tiến trình Python riêng** để tránh việc import của test này ảnh hưởng database fixture của test khác:

```powershell
.\.venv\Scripts\python.exe -B -m unittest backend.tests.test_face_security
.\.venv\Scripts\python.exe -B -m unittest backend.tests.test_production
.\.venv\Scripts\python.exe -B -m pytest backend/tests/test_dashboard_analytics.py -q
.\.venv\Scripts\python.exe -B -m pytest backend/tests/test_student_deletion.py -q
.\.venv\Scripts\python.exe -B -m pytest backend/tests/test_remote_vision.py -q
.\.venv\Scripts\python.exe -B -m pytest backend/tests/test_mobile_face_upload.py -q
.\.venv\Scripts\python.exe -B -m backend.tests.face_photo_update_tests
.\.venv\Scripts\python.exe -B -m backend.tests.security_remediation_tests
.\.venv\Scripts\python.exe -B -m backend.tests.security_audit_probes
.\.venv\Scripts\python.exe -B -m pytest ai_engine/tests -q -o addopts=
```

Không thay kỳ vọng test chỉ để báo đạt; kết quả chưa chạy/không đạt phải nêu riêng. Không dùng `.env` production hoặc database người dùng làm fixture.

## Dựng lại khi Railway Trial hết hạn

Dockerfile chứa frontend production + FastAPI cùng origin, Python 3.12 và YuNet/SFace CPU; `railway.json` chứa start/healthcheck/một replica. `docker build -t attendix:local .` cần Docker được cài riêng. Không đưa `.env`, dữ liệu hoặc khóa vào build args/image. Các bước deploy và phục hồi cần quyền hosting, volume bền vững và ngân sách được phê duyệt; bản GitHub không kéo dài Trial hoặc sao lưu volume tự động.

Hai trọng số ONNX không đưa vào Git/Git LFS: YuNet 232.589 byte, SFace 38.696.353 byte. `ai_engine/fetch_models.py` tải từ OpenCV Zoo và kiểm SHA-256/kích thước; Docker thực hiện bước này khi build. Không đổi model, thuật toán hoặc threshold để đóng gói. Nếu nguồn tải đổi nội dung, trình tải dừng thay vì chấp nhận model sai hash.

## Dữ liệu được loại trừ

`.env` thật, key/token/hash tài khoản thực, SQLite và sidecar, kho ảnh, vector/embedding, tệp backup/archive, model đã tải, `.venv`/`venv`/`node_modules`, cache/log và khóa SSH không thuộc bản nguồn. Logo SVG là tài sản giao diện; không có ảnh chân dung. Báo cáo Office/PDF xuất sẵn và ZIP cũ có thể có metadata/ảnh nhúng nên chỉ giữ tại máy; tài liệu Markdown kiến trúc, bảo mật, demo và triển khai vẫn được đưa vào repo.

Quét cả lịch sử CampusCheck đang có trước upload, gồm blob và archive lồng; các cảnh báo checksum trong `release-manifest.json` phải được đối chiếu là SHA-256 của nguồn, không bỏ qua chung mọi chuỗi chứa "key". Nếu phát hiện secret thật thì dừng push, thông báo để thu hồi/luân chuyển qua kênh an toàn và xử lý lịch sử bằng quy trình được phê duyệt. Không tự viết lại lịch sử, xóa dữ liệu hoặc xoay khóa mã hóa.
