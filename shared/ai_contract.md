# Hợp đồng tích hợp AI v4 — 1–5 ảnh và quản lý xóa

Claude Code triển khai OpenCV YuNet + SFace trong `ai_engine/`. Backend gọi module Python trực tiếp. Hai tác vụ là tạo hồ sơ embedding từ ảnh đăng ký và nhận diện từng frame từ camera thời gian thực. Camera và luồng xác nhận điểm danh bắt đầu ở Giai đoạn 5. Các ví dụ dưới đây là dữ liệu kiểm thử giao tiếp giữa Python module và backend.

## Giao diện Python

```python
from typing import Literal, Sequence, TypedDict


class ImageInput(TypedDict):
    data: bytes
    mime_type: Literal["image/jpeg", "image/png"]


class FrameInput(TypedDict):
    frame_id: int
    data: bytes
    mime_type: Literal["image/jpeg"]


class Box(TypedDict):
    x: int
    y: int
    width: int
    height: int


class FaceProfileResult(TypedDict):
    embedding: list[float]
    model_version: str


class Candidate(FaceProfileResult):
    student_id: int


class FaceMatch(TypedDict):
    bbox: Box
    status: Literal["matched", "unknown"]
    student_id: int | None
    similarity: float | None


class FrameResult(TypedDict):
    frame_id: int
    image_width: int
    image_height: int
    model_version: str
    faces: list[FaceMatch]


class FaceEngineError(Exception):
    code: str
    message: str
    image_index: int | None


class FaceEngine:
    model_version: str
    embedding_size: int

    def __init__(self, *, detector_path: str, recognizer_path: str) -> None: ...
    def register_profile(self, images: Sequence[ImageInput]) -> FaceProfileResult: ...
    def recognize_frame(
        self,
        frame: FrameInput,
        candidates: Sequence[Candidate],
        *,
        threshold: float,
    ) -> FrameResult: ...
```

Backend khởi tạo engine từ tệp mô hình cục bộ và tuần tự hóa các lần gọi cùng instance trong worker thread. `model_version` nhận diện bộ weights và quy trình tạo embedding. Tăng phiên bản khi vector cũ và mới mất tương thích.

## Đăng ký embedding

