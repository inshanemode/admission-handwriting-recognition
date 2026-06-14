from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from PIL import Image

from gemini_batch_ocr_labels import (
    REVIEW_FIELD_ORDER,
    build_crop_candidates,
    parse_sample_number,
    parse_yolo_label,
    read_review_rows,
    sample_sort_key,
    sort_rows,
    write_csv,
    write_xlsx,
)


def make_existing_text_map(rows: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    text_by_key: dict[tuple[str, str], str] = {}
    for row in rows:
        sample_id = str(row.get("sample_id", "")).strip()
        field = str(row.get("field", "")).strip()
        text = str(row.get("text", "") or "").strip()
        if sample_id and field and text:
            text_by_key[(sample_id, field)] = text
    return text_by_key


def build_all_review_rows(
    images_dir: Path,
    labels_dir: Path,
    crops_dir: Path,
    existing_rows: list[dict[str, Any]],
    padding: float,
) -> list[dict[str, Any]]:
    text_by_key = make_existing_text_map(existing_rows)
    rows: list[dict[str, Any]] = []
    images = sorted(images_dir.glob("sample*.jpg"), key=sample_sort_key)
    for image_path in images:
        sample_id = image_path.stem
        detections = parse_yolo_label(labels_dir / f"{sample_id}.txt")
        if not detections:
            continue

        candidates = build_crop_candidates(
            images_dir=images_dir,
            labels_dir=labels_dir,
            crops_dir=crops_dir,
            existing_keys=set(),
            start_sample=sample_id,
            padding=padding,
            limit=len(detections),
        )
        # build_crop_candidates starts from start_sample and can spill to the next
        # sample when a form has fewer detections than the limit. Keep this exact form.
        for row in candidates:
            if row["sample_id"] != sample_id:
                continue
            key = (str(row["sample_id"]), str(row["field"]))
            row["text"] = text_by_key.get(key, "")
            row["source"] = "manual"
            row["needs_review"] = "yes"
            row["error"] = ""
            rows.append(row)
    return sort_rows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a full manual OCR review workbook from YOLO field crops.")
    parser.add_argument("--images-dir", default="paddle_dataset/images_normalized")
    parser.add_argument("--labels-dir", default="runs/detect/form_fields_v4_images_normalized_filtered/labels")
    parser.add_argument("--output-dir", default="paddle_dataset/ocr_review")
    parser.add_argument("--crops-subdir", default="crops")
    parser.add_argument("--review-file", default="paddle_dataset/ocr_review/ocr_labels_review_gemini_flash_clean_130_142.xlsx")
    parser.add_argument("--padding", type=float, default=0.10)
    args = parser.parse_args()

    root = Path.cwd()
    images_dir = (root / args.images_dir).resolve()
    labels_dir = (root / args.labels_dir).resolve()
    output_dir = (root / args.output_dir).resolve()
    crops_dir = output_dir / args.crops_subdir
    review_file = (root / args.review_file).resolve()
    crops_dir.mkdir(parents=True, exist_ok=True)

    existing_rows = read_review_rows(review_file)
    rows = build_all_review_rows(
        images_dir=images_dir,
        labels_dir=labels_dir,
        crops_dir=crops_dir,
        existing_rows=existing_rows,
        padding=args.padding,
    )
    xlsx_path = write_xlsx(rows, review_file)
    csv_path = write_csv(rows, review_file.with_suffix(".csv"))
    filled = sum(1 for row in rows if str(row.get("text", "")).strip())
    samples = sorted({str(row["sample_id"]) for row in rows}, key=parse_sample_number)
    fields = sorted({str(row["field"]) for row in rows}, key=lambda field: REVIEW_FIELD_ORDER.get(field, 999))

    print(f"Updated XLSX: {xlsx_path}")
    print(f"Updated CSV: {csv_path}")
    print(f"Rows: {len(rows)}")
    print(f"Filled text rows preserved: {filled}")
    print(f"Samples: {samples[0] if samples else ''} - {samples[-1] if samples else ''} ({len(samples)})")
    print(f"Fields: {', '.join(fields)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
