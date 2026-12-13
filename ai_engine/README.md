# AI Engine — Face Recognition

Module Python cho điểm danh bằng khuôn mặt, triển khai đúng [hợp đồng AI](../shared/ai_contract.md).
YuNet phát hiện khuôn mặt, SFace căn chỉnh và trích xuất embedding 128 chiều, so khớp bằng
cosine similarity. Chạy trên CPU, không huấn luyện lại mô hình.

## Cài đặt

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\ai_engine\requirements.txt
.\.venv\Scripts\python.exe -m ai_engine.fetch_models   # tải YuNet + SFace vào ai_engine/models
```

Nếu tải thủ công, dùng địa chỉ `media.githubusercontent.com/media/opencv/opencv_zoo/...`.
Link `raw.githubusercontent.com` trả về LFS pointer (131 byte) và engine sẽ từ chối với
`MODEL_UNAVAILABLE`. Không commit tệp `.onnx` vào mã nguồn.

## Sử dụng

```python
from ai_engine import FaceEngine, FaceEngineError

engine = FaceEngine(
    detector_path="ai_engine/models/face_detection_yunet_2023mar.onnx",
    recognizer_path="ai_engine/models/face_recognition_sface_2021dec.onnx",
)  # khởi tạo một lần cho cả worker

profile = engine.register_profile([
    {"data": jpeg_bytes, "mime_type": "image/jpeg"},
    {"data": png_bytes, "mime_type": "image/png"},
    {"data": jpeg_bytes2, "mime_type": "image/jpeg"},
])  # {"embedding": [...128...], "model_version": "sface-yunet-2023mar-v1"}

result = engine.recognize_frame(
    {"frame_id": 17, "data": frame_jpeg, "mime_type": "image/jpeg"},
    [{"student_id": 42, "embedding": profile["embedding"], "model_version": profile["model_version"]}],
    threshold=0.363,
)
```

- Một `FaceEngine` dùng chung; mỗi lần gọi được tuần tự hóa bằng lock, gọi từ worker thread đều an toàn.
- `threshold` trong `[-1, 1]`; mặc định khuyến nghị `0.363` (giá trị tham chiếu OpenCV cho SFace).
  Có thể ghi đè bằng biến môi trường `FACE_RECOGNITION_THRESHOLD`.
- `frames` trả `bbox` theo pixel của đúng khung hình đầu vào, sắp theo y rồi x; mỗi `student_id`
  xuất hiện tối đa một lần mỗi frame.
- Lỗi có cấu trúc qua `FaceEngineError` (`code`, `message`, `image_index`); `message` không chứa
  ảnh, embedding hay đường dẫn nội bộ.
- Thời gian xử lý frame gần nhất: `engine.last_frame_timing` (decode/detect/embed/match/total ms).

## Bảo mật

Module không ghi ảnh, embedding hay video ra đĩa, không ghi log nội dung. Ảnh tối đa 10 MiB và
25 MP, chỉ JPEG/PNG (frame chỉ JPEG), từ chối PNG/JPEG nhiều khung, áp dụng EXIF orientation.
Module không quyết định trạng thái điểm danh.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest ai_engine/tests -v
```

Test mô hình thật tự bỏ qua khi thiếu weights. Đặt `FACE_TEST_FIXTURE_DIR` tới thư mục riêng ngoài
dự án với ít nhất bốn ảnh đã có đồng ý của cùng một người. Ba ảnh đầu dùng để đăng ký và ảnh thứ tư
là ảnh chụp khác dùng để kiểm thử. Không đưa ảnh vào Git.

```powershell
.\.venv\Scripts\python.exe -m ai_engine.benchmark --frames 25 --candidates 300
.\.venv\Scripts\python.exe -m ai_engine.evaluate --dataset <thu-muc-anh-da-dong-y> --enroll-count 3
```

Benchmark dùng JPEG tổng hợp và crop tổng hợp. Đánh giá dùng ảnh probe riêng và đo false match
bằng cách bỏ người đang xét khỏi tập ứng viên. Kết quả phụ thuộc vào dữ liệu, camera và điều kiện chụp.

## Đăng ký 1–5 ảnh

Engine nhận 1–5 ảnh; một ảnh vẫn kiểm tra đúng một khuôn mặt, căn chỉnh, độ nét/ánh sáng và vector chuẩn hóa. Từ hai ảnh, điểm trung bình cosine của từng ảnh với phần còn lại phải đạt `enroll_min_consistency` hiện có. Kiểm tra này ngăn một ảnh khác người bị che bởi đa số ảnh giống nhau; không thay ngưỡng hoặc công thức centroid, không chứng minh liveness/độ chính xác thật. Backend kiểm tra toàn bộ bộ ảnh đề xuất trước khi lưu upload/thay ảnh, sau đó xử lý candidate và phê duyệt riêng.

Module giữ mã `UNUSABLE_FACE` cùng `image_index` cho ảnh không nhất quán; adapter backend chuyển thông báo cụ thể thành `INCONSISTENT_PROFILE`. Không lưu ảnh, vector hoặc cache gallery trong engine. Harness đánh giá bảo mật vẫn chủ động yêu cầu nhiều ảnh đăng ký trong protocol thực nghiệm, không phải giới hạn của API ứng dụng.

## Hạn chế

- Chưa đo precision/recall/false-match: chưa có bộ dữ liệu kiểm thử hợp pháp.
- Ngưỡng chất lượng đăng ký và scale phát hiện (640 px cạnh dài) là giá trị khởi điểm, cần
  đánh giá bằng ảnh được đồng ý thu từ camera thực.