- Backend chọn 1–5 ảnh đã có xác nhận đồng ý của cùng một sinh viên trong `face_images`. Kho đăng ký nhận JPEG, PNG và WEBP, mỗi tệp tối đa 5 MiB, tối đa 25 megapixel. Backend chuyển WEBP sang JPEG hoặc PNG trong bộ nhớ và giữ đúng hướng ảnh trước khi gọi AI.
- AI nhận JPEG/PNG tĩnh, mỗi ảnh tối đa 10 MiB sau chuyển đổi và tối đa 25 megapixel. Kiểm tra MIME, định dạng thực và giới hạn giải mã. Áp dụng EXIF orientation khi có.
- Mỗi ảnh phải có đúng một khuôn mặt dùng được. AI tạo đặc trưng cho từng ảnh và tổng hợp thành một vector chuẩn hóa L2 với đúng `embedding_size` phần tử hữu hạn. Nếu ảnh lỗi, trả lỗi cho cả lần đăng ký với `image_index` là vị trí ảnh lỗi, bắt đầu từ 0.
- Backend chỉ ghi candidate vào `face_profiles` khi cả lần đăng ký thành công, sau khi xác minh lại bộ ảnh, quyền sở hữu, tài khoản ACTIVE, consent và deadline. Vector float32 little-endian luôn được mã hóa AES-256-GCM cùng `student_id`/`model_version`; không trả vector/ciphertext cho frontend.
- Candidate hợp lệ chuyển `face_reviews.status=pending_review`, chưa được dùng nhận diện. Chỉ admin xác minh danh tính trực tiếp/kênh chính thức, kiểm tra cảnh báo trùng và ghi lý do mới được duyệt. `face_approvals` lưu snapshot mã hóa độc lập, người duyệt, ngày duyệt và hạn dùng. Các API module Python YuNet/SFace bên dưới không thay đổi.
- `candidate_rows` chỉ lấy `face_approvals` còn hạn/consent của sinh viên thuộc lớp chính đang chọn; loại tài khoản liên kết không ACTIVE. Không lấy trực tiếp `face_profiles`, không suy ra đã duyệt từ việc có ảnh hoặc có embedding. Sau inference kiểm tra lại snapshot/quyền/consent trước khi trả matched.
- Sinh viên chỉ thao tác hồ sơ liên kết từ Account trong database. Thêm ảnh/candidate mới không ghi đè snapshot ACTIVE; thay hoặc xóa bất kỳ ảnh nguồn nào sẽ xóa candidate và approval một cách bảo thủ, cần xử lý/duyệt lại. `revision` chống duyệt hồ sơ đã thay ảnh hoặc đã được xử lý. Hồ sơ legacy được giữ ciphertext và chuyển chờ xác minh, không tự cấp approval.
- Upload/thay ảnh kiểm tra toàn bộ bộ ảnh đề xuất bằng YuNet/SFace trước khi lưu; đúng một khuôn mặt, chất lượng, căn chỉnh và chuẩn hóa. Vector kiểm tra chỉ ở RAM, chưa tạo approval. Một ảnh bỏ qua kiểm tra nhất quán liên ảnh; 2–5 ảnh yêu cầu điểm trung bình của **từng ảnh** với các ảnh còn lại đạt ngưỡng consistency hiện có, tránh bốn ảnh giống che một ảnh khác người. Không thay ngưỡng nhận diện/consistency hoặc công thức centroid. Mức độ chính xác trên người thật vẫn chưa đánh giá.
- Admin xóa từng ảnh/toàn bộ qua `DELETE /api/admin/students/{id}/face-images[/{image_id}]`; owner vẫn có quyền rút đồng ý hồ sơ của mình qua API cũ. DB, tệp `.deleting` và journal có bù khi lỗi; lỗi dọn sau commit trả 503 `photo_cleanup_pending`, quyền nhận diện đã bị thu hồi, startup thử dọn lại. Xóa không ảnh hưởng tài khoản/lớp/kết quả chính thức; các đề xuất AI chưa lưu được xóa. Nhật ký gồm actor, MSSV, thời gian, thao tác/kết quả, không có vector/ảnh.
- Không có cache gallery lâu dài trong engine. Fingerprint snapshot nội bộ (không serialize) được đối soát trước ghi và trước gửi kết quả dưới gate cùng thao tác xóa. Native inference không giữ gate; kết quả cũ bị bỏ sau xóa. Chỉ bảo đảm trong cấu hình một worker hiện hành; byte đã phát hành hợp lệ trước xóa không thu hồi được. Restore đọc ledger `withdraw_delete/delete_image/replace_image`, loại toàn bộ sinh trắc học của sinh viên đó khỏi bản phục hồi; backup cũ không tự xóa khi chưa có policy được duyệt.
- So sánh trùng candidate với tối đa 2.000 approval cùng model còn hạn, dùng threshold đã cấu hình, trả tối đa 20 cảnh báo chỉ cho admin. Không tự kết luận gian lận; không có cảnh báo không chứng minh danh tính hoặc liveness. Không thay đổi threshold nhận diện/trùng hồ sơ hoặc trọng số model; gate nhất quán đăng ký được siết theo từng ảnh như trên.
- Rút consent xóa ảnh/candidate/approval ngay và ghi yêu cầu để admin xác nhận, giữ lịch sử điểm danh. Ảnh/candidate có hạn 30 ngày, approval 180 ngày tính từ consent; quyền sử dụng bị chặn khi hết hạn, dọn định kỳ tối đa một giờ. Giảng viên vẫn có thể điểm danh thủ công.
- Enrollment trả 429 khi worker bận và 504 khi quá 20 giây; worker sở hữu session SQLite riêng, kiểm tra deadline trước khi ghi nên không commit muộn. Native inference đang chạy không bị kill cưỡng bức; lock vẫn giữ đến khi nó dừng, không nhận backlog mới.

## Nhận diện frame

