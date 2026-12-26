"""Strict Hybrid Liveness Detection V2 (MiniFASNetV2 + MiniFASNetV1SE ONNX + CPU Signal Cues).

Reuses the already-decoded frame and YuNet's 5 facial landmarks (right eye, left eye,
nose tip, right mouth corner, left mouth corner) alongside the lightweight Apache-2.0
Minivision Silent-Face-Anti-Spoofing ONNX ensemble (MiniFASNetV2 @ 2.7x + MiniFASNetV1SE @ 4.0x)
executed natively via OpenCV DNN on CPU — zero extra pip dependencies and Railway Free Plan
compatible (0.5 GB RAM / 1 vCPU).

SECURITY PRINCIPLES:
- Fail-closed: missing PAD weights, inference errors, or inconclusive evidence NEVER default
  to ``pass`` or ``LIVE_VERIFIED``.
- Low lighting, motion blur, or eyeglasses do NOT falsely trigger ``suspected_spoof`` unless
  overwhelming spoof probability or frozen static-replay evidence is present; they surface
  actionable quality guidance and ``inconclusive`` (blocking auto-attendance until resolved).
- No single CPU anti-spoofing model guarantees 100% immunity against sophisticated 3D masks,
  real-time deepfakes, or virtual camera injection; Passive PAD is combined with temporal
  anti-replay and server-verified Active Challenges.
"""

from __future__ import annotations

import math
from pathlib import Path
import time
from typing import Any

import cv2
import numpy as np

from .config import model_file_ready, resolve_pad_model_paths
from .detector import DetectedFace


LIVENESS_MODEL_VERSION = "attendix-strict-liveness-v2"
PAD_MODEL_VERSION = "minifasnet-v2-v1se-ensemble-v2"
PAD_MODEL_LICENSE = "Apache-2.0 (Minivision Silent-Face-Anti-Spoofing)"
MAX_LIVENESS_FACES = 8

# Canonical 3D generic facial model matching YuNet 5-point landmark order:
# 0: right_eye, 1: left_eye, 2: nose_tip, 3: right_mouth, 4: left_mouth
_MODEL_POINTS_3D = np.array(
    [
        [-30.0, 32.0, -28.0],  # right eye
        [30.0, 32.0, -28.0],   # left eye
        [0.0, 0.0, 0.0],       # nose tip
        [-24.0, -30.0, -22.0], # right mouth
        [24.0, -30.0, -22.0],  # left mouth
    ],
    dtype=np.float64,
)

# Quality thresholds (calibrated to avoid false spoof flags on dim/glasses frames)
MIN_QUALITY_FACE_PX = 64
MIN_BRIGHTNESS = 42.0
MAX_BRIGHTNESS = 232.0
MIN_SHARPNESS = 22.0
MAX_FRONTAL_YAW_DEG = 26.0
MAX_FRONTAL_PITCH_DEG = 24.0

# Neural MiniFASNet ensemble calibrated decision thresholds:
# - real_prob >= 0.70 -> neural pass (still requires multi-frame + non-static verification)
# - 0.45 <= real_prob < 0.70 -> inconclusive -> triggers Active Challenge / review
# - real_prob < 0.45 -> suspected_spoof (spoof_prob > 0.55)
PAD_REAL_THRESHOLD = 0.70
PAD_SPOOF_THRESHOLD = 0.45
PAD_EXTREME_SPOOF_THRESHOLD = 0.25

# Signal-level complementary PAD thresholds
MOIRE_HIGH_THRESHOLD = 0.34
LOW_CHROMA_VAR_THRESHOLD = 14.0
FLAT_TEXTURE_THRESHOLD = 16.0
STATIC_FRAME_MAD_THRESHOLD = 0.85
SPECULAR_GLARE_THRESHOLD = 0.14


