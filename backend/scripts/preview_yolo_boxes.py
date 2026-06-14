from __future__ import annotations

import argparse
from pathlib import Path

import cv2


def main() -> int:
    parser = argparse.ArgumentParser(description="Render YOLO boxes on one image for quick inspection.")
    parser.add_argument("--yolo-dir", default=str(Path(__file__).resolve().parents[2] / "paddle_dataset" / "yolo"))
    parser.add_argument("--image", default="sample001.jpg")
    args = parser.parse_args()

    yolo_dir = Path(args.yolo_dir)
    image_path = _find_file(yolo_dir / "images", args.image)
    label_path = _find_file(yolo_dir / "labels", f"{Path(args.image).stem}.txt")
    class_names = (yolo_dir / "classes.txt").read_text(encoding="utf-8").splitlines()
    image = cv2.imread(str(image_path))
    if image is None:
        raise RuntimeError(f"Cannot read {image_path}")

    height, width = image.shape[:2]
    colors = [
        (37, 99, 235),
        (5, 150, 105),
        (220, 38, 38),
        (147, 51, 234),
        (234, 88, 12),
        (8, 145, 178),
    ]
    for line in label_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        class_id_s, xc_s, yc_s, w_s, h_s = line.split()
        class_id = int(class_id_s)
        xc, yc, box_w, box_h = map(float, [xc_s, yc_s, w_s, h_s])
        x1 = int((xc - box_w / 2) * width)
        y1 = int((yc - box_h / 2) * height)
        x2 = int((xc + box_w / 2) * width)
        y2 = int((yc + box_h / 2) * height)
        color = colors[class_id % len(colors)]
        cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
        label = class_names[class_id] if class_id < len(class_names) else str(class_id)
        cv2.putText(image, label, (x1, max(18, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)

    output_dir = yolo_dir.parent / "reports" / "yolo_previews"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{Path(args.image).stem}_boxes.jpg"
    cv2.imwrite(str(output_path), image)
    print(output_path)
    return 0


def _find_file(root: Path, filename: str) -> Path:
    matches = list(root.rglob(filename))
    if not matches:
        raise FileNotFoundError(filename)
    return matches[0]


if __name__ == "__main__":
    raise SystemExit(main())
