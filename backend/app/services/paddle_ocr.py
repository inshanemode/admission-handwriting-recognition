from __future__ import annotations

import logging
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .form_fields import empty_form_data, normalize_form_payload
from .quality import assess_result
from .yolo_fields import detect_field_boxes

logger = logging.getLogger(__name__)
_OCR_INSTANCE: Any | None = None


@dataclass(frozen=True)
class FieldCrop:
    field: str
    label: str
    box: tuple[float, float, float, float]


FIELD_CROPS = [
    FieldCrop("student_name", "Ho ten", (0.135, 0.405, 0.43, 0.455)),
    FieldCrop("date_of_birth", "Ngay sinh", (0.70, 0.405, 0.95, 0.485)),
    FieldCrop("phone", "SDT", (0.18, 0.455, 0.39, 0.525)),
    FieldCrop("email", "Gmail", (0.55, 0.455, 0.95, 0.53)),
    FieldCrop("permanent_address", "Dia chi thuong tru", (0.30, 0.505, 0.69, 0.575)),
    FieldCrop("ward_commune", "Phuong xa", (0.80, 0.505, 0.96, 0.575)),
    FieldCrop("province_city", "Tinh thanh pho dia chi", (0.20, 0.56, 0.50, 0.635)),
    FieldCrop("high_school", "Truong THPT", (0.25, 0.615, 0.62, 0.69)),
    FieldCrop("high_school_province_city", "Tinh thanh pho truong", (0.80, 0.615, 0.96, 0.69)),
    FieldCrop("aspiration_1", "Nguyen vong 1", (0.25, 0.715, 0.62, 0.775)),
    FieldCrop("aspiration_2", "Nguyen vong 2", (0.25, 0.765, 0.62, 0.825)),
    FieldCrop("aspiration_3", "Nguyen vong 3", (0.25, 0.815, 0.62, 0.875)),
]


def extract_with_paddleocr(
    image_path: str,
    save_debug_crops_to: str | None = None,
    device: str = "auto",
) -> dict[str, Any]:
    image = cv2.imread(image_path)
    if image is None:
        fallback = empty_form_data()
        fallback["processing_error"] = f"Cannot read image: {image_path}"
        return fallback

    ocr = _build_ocr(device=device)
    raw_ocr: dict[str, Any] = {}
    confidences: dict[str, float] = {}
    result: dict[str, Any] = {field.field: "" for field in FIELD_CROPS}
    crop_specs = _field_crops_for_image(image_path)

    debug_dir = Path(save_debug_crops_to) if save_debug_crops_to else None
    if debug_dir:
        debug_dir.mkdir(parents=True, exist_ok=True)

    for crop_spec in crop_specs:
        crop = _crop_ratio(image, crop_spec.box)
        crop = _prepare_crop(crop)
        if debug_dir:
            cv2.imwrite(str(debug_dir / f"{Path(image_path).stem}_{crop_spec.field}.jpg"), crop)
        text_items = _run_ocr_on_crop(ocr, crop)
        raw_ocr[crop_spec.field] = text_items
        text = _join_text_items(text_items)
        result[crop_spec.field] = _clean_field(crop_spec.field, text)
        if text_items:
            confidences[crop_spec.field] = round(sum(item["score"] for item in text_items) / len(text_items), 4)

    normalized = normalize_form_payload(result)
    for extra_field in ["high_school_province_city"]:
        normalized[extra_field] = result.get(extra_field, "")
    quality = assess_result(normalized)
    normalized.update(quality)
    normalized["raw_text"] = "\n".join(
        f"{crop.field}: {result.get(crop.field, '')}" for crop in FIELD_CROPS if result.get(crop.field)
    )
    normalized["ocr_provider"] = "paddleocr"
    normalized["ocr_confidences"] = confidences
    normalized["raw_ocr"] = raw_ocr
    normalized["uncertain_fields"] = _merge_field_lists(
        normalized.get("uncertain_fields", []),
        quality.get("validation_errors", []),
        _low_confidence_fields(confidences),
    )
    return normalized


def _field_crops_for_image(image_path: str) -> list[FieldCrop]:
    detections = detect_field_boxes(image_path)
    detected_by_field = {
        detection.field: FieldCrop(detection.field, detection.field, detection.box)
        for detection in detections
    }
    return [detected_by_field.get(crop.field, crop) for crop in FIELD_CROPS]


def _build_ocr(device: str = "auto") -> Any:
    global _OCR_INSTANCE
    if _OCR_INSTANCE is not None:
        return _OCR_INSTANCE

    os.environ.setdefault("FLAGS_use_mkldnn", "0")
    os.environ.setdefault("FLAGS_use_onednn", "false")
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    try:
        from paddleocr import PaddleOCR
    except ImportError as exc:
        raise RuntimeError(
            "PaddleOCR is not installed. Install paddlepaddle and paddleocr before running this pipeline."
        ) from exc

    resolved_device = _resolve_paddle_device(device)

    constructor_attempts = [
        {
            "lang": "vi",
            "device": resolved_device,
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False,
        },
        {
            "lang": "en",
            "device": resolved_device,
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False,
        },
        {"lang": "vi", "device": resolved_device, "use_textline_orientation": True},
        {"lang": "vi", "device": resolved_device, "use_angle_cls": True, "show_log": False},
        {"lang": "en", "device": resolved_device, "use_angle_cls": True, "show_log": False},
        {"device": resolved_device},
    ]
    last_error: Exception | None = None
    for kwargs in constructor_attempts:
        try:
            _OCR_INSTANCE = PaddleOCR(**kwargs)
            return _OCR_INSTANCE
        except Exception as exc:  # pragma: no cover - depends on installed PaddleOCR version
            last_error = exc
            logger.debug("PaddleOCR init failed with %s", kwargs, exc_info=True)
    raise RuntimeError(f"Cannot initialize PaddleOCR: {last_error}")