def _crop_scaled_face(
    image: np.ndarray,
    face: DetectedFace,
    scale: float,
    out_size: tuple[int, int] = (80, 80),
) -> np.ndarray | None:
    """Exact Silent-Face-Anti-Spoofing center-scaled crop resized to 80x80 BGR."""
    src_h, src_w = image.shape[:2]
    box_w = max(1, int(face.width))
    box_h = max(1, int(face.height))
    if src_h < 4 or src_w < 4:
        return None
    eff_scale = min((src_h - 1) / float(box_h), (src_w - 1) / float(box_w), float(scale))
    new_w = box_w * eff_scale
    new_h = box_h * eff_scale
    center_x = face.x + box_w / 2.0
    center_y = face.y + box_h / 2.0
    x1 = max(0, int(center_x - new_w / 2.0))
    y1 = max(0, int(center_y - new_h / 2.0))
    x2 = min(src_w - 1, int(center_x + new_w / 2.0))
    y2 = min(src_h - 1, int(center_y + new_h / 2.0))
    if x2 <= x1 or y2 <= y1:
        return None
    cropped = image[y1 : y2 + 1, x1 : x2 + 1]
    if cropped.size == 0:
        return None
    return cv2.resize(cropped, out_size, interpolation=cv2.INTER_AREA)


def _softmax(logits: np.ndarray) -> np.ndarray:
    arr = np.asarray(logits, dtype=np.float64).reshape(-1)
    shifted = arr - np.max(arr)
    exps = np.exp(shifted)
    denom = float(np.sum(exps))
    if denom <= 0.0 or not math.isfinite(denom):
        return np.zeros_like(arr)
    return exps / denom


class PassiveAntiSpoofModel:
    """Singleton CPU ONNX ensemble wrapping MiniFASNetV2 (2.7x) + MiniFASNetV1SE (4.0x).

    Loaded ONCE inside ``FaceEngine.__init__`` and reused across all frames.
    Fail-closed: if weights are missing or corrupt, ``ready`` is False and predictions
    report ``error='pad_model_unavailable'`` instead of passing silently.
    """

    model_version: str = PAD_MODEL_VERSION
    license_name: str = PAD_MODEL_LICENSE

    def __init__(
        self,
        pad_v2_path: str | Path | None = None,
        pad_v1se_path: str | Path | None = None,
    ) -> None:
        v2_file, v1se_file = resolve_pad_model_paths(pad_v2_path, pad_v1se_path)
        self._nets: list[tuple[str, float, Any]] = []
        self._load_errors: list[str] = []

        for label, scale, path in (
            ("MiniFASNetV2", 2.7, v2_file),
            ("MiniFASNetV1SE", 4.0, v1se_file),
        ):
            if not model_file_ready(path):
                self._load_errors.append(f"{label}:missing")
                continue
            try:
                net = cv2.dnn.readNetFromONNX(str(path))
                major_ver = int(str(cv2.__version__).split(".")[0]) if cv2.__version__ else 4
                if major_ver < 5:
                    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
                self._nets.append((label, scale, net))
            except Exception as exc:  # pragma: no cover - defensive runtime guard
                self._load_errors.append(f"{label}:{exc.__class__.__name__}")

    @property
    def ready(self) -> bool:
        return len(self._nets) > 0

    @property
    def loaded_models(self) -> list[str]:
        return [label for label, _, _ in self._nets]

    @property
    def load_errors(self) -> list[str]:
        return list(self._load_errors)

    def predict(self, image: np.ndarray, face: DetectedFace) -> dict[str, Any]:
        """Run dual-scale MiniFASNet CPU inference on one face.

        Silent-Face-Anti-Spoofing 3-class head:
        - index 0: 2D spoof (print / replay)
        - index 1: Real bona-fide face
        - index 2: Other spoof / presentation attack
        """
        if not self._nets:
            return {
                "ready": False,
                "error": "pad_model_unavailable",
                "real_prob": None,
                "spoof_prob": None,
                "models": [],
            }

        probs_accum = np.zeros(3, dtype=np.float64)
        per_model: dict[str, float] = {}
        ran = 0
        for label, scale, net in self._nets:
            crop = _crop_scaled_face(image, face, scale, (80, 80))
            if crop is None:
                continue
            blob = np.transpose(crop.astype(np.float32), (2, 0, 1))[np.newaxis, ...]
            try:
                net.setInput(blob)
                logits = net.forward()
            except Exception:
                return {
                    "ready": False,
                    "error": "pad_inference_error",
                    "real_prob": None,
                    "spoof_prob": None,
                    "models": self.loaded_models,
                }
            probs = _softmax(logits)
            if probs.shape != (3,) or not np.all(np.isfinite(probs)):
                return {
                    "ready": False,
                    "error": "pad_invalid_output",
                    "real_prob": None,
                    "spoof_prob": None,
                    "models": self.loaded_models,
                }
            probs_accum += probs
            per_model[label] = round(float(probs[1]), 4)
            ran += 1

        if ran == 0:
            return {
                "ready": False,
                "error": "pad_crop_failed",
                "real_prob": None,
                "spoof_prob": None,
                "models": self.loaded_models,
            }

        mean_probs = probs_accum / float(ran)
        real_prob = round(float(mean_probs[1]), 4)
        spoof_prob = round(float(1.0 - mean_probs[1]), 4)
        return {
            "ready": True,
            "error": None,
            "real_prob": real_prob,
            "spoof_prob": spoof_prob,
            "class_probs": [round(float(v), 4) for v in mean_probs],
            "per_model_real_prob": per_model,
            "models": list(per_model.keys()),
        }


