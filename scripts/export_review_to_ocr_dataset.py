from __future__ import annotations

import argparse
import csv
import random
import shutil
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook


def normalize_text(value: object) -> str:
    return " ".join(str(value or "").strip().split())


def read_review_rows(path: Path) -> list[dict[str, str]]:
    workbook = load_workbook(path, data_only=True)
    sheet = workbook.active
    headers = [cell.value for cell in sheet[1]]
    required = {"sample_id", "field", "text", "crop_path"}
    missing = required - set(headers)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")

    rows: list[dict[str, str]] = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        raw = dict(zip(headers, values))
        text = normalize_text(raw.get("text"))
        crop_path = normalize_text(raw.get("crop_path"))
        if not text or not crop_path:
            continue
        crop = Path(crop_path)
        if not crop.exists():
            print(f"Skipping missing crop: {crop}")
            continue
        rows.append(
            {
                "sample_id": normalize_text(raw.get("sample_id")),
                "field": normalize_text(raw.get("field")),
                "text": text,
                "crop_path": str(crop.resolve()),
            }
        )
    return rows


def split_by_crop(
    exported: list[dict[str, str]],
    valid_ratio: float,
    test_ratio: float,
    seed: int,
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    rng = random.Random(seed)
    shuffled = exported[:]
    rng.shuffle(shuffled)
    test_count = int(round(len(shuffled) * test_ratio))
    valid_count = int(round(len(shuffled) * valid_ratio))
    test_names = {row["image_name"] for row in shuffled[:test_count]}
    valid_names = {row["image_name"] for row in shuffled[test_count : test_count + valid_count]}

    train_rows = [
        row for row in exported if row["image_name"] not in test_names and row["image_name"] not in valid_names
    ]
    valid_rows = [row for row in exported if row["image_name"] in valid_names]
    test_rows = [row for row in exported if row["image_name"] in test_names]
    return train_rows, valid_rows, test_rows


def split_by_sample(
    exported: list[dict[str, str]],
    valid_ratio: float,
    test_ratio: float,
    seed: int,
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    sample_ids = sorted({row["sample_id"] for row in exported})
    rng = random.Random(seed)
    rng.shuffle(sample_ids)

    sample_count = len(sample_ids)
    test_count = int(round(sample_count * test_ratio))
    valid_count = int(round(sample_count * valid_ratio))
    if test_ratio > 0 and sample_count >= 3:
        test_count = max(1, test_count)
    if valid_ratio > 0 and sample_count - test_count >= 2:
        valid_count = max(1, valid_count)
    if test_count + valid_count >= sample_count:
        overflow = test_count + valid_count - sample_count + 1
        valid_count = max(0, valid_count - overflow)

    test_samples = set(sample_ids[:test_count])
    valid_samples = set(sample_ids[test_count : test_count + valid_count])

    train_rows: list[dict[str, str]] = []
    valid_rows: list[dict[str, str]] = []
    test_rows: list[dict[str, str]] = []
    for row in exported:
        if row["sample_id"] in test_samples:
            test_rows.append(row)
        elif row["sample_id"] in valid_samples:
            valid_rows.append(row)
        else:
            train_rows.append(row)
    return train_rows, valid_rows, test_rows


def add_split(rows: list[dict[str, str]], split: str) -> None:
    for row in rows:
        row["split"] = split


def export_dataset(
    rows: list[dict[str, str]],
    output_dir: Path,
    valid_ratio: float,
    test_ratio: float,
    split_mode: str,
    seed: int,
) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    exported: list[dict[str, str]] = []
    used_names: set[str] = set()
    for index, row in enumerate(rows, start=1):
        source = Path(row["crop_path"])
        base_name = f"{row['sample_id']}_{row['field']}{source.suffix.lower() or '.jpg'}"
        target_name = base_name
        suffix = 2
        while target_name in used_names:
            target_name = f"{Path(base_name).stem}_{suffix}{Path(base_name).suffix}"
            suffix += 1
        used_names.add(target_name)
        target = images_dir / target_name
        shutil.copy2(source, target)
        exported.append({**row, "image_name": target_name, "image_relpath": f"images/{target_name}"})

    if split_mode == "sample":
        train_rows, valid_rows, test_rows = split_by_sample(exported, valid_ratio, test_ratio, seed)
    else:
        train_rows, valid_rows, test_rows = split_by_crop(exported, valid_ratio, test_ratio, seed)
    add_split(train_rows, "train")
    add_split(valid_rows, "valid")
    add_split(test_rows, "test")

    write_label_file(output_dir / "train.txt", train_rows)
    write_label_file(output_dir / "valid.txt", valid_rows)
    write_label_file(output_dir / "test.txt", test_rows)
    write_label_file(output_dir / "all.txt", exported)
    write_metadata_csv(output_dir / "metadata.csv", exported)
    write_split_manifest(output_dir / "split_manifest.csv", train_rows, valid_rows, test_rows)

    print(f"Exported {len(exported)} labeled crops")
    print(f"Split mode: {split_mode}")
    print_split_summary("Train", train_rows)
    print_split_summary("Valid", valid_rows)
    print_split_summary("Test", test_rows)
    print(output_dir.resolve())


def write_label_file(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(f"{row['image_relpath']}\t{row['text']}\n")


def write_metadata_csv(path: Path, rows: list[dict[str, str]]) -> None:
    headers = ["image_relpath", "text", "sample_id", "field", "split", "crop_path"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        for row in rows:
            writer.writerow({header: row.get(header, "") for header in headers})


def write_split_manifest(
    path: Path,
    train_rows: list[dict[str, str]],
    valid_rows: list[dict[str, str]],
    test_rows: list[dict[str, str]],
) -> None:
    headers = ["sample_id", "split", "crop_count", "fields"]
    by_sample: dict[str, dict[str, object]] = {}
    for split, rows in (("train", train_rows), ("valid", valid_rows), ("test", test_rows)):
        sample_fields: dict[str, list[str]] = defaultdict(list)
        for row in rows:
            sample_fields[row["sample_id"]].append(row["field"])
        for sample_id, fields in sample_fields.items():
            by_sample[sample_id] = {
                "sample_id": sample_id,
                "split": split,
                "crop_count": len(fields),
                "fields": ", ".join(sorted(fields)),
            }
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        for sample_id in sorted(by_sample):
            writer.writerow(by_sample[sample_id])


def print_split_summary(name: str, rows: list[dict[str, str]]) -> None:
    sample_count = len({row["sample_id"] for row in rows})
    print(f"{name}: {len(rows)} crops / {sample_count} samples")


def main() -> int:
    parser = argparse.ArgumentParser(description="Export reviewed OCR labels to VietOCR/PaddleOCR line dataset.")
    parser.add_argument("--review-file", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--valid-ratio", type=float, default=0.10)
    parser.add_argument("--test-ratio", type=float, default=0.10)
    parser.add_argument("--split-mode", choices=["sample", "crop"], default="sample")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rows = read_review_rows(args.review_file.resolve())
    export_dataset(
        rows,
        args.output_dir.resolve(),
        args.valid_ratio,
        args.test_ratio,
        args.split_mode,
        args.seed,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
