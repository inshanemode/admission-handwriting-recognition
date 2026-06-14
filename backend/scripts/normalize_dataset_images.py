from __future__ import annotations

import argparse
import csv
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.paddle_ocr import _build_ocr, _parse_paddle_result  # noqa: E402

KEYWORDS = [
    "phieu",
    "dang",
    "hoc",
    "bong",
    "thong",
    "tin",
    "nguyen",
    "vong",
    "cong",
    "hoa",
    "giao",
    "duc",
    "truong",
    "dai",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize scholarship form images before YOLO/OCR labeling.")
    parser.add_argument("--dataset-dir", default=str(Path(__file__).resolve().parents[2] / "paddle_dataset"))
    parser.add_argument("--source-subdir", default="images")
    parser.add_argument("--output-subdir", default="images_normalized")
    parser.add_argument("--orientation-method", choices=["ocr", "fixed"], default="ocr")
    parser.add_argument("--device", choices=["auto", "gpu", "cpu"], default="auto")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset_dir)
    source_dir = dataset_dir / args.source_subdir
    output_dir = dataset_dir / args.output_subdir
    output_dir.mkdir(parents=True, exist_ok=True)
    ocr = _build_ocr(args.device) if args.orientation_method == "ocr" else None

    rows: list[dict[str, object]] = []
    image_paths = [
        path
        for path in sorted(source_dir.iterdir())
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    ]

    for source_path in image_paths:
        image = Image.open(source_path)
        image = ImageOps.exif_transpose(image).convert("RGB")
        original_width, original_height = image.size
        action = "copy"
        orientation_score = ""

        if original_height > original_width:
            if ocr:
                candidates = [
                    ("rotate_ccw_90", image.transpose(Image.Transpose.ROTATE_90)),
                    ("rotate_cw_90", image.transpose(Image.Transpose.ROTATE_270)),
                ]
                action, image, orientation_score = _choose_best_orientation(ocr, candidates)
            else:
                image = image.transpose(Image.Transpose.ROTATE_90)
                action = "rotate_ccw_90"

        output_path = output_dir / f"{source_path.stem}.jpg"
        image.save(output_path, quality=95, optimize=True)
        width, height = image.size
        rows.append(
            {
                "image": source_path.name,
                "output": output_path.name,
                "original_width": original_width,
                "original_height": original_height,
                "original_ratio": round(original_width / original_height, 4),
                "normalized_width": width,
                "normalized_height": height,
                "normalized_ratio": round(width / height, 4),
                "action": action,
                "orientation_score": orientation_score,
            }
        )

    report_path = dataset_dir / "reports" / "image_normalization_report.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ["image"])
        writer.writeheader()
        writer.writerows(rows)

    rotated = sum(1 for row in rows if row["action"] != "copy")
    print(
        {
            "source_dir": str(source_dir),
            "output_dir": str(output_dir),
            "images": len(rows),
            "rotated": rotated,
            "report": str(report_path),
        }
    )
    return 0


def _choose_best_orientation(ocr: object, candidates: list[tuple[str, Image.Image]]) -> tuple[str, Image.Image, str]:
    scored = [(action, image, _orientation_score(ocr, image)) for action, image in candidates]
    scored.sort(key=lambda item: item[2], reverse=True)
    action, image, score = scored[0]
    score_text = "; ".join(f"{candidate_action}={candidate_score:.4f}" for candidate_action, _, candidate_score in scored)
    return action, image, score_text


def _orientation_score(ocr: object, image: Image.Image) -> float:
    image_array = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    height, width = image_array.shape[:2]
    scale = min(1.0, 1400 / max(width, height))
    if scale < 1:
        image_array = cv2.resize(image_array, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as handle:
        temp_path = Path(handle.name)
    try:
        cv2.imwrite(str(temp_path), image_array)
        raw = ocr.predict(str(temp_path))
    finally:
        temp_path.unlink(missing_ok=True)

    items = _parse_paddle_result(raw)
    text = _strip_accents(" ".join(str(item.get("text", "")) for item in items).lower())
    keyword_hits = sum(text.count(keyword) for keyword in KEYWORDS)
    average_confidence = sum(float(item.get("score", 0.0)) for item in items) / max(1, len(items))
    return keyword_hits * 2.0 + average_confidence + min(len(items), 30) * 0.05


def _strip_accents(value: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", value)
    return "".join(character for character in text if unicodedata.category(character) != "Mn")


if __name__ == "__main__":
    raise SystemExit(main())