def compute_ear(eye_points: np.ndarray | list[tuple[float, float]]) -> float:
    """Compute Eye Aspect Ratio: EAR = (d(p2,p6) + d(p3,p5)) / (2 * d(p1,p4)).

    Accepts 6 ordered 2D eye landmark points ``[p1, p2, p3, p4, p5, p6]``.
    """
    pts = np.asarray(eye_points, dtype=np.float64)
    if pts.shape != (6, 2) or not np.all(np.isfinite(pts)):
        return 0.0
    horiz = float(np.linalg.norm(pts[0] - pts[3]))
    if horiz <= 1e-6:
        return 0.0
    v1 = float(np.linalg.norm(pts[1] - pts[5]))
    v2 = float(np.linalg.norm(pts[2] - pts[4]))
    return (v1 + v2) / (2.0 * horiz)


def estimate_head_pose(face: DetectedFace, image_width: int, image_height: int) -> dict[str, Any]:
    """Estimate head Yaw, Pitch, Roll (degrees) from YuNet's 5 facial landmarks.

    Because yaw/pitch are derived from internal nose-to-eyes/mouth proportions, simply
    translating a flat printed photo horizontally or vertically across the camera frame
    does NOT produce genuine 3D yaw/pitch shifts.
    """
    lm = np.asarray(face.landmarks, dtype=np.float64)
    if lm.shape != (5, 2) or not np.all(np.isfinite(lm)):
        return {
            "yaw": 0.0,
            "pitch": 0.0,
            "roll": 0.0,
            "direction": "frontal",
            "reliable": False,
            "nose_ratio_x": 0.0,
            "nose_ratio_y": 0.52,
        }

    re, le, nose, rm, lm_pt = lm[0], lm[1], lm[2], lm[3], lm[4]
    eye_dx = le[0] - re[0]
    eye_dy = le[1] - re[1]
    inter_ocular = max(1.0, math.hypot(eye_dx, eye_dy))
    roll_deg = math.degrees(math.atan2(eye_dy, eye_dx))

    # Geometric horizontal asymmetry ratio -> smooth, stable Yaw estimate
    eye_mid = 0.5 * (re + le)
    mouth_mid = 0.5 * (rm + lm_pt)
    nose_offset_x = (nose[0] - eye_mid[0]) / inter_ocular
    # Positive yaw = turned right from camera view; negative = turned left
    geom_yaw = max(-65.0, min(65.0, float(nose_offset_x * 95.0)))

    # Geometric vertical eye-nose-mouth ratio -> smooth Pitch estimate
    face_v = max(1.0, mouth_mid[1] - eye_mid[1])
    nose_ratio_y = (nose[1] - eye_mid[1]) / face_v  # frontal ~= 0.52
    geom_pitch = max(-45.0, min(45.0, float((nose_ratio_y - 0.52) * 110.0)))

    # Refine with solvePnP when landmarks are well-spaced
    yaw_deg, pitch_deg = geom_yaw, geom_pitch
    if inter_ocular >= 20.0 and min(image_width, image_height) >= 64:
        focal = float(max(image_width, image_height))
        cam_matrix = np.array(
            [[focal, 0.0, image_width / 2.0], [0.0, focal, image_height / 2.0], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )
        try:
            ok, rvec, _ = cv2.solvePnP(
                _MODEL_POINTS_3D,
                lm,
                cam_matrix,
                np.zeros((4, 1), dtype=np.float64),
                flags=cv2.SOLVEPNP_EPNP,
            )
            if ok and np.all(np.isfinite(rvec)):
                rmat, _ = cv2.Rodrigues(rvec)
                sy = math.sqrt(rmat[0, 0] ** 2 + rmat[1, 0] ** 2)
                if sy > 1e-6:
                    pnp_pitch = math.degrees(math.atan2(-rmat[2, 0], sy))
                    pnp_yaw = math.degrees(math.atan2(rmat[1, 0], rmat[0, 0]))
                    # Blend solvePnP with geometric anchor to prevent EPNP sign flips on 5-point faces
                    if abs(pnp_yaw) <= 70.0 and (pnp_yaw * geom_yaw >= 0 or abs(geom_yaw) < 8.0):
                        yaw_deg = 0.45 * pnp_yaw + 0.55 * geom_yaw
                    if abs(pnp_pitch) <= 55.0:
                        pitch_deg = 0.35 * pnp_pitch + 0.65 * geom_pitch
        except cv2.error:
            pass

    if yaw_deg <= -14.0:
        direction = "turn_left"
    elif yaw_deg >= 14.0:
        direction = "turn_right"
    elif pitch_deg >= 11.0:
        direction = "nod_down"
    elif pitch_deg <= -12.0:
        direction = "nod_up"
    else:
        direction = "frontal"

    return {
        "yaw": round(float(yaw_deg), 1),
        "pitch": round(float(pitch_deg), 1),
        "roll": round(float(roll_deg), 1),
        "direction": direction,
        "reliable": inter_ocular >= 18.0,
        "nose_ratio_x": round(float(nose_offset_x), 4),
        "nose_ratio_y": round(float(nose_ratio_y), 4),
    }


def estimate_eye_openness(image: np.ndarray, face: DetectedFace) -> dict[str, Any]:
    """Compute a normalized eye-openness proxy [0.0..1.0] from both eye patches around YuNet landmarks.

    Designed to work cleanly with eyeglasses by measuring local vertical contrast &
    horizontal eyelid-edge balance inside each eye ROI rather than raw brightness.
    """
    h, w = image.shape[:2]
    lm = np.asarray(face.landmarks, dtype=np.float32)
    if lm.shape != (5, 2) or not np.all(np.isfinite(lm)):
        return {"openness": None, "left": None, "right": None}

    inter_ocular = float(np.linalg.norm(lm[1] - lm[0]))
    if inter_ocular < 20.0:
        return {"openness": None, "left": None, "right": None}

    rx = max(6, int(round(inter_ocular * 0.24)))
    ry = max(4, int(round(inter_ocular * 0.16)))
    scores: list[float] = []
    for eye_pt in (lm[0], lm[1]):
        cx, cy = int(round(float(eye_pt[0]))), int(round(float(eye_pt[1])))
        x0, x1 = max(0, cx - rx), min(w, cx + rx)
        y0, y1 = max(0, cy - ry), min(h, cy + ry)
        if x1 - x0 < 6 or y1 - y0 < 4:
            continue
        patch = image[y0:y1, x0:x1]
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY) if patch.ndim == 3 else patch
        gray_f = cv2.resize(gray, (24, 16), interpolation=cv2.INTER_AREA).astype(np.float32)
        center_band = gray_f[4:12, 7:17]
        outer_band = np.concatenate([gray_f[0:4, :].ravel(), gray_f[12:16, :].ravel()])
        dark_contrast = max(0.0, float(outer_band.mean() - center_band.mean())) / 60.0
        gy = cv2.Sobel(gray_f, cv2.CV_32F, 0, 1, ksize=3)
        gx = cv2.Sobel(gray_f, cv2.CV_32F, 1, 0, ksize=3)
        gx_energy = float(np.mean(np.abs(gx)))
        gy_energy = float(np.mean(np.abs(gy))) + 1e-4
        iris_ratio = min(1.0, (gx_energy / gy_energy) * 0.85)
        score = max(0.0, min(1.0, 0.55 * min(1.0, dark_contrast) + 0.45 * iris_ratio))
        scores.append(score)

    if not scores:
        return {"openness": None, "left": None, "right": None}
    mean_open = sum(scores) / len(scores)
    return {
        "openness": round(mean_open, 3),
        "right": round(scores[0], 3),
        "left": round(scores[1], 3) if len(scores) > 1 else round(scores[0], 3),
    }


