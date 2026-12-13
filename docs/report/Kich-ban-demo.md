# Kịch bản demo CampusCheck

Thời lượng trình bày **6 phút 30 giây**. Dùng một cơ sở dữ liệu demo cục bộ và tài khoản được tạo trước. Các mã minh họa như `DEMO-K26`, `WEB101` và `SV-DEMO-01` không đại diện cho người học thật.

## Chuẩn bị trước buổi trình bày

- Làm theo [README Windows](../../README.md), mở CampusCheck và kiểm tra **API hoạt động**, **AI sẵn sàng**.
- Tạo ngành, khóa, lớp `DEMO-K26`, môn `WEB101` và gán môn cho lớp. Tạo một giảng viên được phân công lớp đó. Dùng tài khoản admin khi cần mở hồ sơ đăng ký ảnh.
- Chuẩn bị hai hồ sơ trong lớp. Chỉ đăng ký khuôn mặt của người tình nguyện sau khi đã có sự đồng ý. Dùng ba ảnh riêng, rõ và có góc chụp khác nhau. Giữ ảnh, database demo có dữ liệu khuôn mặt và kết quả chứa định danh ngoài gói nộp.
- Diễn tập trên đúng thiết bị, trình duyệt và mạng sẽ dùng. Thử laptop qua localhost trước. Nếu dùng smartphone, kiểm tra chứng chỉ HTTPS được chính điện thoại tin cậy và cấp quyền camera.
- Tạo buổi bắt đầu tại giờ hiện tại hoặc dùng buổi chuẩn bị sẵn. Đặt khoảng đi muộn và cửa sổ nhận diện theo yêu cầu trình diễn. Giữ thêm một buổi mới để diễn tập dự phòng.

## Trình tự 6 phút 30 giây

| Mốc | Thao tác | Nội dung trình bày |
| --- | --- | --- |
| 0:00–0:45 | Đăng nhập admin hoặc giảng viên được phân công và mở Tổng quan. | Chỉ vị trí kiểm tra API và mô hình, cùng tỷ lệ tính từ các lần điểm danh đã xác nhận. |
| 0:45–1:35 | Mở lớp `DEMO-K26`, chọn môn `WEB101` và mở hoặc tạo buổi. | Giải thích cặp lớp–môn và giới hạn quyền giảng viên. |
| 1:35–2:30 | Dùng admin mở hồ sơ tình nguyện viên. Kiểm tra số ảnh và trạng thái đăng ký. | Nếu đã chuẩn bị ảnh có đồng ý, có thể chọn **Xử lý đăng ký** trước khi mở camera. Dữ liệu sinh trắc giữ ở máy demo. |
| 2:30–4:00 | Vào buổi, xác nhận điều kiện đồng ý, bấm **Bắt đầu** và cấp quyền camera. Cho tình nguyện viên vào khung. | Chỉ vào hộp bao và đề xuất sau khi có ít nhất ba frame khớp. Nếu màn hình trả Unknown hoặc chưa có đề xuất, trình bày đúng trạng thái đang thấy. |
| 4:00–5:20 | Bấm **Kết thúc**. Đối chiếu danh sách, xác định các dòng Pending và chọn **Xác nhận và lưu**. | Phân biệt kết quả đề xuất với kết quả chính thức. Cho thấy một sinh viên có một kết quả trong buổi. |
| 5:20–6:30 | Mở **Lịch sử**, xem buổi, xuất CSV và quay lại **Tổng quan**. | Đọc số liệu đã xác nhận. Nếu cần minh họa CSV trước lớp, dùng buổi chỉ chứa hồ sơ tổng hợp. |

## Phương án dự phòng

| Sự cố | Cách tiếp tục |
| --- | --- |
| Camera bị từ chối hoặc điện thoại báo trang không an toàn | Kiểm tra quyền trình duyệt. Nếu chứng chỉ LAN chưa sẵn sàng, chuyển sang webcam laptop qua localhost. |
| Mô hình hoặc thiết bị vẫn lỗi | Nêu rõ **phần nhận diện trực tiếp chưa thể thực hiện trong buổi demo**. Từ trạng thái sẵn sàng chọn **Xác nhận thủ công**. Nếu đã bật camera, bấm **Kết thúc** để chuyển sang duyệt. Tự xác nhận từng dòng, lưu, xem lịch sử và xuất CSV. |
| Không có tình nguyện viên hoặc hồ sơ có đồng ý | Trình diễn chức năng thủ công với hồ sơ tổng hợp. Có thể mở trạng thái mô hình và luồng upload, giữ kết quả độ chính xác ở mức chưa đánh giá. |
| Mất mạng trong khi điểm danh | Chờ thông báo kết nối lại. Nếu không phục hồi trong thời gian demo, dùng thao tác duyệt sau khi kết nối lại hoặc chuyển sang buổi demo localhost đã chuẩn bị. |

Chỉ trình bày nhận diện trực tiếp khi camera đang thu trong buổi. Ảnh chụp giao diện trong báo cáo minh họa bố cục và thao tác quản lý. Sau buổi, xử lý dữ liệu khuôn mặt của tình nguyện viên theo thỏa thuận đồng ý, gồm xóa ảnh và embedding qua chức năng quản trị khi cần.
