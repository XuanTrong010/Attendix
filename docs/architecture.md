# Kiến trúc CampusCheck

`frontend/src/` chứa layout, component UI dùng chung và các trang. Sinh viên, lớp học, ghi danh, ảnh đăng ký, điểm danh và lịch sử gọi API qua proxy Vite. Ảnh đăng ký xem trước dùng object URL, được giải phóng khi đổi ảnh hoặc rời trang. Trạng thái API trên topbar gọi `GET /api/health`. Health trả HTTP 200 khi SQLite sẵn sàng hoặc HTTP 503 nếu truy vấn thất bại.

`backend/app/` chứa cấu hình, kết nối SQLAlchemy, model, router, schema phản hồi và service. FastAPI khởi tạo và nâng cấp schema trong lifespan.

| Bảng | Khóa và quan hệ |
| --- | --- |
| `majors`, `cohorts`, `subjects` | Danh mục ngành, khóa tuyển sinh và môn học, mã duy nhất trong mỗi danh mục |
| `students` | Mã sinh viên duy nhất, `class_id` là lớp chính. API yêu cầu lớp chính khi tạo hoặc sửa, cột cho phép NULL cho dữ liệu cũ cần phân lớp |
| `classes` | Mã lớp sinh hoạt duy nhất, khóa ngoại đến ngành và khóa |
| `class_subjects` | Khóa chính ghép lớp–môn |
| `enrollments` | Liên kết cũ giữ để đối soát và không tham gia xác định lớp hiện hành |
| `face_profiles` | FK duy nhất đến sinh viên, embedding dạng BLOB theo hợp đồng và phiên bản mô hình |
| `face_images` | FK đến sinh viên, tên lưu ngẫu nhiên duy nhất, định dạng/kích thước, thời điểm xác nhận đồng ý và trạng thái `pending_ai` |
| `face_registration_failures` | Lỗi xử lý AI gần nhất theo sinh viên, có thể chỉ tới thứ tự ảnh |
| `attendance_sessions` | Khóa ngoại ghép đến cặp lớp–môn, duy nhất theo cặp và giờ bắt đầu, trạng thái `open` hoặc `closed` |
| `attendance_records` | FK đến sinh viên và buổi, duy nhất theo cặp. Trạng thái `present`, `absent`, `late`, `excused`. Phương thức `manual` hoặc `face` |
| `attendance_runs` | Trạng thái luồng camera, cửa sổ ổn định, thời gian cho phép trễ và phiên bản kết quả theo buổi |
| `attendance_participants` | Danh sách duyệt theo cặp buổi–sinh viên, mốc nhận diện và trạng thái đề xuất |
| `attendance_changes` | Nhật ký xác nhận hoặc sửa trạng thái, người thực hiện và thời gian |
| `accounts`, `teacher_classes` | Tài khoản, trạng thái xác minh, hash mật khẩu và lớp được phân công |
| `class_join_requests` | Yêu cầu vào lớp, duy nhất một yêu cầu chờ cho mỗi sinh viên, có người duyệt |

SQLite tạo timestamp theo UTC và API chuẩn hóa `starts_at` về UTC. Khóa ngoại bật trên từng kết nối. Camera chỉ xét sinh viên có `students.class_id` bằng lớp của cặp lớp–môn đã chọn. Hồ sơ khuôn mặt gắn với sinh viên và dùng chung cho mọi môn.

Migration chạy trong một giao dịch và kiểm tra khóa ngoại trước khi commit. Lớp/buổi cũ được đưa vào danh mục chưa phân loại khi thiếu ngành, khóa hoặc môn. Sinh viên có đúng một liên kết cũ được gán lớp chính. Với nhiều liên kết, quản trị viên chọn lớp chính trong hồ sơ hoặc danh sách lớp. Mã định danh buổi, kết quả, ảnh, embedding và mọi liên kết cũ được giữ. Các thao tác xóa bị chặn khi có lịch sử tham chiếu cần giữ.