def _extract_face_roi(image: np.ndarray, face: DetectedFace) -> np.ndarray:
    h, w = image.shape[:2]
    x0 = max(0, face.x)
    y0 = max(0, face.y)
    x1 = min(w, face.x + face.width)
    y1 = min(h, face.y + face.height)
    return image[y0:y1, x0:x1]


def assess_face_quality(
    image: np.ndarray,
    face: DetectedFace,
    pose: dict[str, Any],
) -> dict[str, Any]:
    """Assess face size, brightness, sharpness, head pose, and edge/occlusion stability."""
    h, w = image.shape[:2]
    roi = _extract_face_roi(image, face)
    if roi.size == 0:
        return {
            "passed": False,
            "code": "occluded",
            "guidance": "Khuôn mặt chưa nằm trọn trong khung hình.",
            "face_px": 0,
            "face_ratio": 0.0,
            "brightness": 0.0,
            "sharpness": 0.0,
            "occluded": True,
        }

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
    face_px = int(min(face.width, face.height))
    face_ratio = round((face.width * face.height) / max(1.0, float(w * h)), 4)
    brightness = round(float(gray.mean()), 1)

    norm = cv2.resize(gray, (96, 96), interpolation=cv2.INTER_AREA)
    sharpness = round(float(cv2.Laplacian(norm, cv2.CV_64F).var()), 1)

    margin = max(2, int(min(w, h) * 0.01))
    clipped = (
        face.x <= margin
        or face.y <= margin
        or (face.x + face.width) >= (w - margin)
        or (face.y + face.height) >= (h - margin)
    )
    upper_std = float(norm[:48, :].std())
    lower_std = float(norm[48:, :].std())
    lower_flat = upper_std > 22.0 and lower_std < 5.5
    occluded = bool(clipped or lower_flat)

    code = "ok"
    guidance = "Đang xác minh."
    passed = True

    if face_px < MIN_QUALITY_FACE_PX:
        passed = False
        code = "face_too_small"
        guidance = "Vui lòng di chuyển gần camera hơn."
    elif brightness < MIN_BRIGHTNESS:
        passed = False
        code = "low_light"
        guidance = "Ánh sáng chưa đủ."
    elif brightness > MAX_BRIGHTNESS:
        passed = False
        code = "overexposed"
        guidance = "Ánh sáng quá chói, vui lòng tránh ngược sáng."
    elif sharpness < MIN_SHARPNESS:
        passed = False
        code = "blurry"
        guidance = "Khuôn mặt chưa rõ."
    elif occluded:
        passed = False
        code = "occluded"
        guidance = "Vui lòng giữ trọn khuôn mặt trong khung hình."
    elif abs(float(pose.get("yaw", 0.0))) > MAX_FRONTAL_YAW_DEG or abs(float(pose.get("pitch", 0.0))) > MAX_FRONTAL_PITCH_DEG:
        passed = False
        code = "off_pose"
        guidance = "Vui lòng nhìn thẳng vào camera."

    return {
        "passed": passed,
        "code": code,
        "guidance": guidance,
        "face_px": face_px,
        "face_ratio": face_ratio,
        "brightness": brightness,
        "sharpness": sharpness,
        "occluded": occluded,
    }


