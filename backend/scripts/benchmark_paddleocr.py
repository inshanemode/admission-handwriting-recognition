from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.paddle_ocr import extract_with_paddleocr  # noqa: E402
from app.services.postprocess import comparable  # noqa: E402


BENCHMARK_FIELDS = [
    "student_name",
    "date_of_birth",
    "phone",
    "email",
    "permanent_address",
    "ward_commune",
    "province_city",
    "high_school",
    "high_school_province_city",
    "aspiration_1",
    "aspiration_2",
    "aspiration_3",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PaddleOCR against paddle_dataset labels.")
    parser.add_argument("--dataset-dir", default=str(PROJECT_ROOT / "paddle_dataset"))
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--debug-crops", action="store_true")
    parser.add_argument("--device", choices=["auto", "gpu", "cpu"], default="auto")
    parser.add_argument("--tag", default="")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset_dir)
    images_dir = dataset_dir / "images"
    labels_path = dataset_dir / "labels.xlsx"
    report_dir = dataset_dir / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    labels = _read_labels(labels_path)
    labeled_rows = [row for row in labels if _has_label(row)]
    if args.limit > 0:
        labeled_rows = labeled_rows[: args.limit]

    if not labeled_rows:
        print("No labeled rows found in labels.xlsx.")
        return 1

    predictions: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []

    for row in labeled_rows:
        image_name = row["image"]
        image_path = images_dir / image_name
        if not image_path.exists():
            comparisons.append({"image": image_name, "field": "__image__", "status": "missing_image"})
            continue

        debug_dir = report_dir / "debug_crops" if args.debug_crops else None
        try:
            predicted = extract_with_paddleocr(
                str(image_path),
                str(debug_dir) if debug_dir else None,
                device=args.device,
            )
        except Exception as exc:
            comparisons.append({"image": image_name, "field": "__ocr__", "status": "error", "error": str(exc)})
            continue

        prediction_row = {"image": image_name}
        for field in BENCHMARK_FIELDS:
            prediction_row[field] = predicted.get(field, "")
        prediction_row["raw_text"] = predicted.get("raw_text", "")
        prediction_row["uncertain_fields"] = ", ".join(predicted.get("uncertain_fields", []))
        predictions.append(prediction_row)

        for field in BENCHMARK_FIELDS:
            expected = str(row.get(field, "") or "").strip()
            if not expected or "?" in expected:
                continue
            actual = str(predicted.get(field, "") or "").strip()
            comparisons.append(
                {
                    "image": image_name,
                    "field": field,
                    "expected": expected,
                    "actual": actual,
                    "status": "match" if _matches(field, expected, actual) else "mismatch",
                }
            )

    tag = args.tag.strip() or datetime.now().strftime("%Y%m%d_%H%M%S")
    predictions_path = report_dir / f"paddle_predictions_{tag}.csv"
    comparisons_path = report_dir / f"paddle_comparison_{tag}.csv"
    summary_path = report_dir / f"paddle_summary_{tag}.json"
    _write_csv(predictions_path, predictions)
    _write_csv(comparisons_path, comparisons)

    summary = _build_summary(comparisons)
    summary["labeled_images"] = len(labeled_rows)
    summary["prediction_rows"] = len(predictions)
    summary["predictions_path"] = str(predictions_path)
    summary["comparisons_path"] = str(comparisons_path)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if predictions else 2


def _read_labels(labels_path: Path) -> list[dict[str, Any]]:
    workbook = load_workbook(labels_path, data_only=True)
    sheet = workbook["labels"]
    headers = [str(cell.value or "").strip() for cell in sheet[1]]
    rows: list[dict[str, Any]] = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        row = {headers[index]: values[index] if index < len(values) else "" for index in range(len(headers))}
        if row.get("image"):
            rows.append(row)
    return rows


def _has_label(row: dict[str, Any]) -> bool:
    return any(str(row.get(field, "") or "").strip() for field in BENCHMARK_FIELDS)


def _matches(field: str, expected: str, actual: str) -> bool:
    if field in {"phone", "date_of_birth", "email"}:
        return _compact(expected) == _compact(actual)
    return comparable(expected) == comparable(actual)


def _compact(value: str) -> str:
    return "".join(str(value or "").lower().split())


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _build_summary(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    score_rows = [row for row in comparisons if row.get("status") in {"match", "mismatch"}]
    by_field: dict[str, dict[str, int]] = {}
    for row in score_rows:
        field = str(row["field"])
        bucket = by_field.setdefault(field, {"match": 0, "mismatch": 0, "total": 0})
        bucket[str(row["status"])] += 1
        bucket["total"] += 1
    for bucket in by_field.values():
        bucket["accuracy_pct"] = round((bucket["match"] / bucket["total"]) * 100, 2) if bucket["total"] else 0
    total = len(score_rows)
    matches = sum(1 for row in score_rows if row["status"] == "match")
    return {
        "total_fields_scored": total,
        "matches": matches,
        "mismatches": total - matches,
        "accuracy_pct": round((matches / total) * 100, 2) if total else 0,
        "by_field": by_field,
        "errors": [row for row in comparisons if row.get("status") == "error"],
    }


if __name__ == "__main__":
    raise SystemExit(main())
