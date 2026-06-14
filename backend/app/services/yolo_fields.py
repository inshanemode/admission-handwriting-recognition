from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.config import settings

logger = logging.getLogger(__name__)

FIELD_NAMES = [
    "aspiration_1",
    "aspiration_2",
    "aspiration_3",
    "date_of_birth",
    "email",
    "high_school",
    "high_school_province_city",
    "permanent_address",
    "phone",
    "province_city",
    "student_name",
    "ward_commune",
]

_YOLO_MODEL: Any | None = None
_YOLO_MODEL_PATH: Path | None = None


@dataclass(frozen=True)
class FieldDetection:
    field: str
    confidence: float
    box: tuple[float, float, float, float]


def detect_field_boxes(image_path: str) -> list[FieldDetection]:
    model_path = _resolve_model_path(settings.yolo_field_model_path)
    if not model_path:
        return []

    try:
        model = _load_model(model_path)
        results = model.predict(
            source=image_path,
            conf=settings.yolo_field_conf_threshold,
            verbose=False,
        )
    except Exception as exc:  # pragma: no cover - depends on optional ultralytics install/runtime
        logger.warning("YOLO field detection failed, falling back to fixed crops: %s", exc)
        return []

    detections: list[FieldDetection] = []
    for result in results:
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        height, width = result.orig_shape[:2]
        for box in boxes:
            class_id = int(box.cls.item())
            if not 0 <= class_id < len(FIELD_NAMES):
                continue
            x1, y1, x2, y2 = [float(value) for value in box.xyxy[0].tolist()]
            detections.append(
                FieldDetection(
                    field=FIELD_NAMES[class_id],
                    confidence=float(box.conf.item()),
                    box=(
                        _clamp_ratio(x1 / width),
                        _clamp_ratio(y1 / height),
                        _clamp_ratio(x2 / width),
                        _clamp_ratio(y2 / height),
                    ),
                )
            )
    return _filter_detections(detections)


def _load_model(model_path: Path) -> Any:
    global _YOLO_MODEL, _YOLO_MODEL_PATH
    if _YOLO_MODEL is not None and _YOLO_MODEL_PATH == model_path:
        return _YOLO_MODEL

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("ultralytics is not installed") from exc

    _YOLO_MODEL = YOLO(str(model_path))
    _YOLO_MODEL_PATH = model_path
    return _YOLO_MODEL


def _filter_detections(detections: list[FieldDetection]) -> list[FieldDetection]:
    by_confidence = sorted(detections, key=lambda detection: detection.confidence, reverse=True)
    kept: list[FieldDetection] = []
    for detection in by_confidence:
        if any(_iou(detection.box, existing.box) >= settings.yolo_field_overlap_threshold for existing in kept):
            continue
        kept.append(detection)

    best_by_field: dict[str, FieldDetection] = {}
    for detection in kept:
        previous = best_by_field.get(detection.field)
        if previous is None or detection.confidence > previous.confidence:
            best_by_field[detection.field] = detection
    return list(best_by_field.values())


def _iou(box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]) -> float:
    left = max(box_a[0], box_b[0])
    top = max(box_a[1], box_b[1])
    right = min(box_a[2], box_b[2])
    bottom = min(box_a[3], box_b[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    if intersection <= 0:
        return 0.0

    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union = area_a + area_b - intersection
    return intersection / union if union else 0.0


def _clamp_ratio(value: float) -> float:
    return max(0.0, min(1.0, value))


def _resolve_model_path(value: str) -> Path | None:
    if not value.strip():
        return None

    raw_path = Path(value)
    candidates = [raw_path] if raw_path.is_absolute() else []
    repo_root = Path(__file__).resolve().parents[3]
    candidates.extend([repo_root / raw_path, Path.cwd() / raw_path])

    for candidate in candidates:
        if candidate.exists():
            return candidate
    logger.info("YOLO field model not found at %s; fixed crops will be used.", value)
    return None
