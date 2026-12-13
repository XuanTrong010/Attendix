# Hướng dẫn sử dụng Attendix Remote Vision V2

## 1. Dành cho Giảng viên (Máy tính điều khiển)

### Bước 1 — Mở phiên điểm danh & Tạo mã ghép nối
1. Đăng nhập Attendix bằng tài khoản Giảng viên/Admin và mở trang **Điểm danh** (`Obsidian AI Command Center`) cho buổi học đang diễn ra.
2. Tại thanh điều khiển dưới khung hình camera, bấm **Ghép nối QR** (hoặc chọn tab **Camera từ xa**).
3. Bấm **Tạo mã QR & Mã ghép nối**. Hệ thống sẽ sinh **mã QR** và **mã kết nối 6 chữ số** có hiệu lực trong **5 phút** (chỉ dùng một lần).

### Bước 2 — Phê duyệt thiết bị
1. Khi điện thoại quét QR hoặc nhập mã 6 chữ số, thẻ **Yêu cầu phê duyệt thiết bị** sẽ tự động xuất hiện trên màn hình giảng viên.
2. Kiểm tra kỹ tên thiết bị hiển thị (chỉ chấp nhận nếu đúng là thiết bị của bạn vừa quét/nhập mã), sau đó bấm **Chấp nhận thiết bị** (hoặc **Từ chối** nếu không phải thiết bị của bạn).

### Bước 3 — Bắt đầu điểm danh AI bằng Camera từ xa
1. Sau khi người cầm điện thoại bật camera, hình ảnh trực tiếp sẽ xuất hiện trong khung camera của Command Center.
2. Tick xác nhận khu vực camera và bấm **Bắt đầu điểm danh** như bình thường — AI nhận diện khuôn mặt, thanh tiến độ, danh sách sinh viên và âm thanh **Modern Success Chime** hoạt động hoàn toàn đồng nhất.
3. Có thể bấm **Đổi camera** để chuyển camera trước/sau của điện thoại từ xa hoặc bấm **Ngắt kết nối** bất cứ lúc nào. Khi kết thúc buổi điểm danh, kết nối camera từ xa sẽ tự động bị thu hồi ngay lập tức.

---

## 2. Dành cho Thiết bị gửi camera (Điện thoại / Máy tính bảng / Laptop)

### Bước 1 — Tham gia phiên ghép nối
- **Cách 1 (Quét QR):** Mở ứng dụng Camera trên điện thoại và quét mã QR trên màn hình giảng viên để mở trực tiếp trang `Attendix Remote Vision`.
- **Cách 2 (Nhập mã 6 chữ số):** Mở đường dẫn `/remote-camera/join` trên trình duyệt (Safari trên iPhone, Chrome trên Android), nhập **mã 6 chữ số** và đặt tên thiết bị (ví dụ: *iPhone giảng viên*), rồi bấm **Gửi yêu cầu ghép nối**.

### Bước 2 — Chờ phê duyệt & Xác nhận bật camera
1. Màn hình hiển thị trạng thái **Đang chờ phê duyệt** — camera **chưa được bật** ở bước này.
2. Khi giảng viên bấm **Chấp nhận thiết bị**, màn hình chuyển sang **Sẵn sàng truyền camera**.
3. Đọc rõ thông báo (*chỉ truyền video, không thu âm, không tự động lưu video*), tick ô **Tôi đồng ý bật camera và truyền video trực tiếp tới phiên điểm danh này**, rồi bấm **Bật camera & Bắt đầu truyền** và cấp quyền Camera cho trình duyệt.

### Bước 3 — Trong khi truyền & Ngắt kết nối
- Giữ trình duyệt ở màn hình chính để hình ảnh không bị hệ điều hành tạm dừng (khuyến nghị giữ màn hình sáng).
- Có thể bấm **Đổi camera** (trước/sau) ngay trên điện thoại hoặc bấm **Ngắt kết nối** để dừng truyền video và tắt camera ngay lập tức.

---

## 3. Khắc phục sự cố nhanh
| Hiện tượng | Nguyên nhân & Cách xử lý |
| :--- | :--- |
| Không thấy nút **Camera từ xa / Ghép nối QR** | Tính năng đang tắt trên máy chủ (`REMOTE_VISION_ENABLED=false`). Liên hệ quản trị viên hệ thống. |
| Thông báo *Mã ghép nối đã được sử dụng hoặc hết hạn* | Mỗi mã chỉ dùng một lần trong 5 phút. Bấm **Tạo mã mới** trên màn hình giảng viên. |
| Thông báo *Chỉ STUN (cùng mạng Wi-Fi)* và không hiện hình khi dùng 4G | Máy chủ chưa cấu hình TURN relay. Hãy kết nối điện thoại vào cùng mạng Wi-Fi với máy giảng viên hoặc yêu cầu quản trị viên cấu hình `REMOTE_VISION_TURN_*`. |
| Trình duyệt không cho bật camera | Cần truy cập qua `HTTPS` và cấp quyền Camera trong cài đặt trình duyệt (Safari/Chrome). |