def _resolve_paddle_device(device: str) -> str:
    requested = (device or "auto").lower()
    if requested == "cpu":
        return "cpu"
    try:
        import paddle

        has_cuda = paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0
        if requested.startswith("gpu") and not has_cuda:
            raise RuntimeError("GPU was requested, but this PaddlePaddle install cannot see CUDA.")
        resolved = "gpu:0" if has_cuda else "cpu"
        paddle.device.set_device(resolved)
        return resolved
    except RuntimeError:
        raise
    except Exception:
        if requested.startswith("gpu"):
            raise
        return "cpu"


def _crop_ratio(image: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    height, width = image.shape[:2]
    left, top, right, bottom = box
    x1 = max(0, min(width - 1, int(width * left)))
    y1 = max(0, min(height - 1, int(height * top)))
    x2 = max(x1 + 1, min(width, int(width * right)))
    y2 = max(y1 + 1, min(height, int(height * bottom)))
    return image[y1:y2, x1:x2]


def _prepare_crop(crop: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.fastNlMeansDenoising(gray, h=7)
    height, width = gray.shape[:2]
    target_width = max(width * 3, 900)
    scale = min(4.0, target_width / max(1, width))
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    gray = clahe.apply(gray)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def _run_ocr_on_crop(ocr: Any, crop: np.ndarray) -> list[dict[str, Any]]:
    if hasattr(ocr, "ocr"):
        try:
            raw = ocr.ocr(crop, cls=True)
        except TypeError:
            raw = ocr.ocr(crop)
        return _parse_paddle_result(raw)

    if hasattr(ocr, "predict"):
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as handle:
            temp_path = Path(handle.name)
        try:
            cv2.imwrite(str(temp_path), crop)
            raw = ocr.predict(str(temp_path))
        finally:
            temp_path.unlink(missing_ok=True)
        return _parse_paddle_result(raw)

    raise RuntimeError("Unsupported PaddleOCR object: missing ocr() or predict().")


def _parse_paddle_result(raw: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    def visit(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, dict):
            texts = node.get("rec_texts") or node.get("texts")
            scores = node.get("rec_scores") or node.get("scores") or []
            if isinstance(texts, list):
                for index, text in enumerate(texts):
                    score = scores[index] if index < len(scores) else 0.0
                    items.append({"text": str(text).strip(), "score": _safe_float(score)})
                return
            for value in node.values():
                visit(value)
            return
        if hasattr(node, "json"):
            visit(getattr(node, "json"))
            return
        if isinstance(node, (list, tuple)):
            if len(node) >= 2 and isinstance(node[1], (list, tuple)) and len(node[1]) >= 2:
                text, score = node[1][0], node[1][1]
                if isinstance(text, str):
                    items.append({"text": text.strip(), "score": _safe_float(score)})
                    return
            for value in node:
                visit(value)

    visit(raw)
    return [item for item in items if item["text"]]


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _join_text_items(items: list[dict[str, Any]]) -> str:
    return " ".join(str(item["text"]).strip() for item in items if str(item.get("text", "")).strip())


def _clean_field(field: str, value: str) -> str:
    text = re.sub(r"\s+", " ", value or "").strip(" .:-")
    text = _remove_printed_labels(text)
    text = re.sub(r"\.{2,}", " ", text).strip(" .:-")
    if field == "phone":
        return re.sub(r"\D+", "", text)
    if field == "date_of_birth":
        match = re.search(r"(\d{1,2})\s*[\/.\-]\s*(\d{1,2})\s*[\/.\-]\s*(\d{4})", text)
        if match:
            day, month, year = match.groups()
            return f"{int(day):02d}/{int(month):02d}/{year}"
        digits = re.sub(r"\D+", "", text)
        compact = _date_from_digits(digits)
        if compact:
            return compact
    if field == "email":
        return text.replace(" ", "").lower()
    return text


def _date_from_digits(digits: str) -> str:
    if len(digits) == 8:
        candidates = [
            (digits[:2], digits[2:4], digits[4:]),
            (digits[:1], digits[1:3], digits[3:]),
        ]
    elif len(digits) == 7:
        candidates = [(digits[:1], digits[1:3], digits[3:])]
    else:
        return ""

    for day, month, year in candidates:
        if len(year) != 4:
            continue
        day_i = int(day)
        month_i = int(month)
        year_i = int(year)
        if 1 <= day_i <= 31 and 1 <= month_i <= 12 and 1990 <= year_i <= 2020:
            return f"{day_i:02d}/{month_i:02d}/{year_i}"
    return ""


def _remove_printed_labels(text: str) -> str:
    patterns = [
        r"^\d+\s*[.)]?\s*ho\s*ten\s*:?",
        r"^\d+\s*[.)]?\s*sdt\s*:?",
        r"^gmail\s*:?",
        r"^phuong\s*/?\s*xa\s*:?",
        r"^tinh\s*/?\s*thanh\s*pho\s*:?",
        r"^nguyen\s*vong\s*\d\s*:?",
    ]
    comparable_text = _strip_accents(text).lower()
    for pattern in patterns:
        if re.match(pattern, comparable_text):
            return re.sub(pattern, "", comparable_text, count=1).strip(" .:-")
    return text


def _strip_accents(value: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", value)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D")


def _low_confidence_fields(confidences: dict[str, float]) -> list[str]:
    return [field for field, score in confidences.items() if score and score < 0.72]


def _merge_field_lists(*field_lists: list[str]) -> list[str]:
    merged: list[str] = []
    for field_list in field_lists:
        for field in field_list or []:
            if field not in merged:
                merged.append(field)
    return merged
