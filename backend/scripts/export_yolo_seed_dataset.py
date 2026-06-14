from __future__ import annotations

import argparse
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.paddle_ocr import FIELD_CROPS  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a seed YOLO dataset from current FIELD_CROPS.")
    parser.add_argument("--dataset-dir", default=str(PROJECT_ROOT / "paddle_dataset"))
    parser.add_argument("--images-subdir", default="images")
    parser.add_argument("--output-subdir", default="yolo")
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    dataset_dir = Path(args.dataset_dir)
    source_images = dataset_dir / args.images_subdir
    yolo_dir = dataset_dir / args.output_subdir
    train_images = yolo_dir / "images" / "train"
    val_images = yolo_dir / "images" / "val"
    train_labels = yolo_dir / "labels" / "train"
    val_labels = yolo_dir / "labels" / "val"
    for path in [train_images, val_images, train_labels, val_labels]:
        path.mkdir(parents=True, exist_ok=True)

    images = sorted(source_images.glob("*.jpg"))
    random.Random(args.seed).shuffle(images)
    val_count = max(1, int(len(images) * args.val_ratio)) if images else 0
    val_set = {image.name for image in images[:val_count]}

    class_names = [crop.field for crop in FIELD_CROPS]
    (yolo_dir / "classes.txt").write_text("\n".join(class_names) + "\n", encoding="utf-8")
    (yolo_dir / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {yolo_dir.as_posix()}",
                "train: images/train",
                "val: images/val",
                "names:",
                *[f"  {index}: {name}" for index, name in enumerate(class_names)],
                "",
            ]
        ),
        encoding="utf-8",
    )

    label_lines = [_to_yolo_line(index, crop.box) for index, crop in enumerate(FIELD_CROPS)]
    for image in images:
        split = "val" if image.name in val_set else "train"
        image_target = (val_images if split == "val" else train_images) / image.name
        label_target = (val_labels if split == "val" else train_labels) / f"{image.stem}.txt"
        shutil.copy2(image, image_target)
        label_target.write_text("\n".join(label_lines) + "\n", encoding="utf-8")

    print(
        {
            "yolo_dir": str(yolo_dir),
            "images": len(images),
            "train": len(images) - val_count,
            "val": val_count,
            "classes": class_names,
        }
    )
    return 0


def _to_yolo_line(class_id: int, box: tuple[float, float, float, float]) -> str:
    left, top, right, bottom = box
    x_center = (left + right) / 2
    y_center = (top + bottom) / 2
    width = right - left
    height = bottom - top
    return f"{class_id} {x_center:.6f} {y_center:.6f} {width:.6f} {height:.6f}"


if __name__ == "__main__":
    raise SystemExit(main())