## API quản lý

| Phương thức và đường dẫn dưới `/api` | Mục đích |
| --- | --- |
| POST `/auth/login`, GET `/auth/session`, POST `/auth/logout` | Đăng nhập, kiểm tra phiên và thu hồi phiên |
| GET `/auth/profile`, PUT `/auth/password` | Xem hồ sơ của phiên hiện tại và đổi mật khẩu có xác minh mật khẩu cũ |
| GET `/auth/status`, POST `/auth/register`, POST `/auth/activate` | Trạng thái khởi tạo và luồng đăng ký sinh viên |
| `/accounts/teachers`, `/accounts/registrations` | Quản lý giảng viên và xác minh sinh viên, dành cho quản trị |
| `/accounts/student`, `/accounts/class-requests` | Hồ sơ và yêu cầu của sinh viên, hàng đợi duyệt theo quyền lớp |
| GET, POST `/students` | Danh sách theo `q`, `class_id`, `unassigned`, phân trang và tạo sinh viên |
| GET `/dashboard`, GET `/health/ai` | Thống kê theo quyền điểm danh và trạng thái khởi tạo mô hình dành cho quản trị hoặc giảng viên |
| GET, PUT, DELETE `/students/{id}` | Chi tiết, sửa và xóa hồ sơ. Sửa và xóa dành cho quản trị |
| POST `/students/{id}/transfer` | Chuyển lớp chính có đối chiếu lớp cũ |
| POST `/students/import/preview` và `/students/import/confirm` | Kiểm tra Excel, cấp mã xem trước và nhập trong một giao dịch |
| GET/POST và PUT/DELETE theo ID tại `/majors`, `/cohorts`, `/subjects` | Danh mục đào tạo |
| GET, POST `/classes` | Lọc lớp theo ngành và khóa, đếm sinh viên và môn, tạo lớp |
| GET, PUT, DELETE `/classes/{id}` | Chi tiết, sửa và xóa lớp |
| GET, POST `/classes/{id}/enrollments` | Danh sách lớp chính có tìm kiếm và gán lớp cho sinh viên chưa có lớp chính |
| GET, POST `/classes/{id}/subjects`, DELETE `/classes/{id}/subjects/{subject_id}` | Quản lý môn của lớp |
| GET `/classes/{id}/subjects/{subject_id}/sessions` | Danh sách buổi của cặp lớp–môn |
| POST `/classes/{id}/sessions`, PUT và DELETE `/classes/{id}/sessions/{session_id}` | Quản lý thông tin buổi |
| GET, POST, DELETE `/students/{id}/face-images` | Danh sách metadata, tải nhóm ảnh và xóa dữ liệu đăng ký |
| GET, PUT, DELETE `/students/{id}/face-images/{image_id}` | Xem, thay và xóa ảnh |
| GET, POST `/students/{id}/face-registration` | Xem trạng thái hoặc xử lý 3–5 ảnh đã có xác nhận đồng ý |
| POST `/classes/{id}/face-recognition/test` | Xử lý một JPEG trong bộ nhớ trong phạm vi lớp |

Danh sách trả `items`, `total` và có `page`, `page_size` khi phân trang. Tạo tài nguyên trả 201. Xóa trả 204. Lỗi trả `error.code`, `error.message` và tùy trường hợp `error.fields`. API trả 409 khi dữ liệu trùng hoặc bản ghi đang được tham chiếu. Chuyển lớp cập nhật `students.class_id` sau khi đối chiếu `from_class_id` và giữ các kết quả đã lưu.

Import chỉ tạo hồ sơ sinh viên và lớp chính. Token xem trước gắn với tài khoản, nội dung tệp, phạm vi lớp và hết hạn sau 10 phút. Xác nhận kiểm tra lại dữ liệu trong giao dịch ghi, vì vậy một dòng lỗi sẽ chặn cả lô. Ảnh và embedding nằm trong luồng đăng ký riêng.

## Lưu ảnh đăng ký

