from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.paddle_ocr import FIELD_CROPS, _crop_ratio, _prepare_crop  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Export OCR field crops without running OCR.")
    parser.add_argument("--dataset-dir", default=str(PROJECT_ROOT / "paddle_dataset"))
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--field", default="")
    parser.add_argument("--tag", default="crop_preview")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset_dir)
    images_dir = dataset_dir / "images"
    output_dir = dataset_dir / "reports" / args.tag
    output_dir.mkdir(parents=True, exist_ok=True)

    fields = [crop for crop in FIELD_CROPS if not args.field or crop.field == args.field]
    images = sorted(images_dir.glob("*.jpg"))[: args.limit]
    for image_path in images:
        image = cv2.imread(str(image_path))
        if image is None:
            continue
        for crop_spec in fields:
            crop = _prepare_crop(_crop_ratio(image, crop_spec.box))
            cv2.imwrite(str(output_dir / f"{image_path.stem}_{crop_spec.field}.jpg"), crop)

    if args.field:
        _write_contact_sheet(output_dir, args.field, output_dir / f"{args.field}_contact_sheet.jpg")
    print(output_dir)
    return 0


def _write_contact_sheet(output_dir: Path, field: str, target_path: Path) -> None:
    crop_paths = sorted(output_dir.glob(f"*_{field}.jpg"))
    if not crop_paths:
        return
    rows = []
    label_height = 34
    for path in crop_paths:
        image = cv2.imread(str(path))
        if image is None:
            continue
        label = np.full((label_height, image.shape[1], 3), 255, dtype=np.uint8)
        cv2.putText(label, path.name.replace(f"_{field}.jpg", ""), (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
        rows.append(np.vstack([label, image]))
    if not rows:
        return
    width = max(row.shape[1] for row in rows)
    padded_rows = []
    for row in rows:
        if row.shape[1] < width:
            pad = np.full((row.shape[0], width - row.shape[1], 3), 255, dtype=np.uint8)
            row = np.hstack([row, pad])
        padded_rows.append(row)
    gap = np.full((16, width, 3), 245, dtype=np.uint8)
    sheet = padded_rows[0]
    for row in padded_rows[1:]:
        sheet = np.vstack([sheet, gap, row])
    cv2.imwrite(str(target_path), sheet)


if __name__ == "__main__":
    raise SystemExit(main())
