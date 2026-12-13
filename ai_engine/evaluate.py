"""Threshold evaluation on a labelled, consented dataset. NOT EVALUATED without data.

This tool never invents numbers. If the dataset is missing or too small it
prints ``NOT EVALUATED`` and exits non-zero. Images are read, processed in
memory and never copied, logged or written anywhere.

Layout (each subdirectory is one identity)::

    dataset/alice/01.jpg 02.jpg 03.jpg 04.jpg 05.jpg
    dataset/bob/01.jpg   02.jpg 03.jpg 04.jpg 05.jpg

The first ``--enroll-count`` photos per person build the profile. The remaining
photos must be separate captures. Each probe is scored twice, with and without
its own identity in the gallery. The latter estimates open-set false matches.

Usage::

    python -m ai_engine.evaluate --dataset path/to/dataset --enroll-count 3
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from .config import EngineConfig, resolve_model_paths
from .detector import FaceDetector
from .image_utils import decode_image
from .pipeline import FaceEngine
from .recognizer import FaceRecognizer
from .schemas import FaceEngineError

SUFFIXES = {".jpg", ".jpeg", ".png"}


def collect(dataset: Path, enroll_count: int) -> tuple[dict[str, list[Path]], dict[str, list[Path]]]:
    enroll: dict[str, list[Path]] = {}
    probes: dict[str, list[Path]] = {}
    for person_dir in sorted(p for p in dataset.iterdir() if p.is_dir()):
        photos = sorted(p for p in person_dir.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES)
        if len(photos) <= enroll_count:
            continue
        enroll[person_dir.name] = photos[:enroll_count]
        probes[person_dir.name] = photos[enroll_count:]
    return enroll, probes


def embedding_for(
    engine: FaceEngine, detector: FaceDetector, recognizer: FaceRecognizer, path: Path
) -> np.ndarray | None:
    """Embed an unambiguous probe with the same face size gate as recognition."""
    config: EngineConfig = engine.config
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    try:
        image = decode_image(path.read_bytes(), mime, config)
        faces = detector.detect(image)
        if len(faces) == 1 and min(faces[0].width, faces[0].height) >= config.min_face_pixels:
            return recognizer.embed(image, faces[0].raw)
    except (OSError, FaceEngineError):
        return None
    return None


def sweep(
    genuine: list[float], impostor: list[float], top1_correct: list[bool], thresholds: np.ndarray
) -> list[dict]:
    genuine_arr = np.asarray(genuine, dtype=np.float64)
    impostor_arr = np.asarray(impostor, dtype=np.float64)
    correct = np.asarray(top1_correct, dtype=bool)
    rows = []
    for threshold in thresholds:
        known_accept = genuine_arr >= threshold
        true_pos = int(np.count_nonzero(known_accept & correct))
        false_pos = int(np.count_nonzero(impostor_arr >= threshold))
        matched = int(np.count_nonzero(known_accept)) + false_pos
        rows.append(
            {
                "threshold": round(float(threshold), 3),
                "precision": (true_pos / matched) if matched else None,
                "recall": true_pos / len(genuine_arr) if len(genuine_arr) else None,
                "false_match_rate": (false_pos / len(impostor_arr)) if len(impostor_arr) else None,
                "unknown_rate": 1.0 - false_pos / len(impostor_arr) if len(impostor_arr) else None,
                "known_unknown_rate": 1.0 - float(np.count_nonzero(known_accept)) / len(genuine_arr)
                if len(genuine_arr) else None,
            }
        )
    return rows


def choose(rows: list[dict], max_fmr: float) -> dict | None:
    usable = [r for r in rows if r["false_match_rate"] is not None and r["false_match_rate"] <= max_fmr]
    if not usable:
        return None
    return max(usable, key=lambda r: (r["recall"] or 0.0, -r["false_match_rate"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate face matching thresholds.")
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--enroll-count", type=int, choices=range(3, 6), default=3)
    parser.add_argument("--max-fmr", type=float, default=0.01)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--detector", default=None)
    parser.add_argument("--recognizer", default=None)
    args = parser.parse_args(argv)
    if not 0 <= args.max_fmr <= 1:
        parser.error("--max-fmr must be between 0 and 1")

    if not args.dataset.is_dir():
        print("NOT EVALUATED: dataset directory not found.")
        return 2
    enroll, probes = collect(args.dataset, args.enroll_count)
    if len(enroll) < 2:
        print("NOT EVALUATED: need at least two identities with more than --enroll-count photos.")
        return 2
    try:
        enrolled_hashes = {hashlib.sha256(path.read_bytes()).digest() for group in enroll.values() for path in group}
        probe_hashes = [hashlib.sha256(path.read_bytes()).digest() for group in probes.values() for path in group]
    except OSError:
        print("NOT EVALUATED: dataset contains unreadable files.")
        return 2
    if enrolled_hashes.intersection(probe_hashes) or len(set(probe_hashes)) != len(probe_hashes):
        print("NOT EVALUATED: duplicate probe files or overlap with enrollment.")
        return 2

    detector_path, recognizer_path = resolve_model_paths(args.detector, args.recognizer)
    try:
        engine = FaceEngine(detector_path=str(detector_path), recognizer_path=str(recognizer_path))
    except Exception as exc:  # noqa: BLE001
        print(f"NOT EVALUATED: engine unavailable ({exc.__class__.__name__}).")
        return 2

    try:
        profiles: dict[str, np.ndarray] = {}
        for person, photos in enroll.items():
            try:
                images = [
                    {"data": p.read_bytes(), "mime_type": "image/png" if p.suffix.lower() == ".png" else "image/jpeg"}
                    for p in photos
                ]
                profile = engine.register_profile(images)
            except (OSError, FaceEngineError):
                continue
            profiles[person] = np.asarray(profile["embedding"], dtype=np.float32)

        if len(profiles) < 2:
            print("NOT EVALUATED: fewer than two usable identities after enrollment.")
            return 2

        names = sorted(profiles)
        matrix = np.stack([profiles[n] for n in names], dtype=np.float64)
        matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
        genuine: list[float] = []
        impostor: list[float] = []
        top1_correct: list[bool] = []
        unusable = 0
        for index, person in enumerate(names):
            for probe_path in probes[person]:
                vector = embedding_for(engine, engine._detector, engine._recognizer, probe_path)  # noqa: SLF001
                if vector is None:
                    unusable += 1
                    genuine.append(float("-inf"))
                    impostor.append(float("-inf"))
                    top1_correct.append(False)
                    continue
                scores = np.clip(matrix @ vector.astype(np.float64), -1.0, 1.0)
                best = int(np.argmax(scores))
                genuine.append(float(scores[best]))
                top1_correct.append(best == index)
                scores[index] = -np.inf
                impostor.append(float(scores.max()))

        if len(genuine) == unusable:
            print("NOT EVALUATED: no usable probe photos.")
            return 2

        thresholds = sorted(set(np.round(np.arange(0.0, 0.951, 0.025), 3)) | {engine.config.default_threshold})
        rows = sweep(genuine, impostor, top1_correct, thresholds)
        best = choose(rows, args.max_fmr)
        output = {
            "identities": len(names),
            "excluded_identities": len(enroll) - len(names),
            "known_probes": len(genuine),
            "held_out_probes": len(impostor),
            "unusable_probes": unusable,
            "max_fmr": args.max_fmr,
            "selected": best,
            "sweep": rows,
        }
        if args.json:
            print(json.dumps(output, indent=2))
        else:
            print(f"identities {len(names)} ({len(enroll) - len(names)} excluded), probes {len(genuine)} ({unusable} unusable)")
            if best is None:
                print(f"no threshold reaches FMR <= {args.max_fmr}")
            else:
                precision = "n/a" if best["precision"] is None else f"{best['precision']:.3f}"
                print(
                    f"selected threshold {best['threshold']}: precision {precision},"
                    f" recall {best['recall']:.3f}, FMR {best['false_match_rate']:.4f},"
                    f" Unknown {best['unknown_rate']:.3f}"
                )
    finally:
        engine.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