- Mỗi lần gọi xử lý một frame JPEG lấy từ camera thời gian thực. Frame được xoay đúng hướng trước khi mã hóa và có `frame_id` nguyên dương tăng dần trong buổi. Hợp đồng Python giới hạn 10 MiB và 25 megapixel. API camera `/api/attendance/sessions/{session_id}/frames` giới hạn 2 MiB và 2.073.600 pixel, yêu cầu buổi đang chạy và kiểm tra quyền lớp. AI trả lại đúng `frame_id` cùng kích thước frame đầu vào. Backend xử lý frame trong bộ nhớ.
- Backend chỉ gửi ứng viên có hồ sơ hợp lệ và đang thuộc lớp của buổi. Mỗi `student_id` là PK nguyên dương, duy nhất trong danh sách. AI kiểm tra cùng phiên bản, đúng kích thước, hữu hạn và khác vector 0.
- Với mỗi khuôn mặt phát hiện được, trả `bbox` theo pixel của frame đầu vào trước mọi resize nội bộ. Gốc ở trên trái, x tăng sang phải, y tăng xuống dưới. Hộp nửa mở `[x, x + width) × [y, y + height)` có kích thước dương và được cắt theo biên ảnh. Kết quả sắp theo y rồi x. UI dùng kích thước trả về để quy đổi tọa độ sang video hiển thị.
- Dùng cosine similarity trong `[-1, 1]`. Backend cấu hình `threshold` trong cùng miền. Gán các cặp đạt ngưỡng theo điểm giảm dần và dùng mỗi mặt, mỗi ID tối đa một lần trong frame. Nếu bằng điểm, ưu tiên ID nhỏ hơn. Giữ nguyên độ chính xác của điểm trả về để backend so ngưỡng. Với `unknown`, `student_id` là `null` và `similarity` là điểm tốt nhất hoặc `null` khi thiếu ứng viên hay vector hợp lệ. Frame hợp lệ không có mặt trả `faces: []`.
- AI xử lý từng frame độc lập. Backend/UI tra tên từ danh sách lớp và tổng hợp cùng ID qua nhiều frame khác nhau trong một cửa sổ thời gian cấu hình được. Chỉ tính một lần cho mỗi ID trong một frame và bỏ kết quả đến muộn so với frame đã xử lý hoặc thuộc buổi cũ. Kết quả ổn định tạo đề xuất có mặt. Giảng viên xác nhận hoặc chỉnh sửa trước khi backend lưu bản ghi duy nhất cho mỗi cặp buổi–sinh viên.

## Lỗi

| Mã | Điều kiện |
| --- | --- |
| `INVALID_IMAGE_COUNT` | Đăng ký có số ảnh ngoài 1–5 |
| `UNSUPPORTED_IMAGE` | MIME hoặc định dạng thực sai, ảnh nhiều khung |
| `IMAGE_TOO_LARGE` | Vượt giới hạn byte hoặc pixel |
| `INVALID_IMAGE` | Rỗng, hỏng hoặc không giải mã được |
| `NO_FACE`, `MULTIPLE_FACES`, `UNUSABLE_FACE` | Ảnh đăng ký không có đúng một khuôn mặt dùng được |
| `INVALID_FRAME_ID` | Mã frame không phải số nguyên dương |
| `INVALID_CANDIDATE`, `INVALID_THRESHOLD` | Cấu hình hoặc dữ liệu ứng viên sai |
| `MODEL_UNAVAILABLE`, `INFERENCE_FAILED` | Lỗi khởi tạo mô hình hoặc xử lý AI |

`FaceEngineError` trả `code`, `message` và `image_index` khi lỗi chỉ tới một ảnh đăng ký. Với lỗi cả lần gọi hoặc lỗi frame, `image_index` là `null`. Backend chuyển lỗi sang phản hồi phù hợp và tránh đưa ảnh, embedding hay đường dẫn nội bộ vào log hoặc thông báo lỗi.

## Ví dụ JSON

`image_ref` và `frame_ref` là nhãn fixture mà bộ kiểm thử thay bằng `data: bytes` khi gọi Python. Vector ba chiều chỉ minh họa cấu trúc.

Đăng ký và kết quả

```json
{
  "images": [
    {"image_ref": "photo-1", "mime_type": "image/jpeg"},
    {"image_ref": "photo-2", "mime_type": "image/png"},
    {"image_ref": "photo-3", "mime_type": "image/jpeg"}
  ]
}
```

```json
{"embedding": [1.0, 0.0, 0.0], "model_version": "example-v2"}
```

Frame và kết quả

```json
{
  "frame": {"frame_id": 17, "frame_ref": "camera-17", "mime_type": "image/jpeg"},
  "threshold": 0.55,
  "candidates": [
    {"student_id": 42, "embedding": [1.0, 0.0, 0.0], "model_version": "example-v2"}
  ]
}
```

```json
{
  "frame_id": 17,
  "image_width": 1280,
  "image_height": 720,
  "model_version": "example-v2",
  "faces": [
    {"bbox": {"x": 90, "y": 96, "width": 134, "height": 142}, "status": "matched", "student_id": 42, "similarity": 0.81},
    {"bbox": {"x": 401, "y": 110, "width": 128, "height": 139}, "status": "unknown", "student_id": null, "similarity": 0.36}
  ]
}
```