def assess_passive_pad(
    image: np.ndarray,
    face: DetectedFace,
    quality: dict[str, Any],
    prev_patch: np.ndarray | None = None,
    pad_model: PassiveAntiSpoofModel | None = None,
) -> tuple[dict[str, Any], np.ndarray | None]:
    """Neural MiniFASNetV2/V1SE + Multi-Cue Signal Presentation Attack Detection.

    Returns ``(pad_report, patch_64)``. ``patch_64`` is an ephemeral 64x64 grayscale
    crop kept only in memory for consecutive-frame static-replay comparison and NEVER
    persisted or returned to clients.
    """
    roi = _extract_face_roi(image, face)
    if roi.size == 0 or min(roi.shape[:2]) < 24:
        return (
            {
                "model_version": PAD_MODEL_VERSION,
                "neural_ready": bool(pad_model and pad_model.ready),
                "real_prob": None,
                "spoof_prob": None,
                "verdict": "inconclusive",
                "reason_codes": ["face_too_small"],
                "cues": {},
            },
            None,
        )

    resized_bgr = cv2.resize(roi, (64, 64), interpolation=cv2.INTER_AREA)
    gray_64 = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2GRAY) if resized_bgr.ndim == 3 else resized_bgr

    # Neural MiniFASNet ensemble prediction (fail-closed if model was expected but unavailable)
    neural: dict[str, Any] | None = None
    if pad_model is not None:
        neural = pad_model.predict(image, face)
        if not neural.get("ready"):
            return (
                {
                    "model_version": PAD_MODEL_VERSION,
                    "neural_ready": False,
                    "real_prob": None,
                    "spoof_prob": None,
                    "verdict": "model_unavailable",
                    "reason_codes": [str(neural.get("error") or "pad_model_unavailable")],
                    "cues": {},
                },
                gray_64,
            )

    degraded_quality = quality.get("code") in {"low_light", "overexposed", "blurry", "face_too_small"}

    # Cue 1: 2D FFT high-frequency periodic energy (screen pixel-grid / moire)
    gray_f = gray_64.astype(np.float32) - float(gray_64.mean())
    window = np.outer(np.hanning(64), np.hanning(64)).astype(np.float32)
    spectrum = np.abs(np.fft.fftshift(np.fft.fft2(gray_f * window)))
    yy, xx = np.ogrid[:64, :64]
    radius = np.sqrt((xx - 32) ** 2 + (yy - 32) ** 2)
    mid_energy = float(spectrum[(radius >= 4) & (radius < 16)].mean()) + 1e-6
    high_band = spectrum[(radius >= 18) & (radius <= 30)]
    high_energy = float(high_band.mean())
    high_peak = float(np.percentile(high_band, 99)) / (high_energy + 1e-6)
    moire_ratio = round(high_energy / mid_energy, 3)

    # Cue 2: YCrCb chrominance variance (printed paper & desaturated screens flatten Cr/Cb)
    ycrcb = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2YCrCb)
    cr_var = float(ycrcb[:, :, 1].var())
    cb_var = float(ycrcb[:, :, 2].var())
    chroma_var = round(cr_var + cb_var, 2)

    # Cue 3: Micro-texture gradient energy
    texture_var = round(float(cv2.Laplacian(gray_64, cv2.CV_64F).var()), 1)

    # Cue 4: Specular screen glare ratio
    hsv = cv2.cvtColor(resized_bgr, cv2.COLOR_BGR2HSV)
    specular_mask = (hsv[:, :, 2] >= 242) & (hsv[:, :, 1] <= 24)
    specular_ratio = round(float(specular_mask.mean()), 4)

    # Cue 5: Consecutive-frame static-replay delta
    temporal_mad: float | None = None
    if prev_patch is not None and prev_patch.shape == gray_64.shape:
        temporal_mad = round(float(np.mean(np.abs(gray_64.astype(np.float32) - prev_patch.astype(np.float32)))), 3)

    suspect_reasons: list[str] = []
    if moire_ratio >= MOIRE_HIGH_THRESHOLD and high_peak >= 4.2:
        suspect_reasons.append("screen_moire_detected")
    if chroma_var < LOW_CHROMA_VAR_THRESHOLD and texture_var < FLAT_TEXTURE_THRESHOLD * 2.5:
        suspect_reasons.append("flat_print_chrominance")
    if specular_ratio >= SPECULAR_GLARE_THRESHOLD and chroma_var < 35.0:
        suspect_reasons.append("screen_specular_glare")
    if temporal_mad is not None and temporal_mad < STATIC_FRAME_MAD_THRESHOLD:
        suspect_reasons.append("static_replay_frame")

    real_prob = neural.get("real_prob") if neural else None
    spoof_prob = neural.get("spoof_prob") if neural else None
    neural_ready = bool(neural and neural.get("ready"))

    if degraded_quality:
        # Never accuse dim/blurry frames of spoofing unless frozen replay OR extreme MiniFASNet spoof
        if "static_replay_frame" in suspect_reasons:
            verdict = "suspected_spoof"
        elif neural_ready and real_prob is not None and real_prob < PAD_EXTREME_SPOOF_THRESHOLD:
            suspect_reasons.append("minifasnet_spoof")
            verdict = "suspected_spoof"
        else:
            verdict = "inconclusive"
            suspect_reasons = [f"quality_{quality['code']}"]
    elif neural_ready and real_prob is not None:
        if real_prob < PAD_SPOOF_THRESHOLD:
            suspect_reasons.append("minifasnet_spoof")
        if (
            "minifasnet_spoof" in suspect_reasons
            or "static_replay_frame" in suspect_reasons
            or len(suspect_reasons) >= 2
            or (moire_ratio >= 0.48 and high_peak >= 5.5)
        ):
            verdict = "suspected_spoof"
        elif real_prob >= PAD_REAL_THRESHOLD and len(suspect_reasons) == 0:
            verdict = "pass"
        else:
            if real_prob < PAD_REAL_THRESHOLD and "minifasnet_inconclusive" not in suspect_reasons:
                suspect_reasons.append("minifasnet_inconclusive")
            verdict = "inconclusive"
    else:
        # Standalone signal-only mode (no MiniFASNet instance supplied): can flag spoofs,
        # never claims neural_ready=True!
        if (
            "static_replay_frame" in suspect_reasons
            or len(suspect_reasons) >= 2
            or (moire_ratio >= 0.48 and high_peak >= 5.5)
        ):
            verdict = "suspected_spoof"
        elif len(suspect_reasons) == 1:
            verdict = "inconclusive"
        else:
            verdict = "pass"

    cues: dict[str, Any] = {
        "moire_ratio": moire_ratio,
        "high_peak": round(high_peak, 2),
        "chroma_var": chroma_var,
        "texture_var": texture_var,
        "specular_ratio": specular_ratio,
        "temporal_mad": temporal_mad,
    }
    if neural_ready:
        cues["minifasnet_real_prob"] = real_prob
        cues["minifasnet_spoof_prob"] = spoof_prob
        cues["minifasnet_models"] = neural.get("models", [])
        cues["per_model_real_prob"] = neural.get("per_model_real_prob", {})

    return (
        {
            "model_version": PAD_MODEL_VERSION,
            "neural_ready": neural_ready,
            "real_prob": real_prob,
            "spoof_prob": spoof_prob,
            "verdict": verdict,
            "reason_codes": suspect_reasons,
            "cues": cues,
        },
        gray_64,
    )


