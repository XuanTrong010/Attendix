from pathlib import Path
from threading import Lock

from ..config import PROJECT_ROOT, settings
from ..errors import ApiError


DETECTOR = "face_detection_yunet_2023mar.onnx"
RECOGNIZER = "face_recognition_sface_2021dec.onnx"

ERROR_MESSAGES = {
    "INVALID_IMAGE_COUNT": "Cần từ 1 đến 5 ảnh đăng ký.",
    "UNSUPPORTED_IMAGE": "Ảnh có định dạng không được hỗ trợ.",
    "IMAGE_TOO_LARGE": "Ảnh vượt giới hạn dung lượng hoặc kích thước.",
    "INVALID_IMAGE": "Ảnh bị lỗi hoặc không đọc được.",
    "NO_FACE": "Không phát hiện khuôn mặt.",
    "MULTIPLE_FACES": "Phát hiện nhiều khuôn mặt. Hãy dùng ảnh chỉ có một người.",
    "UNUSABLE_FACE": "Khuôn mặt không đạt yêu cầu. Hãy kiểm tra độ nét, ánh sáng, kích thước và danh tính.",
    "BLURRY_OR_BAD_EXPOSURE": "Ảnh bị mờ hoặc quá sáng/tối. Hãy chụp lại ảnh rõ và đủ sáng.",
    "INCONSISTENT_PROFILE": "Các ảnh đăng ký không nhất quán. Hãy dùng ảnh của cùng một sinh viên.",
    "MODEL_UNAVAILABLE": "Mô hình AI chưa sẵn sàng.",
    "INFERENCE_FAILED": "AI không xử lý được yêu cầu. Hãy thử lại.",
}
INPUT_ERRORS = frozenset(ERROR_MESSAGES) - {"MODEL_UNAVAILABLE", "INFERENCE_FAILED"}


class ProcessingError(ApiError):
    def __init__(self, code: str, image_index: int | None = None):
        self.image_index = image_index
        message = ERROR_MESSAGES[code]
        if image_index is not None:
            message = f"Ảnh {image_index + 1}. {message}"
        status = 503 if code == "MODEL_UNAVAILABLE" else 422 if code in INPUT_ERRORS else 502
        super().__init__(status, code, message)


def failure_from_engine(error: Exception, image_count: int = 0) -> ProcessingError:
    code = getattr(error, "code", None)
    if not isinstance(code, str) or code not in ERROR_MESSAGES:
        code = "INFERENCE_FAILED"
    if code == "UNUSABLE_FACE" and getattr(error, "message", "") == "Face is too blurry or badly exposed.":
        code = "BLURRY_OR_BAD_EXPOSURE"
    if code == "UNUSABLE_FACE" and getattr(error, "message", "") == "Registration photos do not look like the same person.":
        code = "INCONSISTENT_PROFILE"
    index = getattr(error, "image_index", None)
    return ProcessingError(code, index if type(index) is int and 0 <= index < image_count else None)


def model_path(configured: str, name: str) -> Path:
    if configured:
        return PROJECT_ROOT / configured
    local = PROJECT_ROOT / "backend/data/ai-models" / name
    return local if local.is_file() else PROJECT_ROOT / "ai_engine/models" / name


def check_weights(path: Path, name: str):
    try:
        with path.open("rb") as weights:
            size = path.stat().st_size
            header = weights.read(64)
    except OSError:
        raise ApiError(503, "MODEL_UNAVAILABLE", f"Chưa tìm thấy trọng số {name}.") from None
    if size <= 4096 or header.startswith(b"version https://git-lfs"):
        raise ApiError(503, "MODEL_UNAVAILABLE", f"Tệp trọng số {name} không đầy đủ.")


class FaceRuntime:
    def __init__(self):
        self._engine = None
        self._initialization = Lock()
        self.enrollment_lock = Lock()

    def get(self):
        with self._initialization:
            if self._engine is not None:
                return self._engine
            try:
                from ai_engine import FaceEngine
            except (ImportError, OSError):
                raise ApiError(503, "ai_dependencies_unavailable", "Không thể nạp module AI hoặc thư viện OpenCV/NumPy.") from None

            detector = model_path(settings.face_detector_path, DETECTOR)
            recognizer = model_path(settings.face_recognizer_path, RECOGNIZER)
            check_weights(detector, "YuNet")
            check_weights(recognizer, "SFace")
            try:
                self._engine = FaceEngine(detector_path=str(detector), recognizer_path=str(recognizer))
            except Exception:
                raise ApiError(503, "MODEL_UNAVAILABLE", "Không thể khởi tạo YuNet/SFace. Hãy kiểm tra trọng số.") from None
            return self._engine