API quản lý yêu cầu phiên có quyền phù hợp. Giảng viên quản lý lớp theo phân công và duyệt yêu cầu tham gia trong phạm vi lớp. Chỉ quản trị viên quản lý cấu hình đào tạo, sửa thông tin cá nhân và truy cập dữ liệu khuôn mặt. Mật khẩu dùng hash scrypt với salt riêng. Phiên trong bộ nhớ hết hạn sau 8 giờ, dùng cookie HttpOnly và SameSite Strict, kiểm tra trạng thái tài khoản và phiên bản thông tin đăng nhập trên mỗi yêu cầu. Backend kiểm tra origin cho thao tác ghi, giới hạn kích thước request và tần suất đăng nhập, gọi API, nhập Excel và sửa ảnh.

Upload và thay ảnh dùng `multipart/form-data`, `consent=true` và trường `files`. Giao diện nêu mục đích sử dụng và backend ghi thời điểm xác nhận. Parser giới hạn tệp trong bộ nhớ. Backend xác minh định dạng thực, áp dụng hướng EXIF rồi mã hóa ảnh đã bỏ metadata bằng AES-256-GCM với nonce ngẫu nhiên và `FACE_DATA_KEY`. Xem ảnh qua ID sinh viên và ID ảnh, giải mã trong bộ nhớ và trả `Cache-Control: private, no-store`.

Các thay đổi ảnh dùng giao dịch ghi SQLite. Tệp cũ được đổi tên tạm khi xóa hoặc thay. Khởi động lại đối soát tệp dang dở và mã hóa ảnh cũ trong kho. Xóa dữ liệu đăng ký thu hồi cả ảnh lẫn embedding nếu có. Sao lưu SQLite và kho ảnh khi máy chủ đã dừng, lưu khóa tách riêng.

[Hợp đồng AI v2](../shared/ai_contract.md) mô tả cách tạo embedding từ 3–5 ảnh. API AI dành cho quản trị viên. Backend giữ ảnh đăng ký, đánh dấu lỗi theo ảnh, và mã hóa vector float32 bằng `FaceCipher.encrypt_embedding` sau khi xác minh. Mọi thay đổi bộ ảnh hủy hiệu lực hồ sơ trước đó. Kiểm thử frame giải mã embedding hợp lệ của lớp trong bộ nhớ, rồi kiểm tra lại lớp chính trước khi trả danh tính. Kết quả kiểm thử không ghi vào dữ liệu điểm danh.

## Camera và kết quả điểm danh

Các tuyến `/api/attendance` kiểm tra quyền lớp trên từng yêu cầu. Camera gửi từng JPEG khi buổi đang chạy và giữ tối đa một yêu cầu chờ. Backend giới hạn kích thước, thời gian xử lý và tần suất. Frame và embedding giải mã chỉ dùng trong bộ nhớ. Ba frame khác nhau khớp ổn định trong cửa sổ sẽ tạo đề xuất dựa vào giờ máy chủ. Khi tạm dừng, hệ thống hủy lượt nhận diện dở và giữ đề xuất ổn định.

Khi kết thúc, người có quyền duyệt cả danh sách rồi xác nhận lưu. Phiên bản kết quả ngăn ghi đè khi hai người duyệt đồng thời. Gửi lại cùng kết quả không sinh bản ghi hoặc nhật ký lặp. Lịch sử và CSV lấy dữ liệu đã lưu trong phạm vi lớp được cấp quyền.

Dashboard tính chỉ số trên SQLite và sử dụng cùng phạm vi lớp với điểm danh. Tỷ lệ chuyên cần lấy số lượt có mặt và đi muộn chia cho số lượt đã xác nhận sau khi bỏ vắng có phép. Khi mẫu số bằng 0, giao diện hiển thị chưa có dữ liệu. Trạng thái AI kiểm tra khởi tạo YuNet/SFace mà không gửi hoặc lưu ảnh, độc lập với kiểm tra SQLite của API.