def analyze_face_liveness(
    image: np.ndarray,
    face: DetectedFace,
    *,
    prev_patch: np.ndarray | None = None,
    passive_enabled: bool = True,
    pad_model: PassiveAntiSpoofModel | None = None,
) -> tuple[dict[str, Any], np.ndarray | None]:
    """Run Face Quality + Head Pose + Eye Openness + MiniFASNet Passive PAD on one face."""
    started = time.perf_counter()
    h, w = image.shape[:2]
    pose = estimate_head_pose(face, w, h)
    quality = assess_face_quality(image, face, pose)
    eyes = estimate_eye_openness(image, face)
    if passive_enabled:
        pad, patch_64 = assess_passive_pad(
            image,
            face,
            quality,
            prev_patch=prev_patch,
            pad_model=pad_model,
        )
    else:
        roi = _extract_face_roi(image, face)
        patch_64 = (
            cv2.resize(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY), (64, 64), interpolation=cv2.INTER_AREA)
            if roi.size > 0
            else None
        )
        pad = {
            "model_version": PAD_MODEL_VERSION,
            "neural_ready": False,
            "real_prob": None,
            "spoof_prob": None,
            "verdict": "inconclusive",
            "reason_codes": ["passive_disabled"],
            "cues": {},
        }
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return (
        {
            "model_version": LIVENESS_MODEL_VERSION,
            "quality": quality,
            "pose": pose,
            "eyes": eyes,
            "passive_pad": pad,
            "latency_ms": latency_ms,
        },
        patch_64,
    )
