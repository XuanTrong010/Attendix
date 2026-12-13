"""CPU benchmark for the face engine. No image or embedding is persisted.

Run from the repository root with the project venv::

    python -m ai_engine.benchmark --frames 30

Frames are synthetic (noise + gradient), so this measures the *cost* of the
pipeline: JPEG decode, detection, SFace inference on an aligned crop and
candidate matching. It says nothing about recognition accuracy.
"""

from __future__ import annotations

import argparse
import ctypes
import statistics
import sys
import time
from ctypes import wintypes

import cv2
import numpy as np

from .config import DEFAULT_MODEL_DIR, resolve_model_paths
from .pipeline import FaceEngine


def working_set_mb() -> float | None:
    """Current process working set on Windows; None elsewhere."""
    if sys.platform != "win32":
        return None

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    current_process = ctypes.windll.kernel32.GetCurrentProcess
    current_process.argtypes = []
    current_process.restype = wintypes.HANDLE
    memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
    memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD]
    memory_info.restype = wintypes.BOOL
    try:
        if not memory_info(current_process(), ctypes.byref(counters), counters.cb):
            return None
    except OSError:
        return None
    return counters.WorkingSetSize / (1024 * 1024)


def synthetic_frame(width: int, height: int, seed: int = 1) -> bytes:
    rng = np.random.default_rng(seed)
    noise = rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
    gradient = np.tile(np.linspace(0, 255, width, dtype=np.uint8), (height, 1))
    frame = cv2.addWeighted(noise, 0.35, cv2.cvtColor(gradient, cv2.COLOR_GRAY2BGR), 0.65, 0)
    ok, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    assert ok
    return buffer.tobytes()


def random_candidates(count: int, model_version: str) -> list[dict]:
    rng = np.random.default_rng(7)
    vectors = rng.normal(size=(count, 128)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return [
        {"student_id": i + 1, "embedding": vectors[i].tolist(), "model_version": model_version}
        for i in range(count)
    ]


def percentiles(samples: list[float]) -> tuple[float, float, float]:
    ordered = sorted(samples)
    median = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]
    return median, p95, ordered[-1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark the face engine on CPU.")
    parser.add_argument("--frames", type=int, default=30, help="frames per resolution")
    parser.add_argument("--candidates", type=int, default=40, help="enrolled students in frame")
    parser.add_argument("--detector", default=None)
    parser.add_argument("--recognizer", default=None)
    args = parser.parse_args(argv)
    if args.frames < 1 or args.candidates < 0:
        parser.error("--frames must be positive and --candidates must be nonnegative")

    detector_path, recognizer_path = resolve_model_paths(args.detector, args.recognizer)
    print(f"models: {detector_path.parent}")

    before = working_set_mb()
    started = time.perf_counter()
    try:
        engine = FaceEngine(detector_path=str(detector_path), recognizer_path=str(recognizer_path))
    except Exception as exc:  # noqa: BLE001 - report, do not hide
        print(f"engine unavailable: {exc.__class__.__name__}: {getattr(exc, 'code', '')}")
        return 2
    load_ms = (time.perf_counter() - started) * 1000.0
    after = working_set_mb()
    print(f"model load: {load_ms:.0f} ms")
    if before is not None and after is not None:
        print(f"working set: {before:.0f} MB -> {after:.0f} MB (+{after - before:.0f} MB)")

    # SFace inference cost on a synthetic aligned crop (timing only).
    crop = np.random.default_rng(3).integers(0, 256, (112, 112, 3), dtype=np.uint8)
    engine._recognizer.embed_aligned(crop)  # warm-up
    samples = []
    for _ in range(args.frames):
        t0 = time.perf_counter()
        engine._recognizer.embed_aligned(crop)  # noqa: SLF001 - benchmark harness
        samples.append((time.perf_counter() - t0) * 1000.0)
    median, p95, peak = percentiles(samples)
    print(f"sface embed 1 crop: median {median:.2f} ms, p95 {p95:.2f} ms, peak {peak:.2f} ms")

    candidates = random_candidates(args.candidates, engine.model_version)
    for width, height in ((640, 480), (800, 600), (1280, 720), (1920, 1080)):
        payload = {"frame_id": 1, "data": synthetic_frame(width, height), "mime_type": "image/jpeg"}
        engine.recognize_frame(payload, candidates, threshold=0.363)  # warm-up
        samples = []
        for frame_id in range(2, args.frames + 2):
            payload["frame_id"] = frame_id
            t0 = time.perf_counter()
            result = engine.recognize_frame(payload, candidates, threshold=0.363)
            samples.append((time.perf_counter() - t0) * 1000.0)
        median, p95, peak = percentiles(samples)
        timing = engine.last_frame_timing
        faces = len(result["faces"])
        detail = ""
        if timing is not None:
            detail = (
                f" [decode {timing.decode_ms:.1f} / detect {timing.detect_ms:.1f}"
                f" / embed {timing.embed_ms:.1f} / match {timing.match_ms:.1f} ms]"
            )
        print(
            f"{width}x{height}: median {median:.1f} ms, p95 {p95:.1f} ms, peak {peak:.1f} ms,"
            f" faces {faces}{detail}"
        )

    engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
