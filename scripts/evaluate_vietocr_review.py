from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image


def patch_numpy_for_imgaug() -> None:
    if not hasattr(np, "sctypes"):
        np.sctypes = {
            "float": [np.float16, np.float32, np.float64],
            "int": [np.int8, np.int16, np.int32, np.int64],
            "uint": [np.uint8, np.uint16, np.uint32, np.uint64],
            "complex": [np.complex64, np.complex128],
            "others": [np.bool_, np.bytes_, np.str_, np.object_],
        }

    original_fromstring = np.fromstring

    def fromstring_compatible(data, dtype=float, count=-1, *, sep="", like=None):
        if isinstance(data, (bytes, bytearray, memoryview)) and sep == "":
            return np.frombuffer(data, dtype=dtype, count=count)
        return original_fromstring(data, dtype=dtype, count=count, sep=sep, like=like)

    np.fromstring = fromstring_compatible


def edit_distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (ca != cb),
                )
            )
        previous = current
    return previous[-1]


def read_annotation(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if not line:
                continue
            image_name, text = line.split("\t", 1)
            rows.append((image_name, text))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a VietOCR run on an annotation file.")
    parser.add_argument("--config", required=True)
    parser.add_argument("--weights", required=True)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--annotation", default="valid.txt")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    patch_numpy_for_imgaug()

    from vietocr.tool.config import Cfg
    from vietocr.tool.predictor import Predictor

    data_root = Path(args.data_root)
    annotation_path = data_root / args.annotation
    rows = read_annotation(annotation_path)

    config = Cfg.load_config_from_file(args.config)
    config["weights"] = args.weights
    config["cnn"]["pretrained"] = False
    config["predictor"]["beamsearch"] = False

    predictor = Predictor(config)

    exact = 0
    total_chars = 0
    total_edit = 0
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["image", "ground_truth", "prediction", "exact", "edit_distance"],
        )
        writer.writeheader()
        for image_name, truth in rows:
            image_path = data_root / image_name
            image = Image.open(image_path).convert("RGB")
            prediction = predictor.predict(image)
            distance = edit_distance(truth, prediction)
            is_exact = truth == prediction
            exact += int(is_exact)
            total_chars += max(len(truth), 1)
            total_edit += distance
            writer.writerow(
                {
                    "image": str(image_path),
                    "ground_truth": truth,
                    "prediction": prediction,
                    "exact": int(is_exact),
                    "edit_distance": distance,
                }
            )

    exact_acc = exact / len(rows) if rows else 0.0
    char_acc = 1 - (total_edit / total_chars) if total_chars else 0.0
    print(f"rows={len(rows)}")
    print(f"exact_acc={exact_acc:.4f}")
    print(f"char_acc={char_acc:.4f}")
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
