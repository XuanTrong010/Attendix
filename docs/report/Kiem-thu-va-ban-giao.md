# Kiểm thử và bàn giao CampusCheck

| Hạng mục | Trạng thái bàn giao |
| --- | --- |
| Bootstrap admin, kích hoạt, đăng nhập, đăng xuất, đổi mật khẩu và quyền ba vai trò | Đã kiểm thử backend và trình duyệt với cơ sở dữ liệu tạm. |
| Quản lý ngành, khóa, lớp, môn, sinh viên, Excel và duyệt vào lớp | Đã kiểm thử backend, luồng lớp và môn mở được trên trình duyệt. |
| Kiểm tra 3–5 ảnh, mã hóa, xóa ảnh và embedding, lọc hồ sơ theo lớp | Đã kiểm thử các giới hạn, trạng thái lỗi và dữ liệu kiểm thử không sinh trắc. Đăng ký và đối sánh đầu cuối bằng người thật chờ dữ liệu có đồng ý. |
| Camera và API AI | Chrome camera ảo qua HTTPS localhost gửi JPEG không có mặt tới YuNet/SFace thật. Cơ chế đối sánh và tính ổn định được kiểm thử riêng. |
| Bốn trạng thái chính thức, ngăn trùng, lịch sử, thống kê và CSV | Đã kiểm thử backend và luồng giao diện chính. |
| Dashboard, menu, trạng thái trống/lỗi và responsive | Chrome đã kiểm tra 320–1440 px. |
| Build và môi trường dự án | Frontend build thành công cả ở bản làm việc lẫn sau khi cài sạch từ gói nộp. Backend 17 đạt, 1 bỏ qua. AI 84 đạt, 1 bỏ qua. Hai bài bị bỏ qua cần ảnh chân dung hợp lệ. Pip check không phát hiện phụ thuộc bị lỗi. |
| Kiểm tra thiết bị và bộ dữ liệu | Webcam thật và HTTPS LAN trên smartphone chưa xác minh. Precision, recall, false match và Unknown trên người thật **NOT EVALUATED**. |
| Phạm vi nghiên cứu tiếp | Chống giả mạo, nhiều lớp dùng đồng thời và độ trễ đầu cuối với nhiều khuôn mặt chưa đánh giá. |

Benchmark tái lập bằng `python -m ai_engine.benchmark --frames 25 --candidates 300` sau khi cài dự án và tải trọng số. Kết quả lượt đo 800 × 600 dùng JPEG không có mặt đạt trung vị 10,7 ms, p95 11,7 ms. Crop SFace tổng hợp đo riêng đạt trung vị 3,45 ms. Không suy ra độ chính xác từ benchmark thời gian.

Gói nộp chứa mã nguồn, lockfile, mẫu cấu hình, test và tài liệu. Đã kiểm tra bootstrap, đăng nhập, dashboard trống và đăng xuất từ gói nguồn giải nén với SQLite mới. Gói loại SQLite, ảnh hoặc embedding cá nhân, mật khẩu, khóa, chứng chỉ riêng, token, thư mục môi trường và trọng số ONNX. README chỉ dẫn cách kiểm tra và tải đúng hai trọng số từ OpenCV Zoo.
