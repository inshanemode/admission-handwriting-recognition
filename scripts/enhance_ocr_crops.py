from __future__ import annotations

import argparse
import csv
import shutil
from pathlib import Path

import cv2
import numpy as np
from openpyxl import load_workbook


def odd_kernel(value: int, minimum: int = 15) -> int:
    value = max(minimum, value)
    return value if value % 2 else value + 1


def enhance_crop(image: np.ndarray, target_min_height: int = 110) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    height, width = gray.shape[:2]
    scale = max(2.0, min(4.0, target_min_height / max(1, height)))
    enlarged = cv2.resize(gray, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_CUBIC)

    # Flatten paper shadows before contrast work. This keeps faint handwriting visible.
    blur_kernel = odd_kernel(int(enlarged.shape[0] * 0.65), minimum=31)
    background = cv2.medianBlur(enlarged, blur_kernel)
    normalized = cv2.divide(enlarged, background, scale=255)

    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
    contrasted = clahe.apply(normalized)

    smooth = cv2.GaussianBlur(contrasted, (0, 0), 1.0)
    sharpened = cv2.addWeighted(contrasted, 1.75, smooth, -0.75, 0)

    # Brighten paper while pushing ink and printed guide dots toward black.
    enhanced = sharpened.astype(np.float32)
    enhanced = np.where(enhanced > 218, 255, enhanced)
    enhanced = np.where(enhanced < 205, enhanced * 0.58, enhanced)
    enhanced = np.clip(enhanced, 0, 255).astype(np.uint8)

    return cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)


def clean_for_ocr(image: np.ndarray, min_height: int = 96) -> np.ndarray:
    # 1. Grayscale: OCR does not need ink/background color.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image

    # 2. Upscale short crops. VietOCR tends to behave better with enough glyph height.
    height, width = gray.shape[:2]
    if height < min_height:
        scale = min_height / max(1, height)
        gray = cv2.resize(gray, (int(width * scale), min_height), interpolation=cv2.INTER_CUBIC)

    # 3. Denoise small background speckles without crushing handwriting too much.
    denoised = cv2.fastNlMeansDenoising(gray, h=7)

    # 4. Local contrast for uneven handwritten strokes.
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    contrasted = clahe.apply(denoised)

    # 5. Adaptive threshold: white paper, black ink, robust to scan lighting.
    block_size = max(15, (min(contrasted.shape[:2]) // 2) | 1)
    block_size = min(block_size, 51)
    if block_size % 2 == 0:
        block_size += 1
    binary = cv2.adaptiveThreshold(
        contrasted,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block_size,
        13,
    )

    # 6. Morphological closing on the inverted image connects tiny gaps in black strokes.
    ink = 255 - binary
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel, iterations=1)

    # Remove isolated tiny dots while keeping text strokes; dotted guide lines may remain
    # when they touch handwriting, which is safer than erasing parts of letters.
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    min_area = max(3, int(ink.shape[0] * ink.shape[1] * 0.000015))
    cleaned_ink = np.zeros_like(ink)
    for label in range(1, num_labels):
        x, y, w, h, area = stats[label]
        if area >= min_area or h >= 5 or w >= 5:
            cleaned_ink[labels == label] = 255

    cleaned = 255 - cleaned_ink
    return cv2.cvtColor(cleaned, cv2.COLOR_GRAY2BGR)


def soft_ink_for_ocr(image: np.ndarray, min_height: int = 96) -> np.ndarray:
    # Keep grayscale detail instead of hard binarizing. The goal is to make
    # handwriting dominate while dot leaders / printed guide text fade back.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    height, width = gray.shape[:2]
    if height < min_height:
        scale = min_height / max(1, height)
        gray = cv2.resize(gray, (int(width * scale), min_height), interpolation=cv2.INTER_CUBIC)

    denoised = cv2.fastNlMeansDenoising(gray, h=7)

    blur_kernel = odd_kernel(int(denoised.shape[0] * 0.65), minimum=31)
    background = cv2.medianBlur(denoised, blur_kernel)
    normalized = cv2.divide(denoised, background, scale=255)

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    contrasted = clahe.apply(normalized)

    # Suppress dot leaders only when many small dots line up horizontally.
    dark_mask = (contrasted < 175).astype(np.uint8) * 255
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(dark_mask, connectivity=8)
    small_components: list[tuple[int, int, int]] = []
    for label in range(1, num_labels):
        x, y, w, h, area = stats[label]
        if area <= 90 and w <= max(12, int(contrasted.shape[1] * 0.025)) and h <= max(10, int(contrasted.shape[0] * 0.16)):
            small_components.append((label, int(centroids[label][0]), int(centroids[label][1])))

    dot_labels: set[int] = set()
    row_band = max(4, int(contrasted.shape[0] * 0.045))
    for _, _cx, cy in small_components:
        neighbors = [(label, cx) for label, cx, other_y in small_components if abs(other_y - cy) <= row_band]
        if len(neighbors) < 6:
            continue
        xs = [cx for _, cx in neighbors]
        if max(xs) - min(xs) < contrasted.shape[1] * 0.30:
            continue
        dot_labels.update(label for label, _ in neighbors)

    dot_mask = np.zeros_like(contrasted)
    for label in dot_labels:
        dot_mask[labels == label] = 255
    if dot_labels:
        dot_mask = cv2.dilate(dot_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2)), iterations=1)

    result = contrasted.astype(np.float32)

    # Nonlinear contrast: very dark strokes become darker, mid-gray printed
    # content becomes lighter, and paper becomes white.
    very_dark = result < 105
    mid_dark = (result >= 105) & (result < 205)
    paper = result >= 222
    result[very_dark] *= 0.56
    result[mid_dark] = result[mid_dark] + (230 - result[mid_dark]) * 0.34
    result[paper] = 255
    result[dot_mask > 0] = np.maximum(result[dot_mask > 0], 238)

    result = np.clip(result, 0, 255).astype(np.uint8)
    smooth = cv2.GaussianBlur(result, (0, 0), 0.75)
    result = cv2.addWeighted(result, 1.55, smooth, -0.55, 0)
    return cv2.cvtColor(result, cv2.COLOR_GRAY2BGR)


def process_crops(input_dir: Path, output_dir: Path, mode: str, min_height: int) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted(input_dir.glob("sample*.jpg")):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            continue
        if mode == "clean":
            enhanced = clean_for_ocr(image, min_height=min_height)
        elif mode == "soft":
            enhanced = soft_ink_for_ocr(image, min_height=min_height)
        else:
            enhanced = enhance_crop(image)
        cv2.imwrite(str(output_dir / path.name), enhanced, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        count += 1
    return count


def update_review_paths(review_file: Path, original_dir: Path, enhanced_dir: Path) -> Path:
    backup = review_file.with_name(f"{review_file.stem}.backup_before_enhanced_paths{review_file.suffix}")
    if not backup.exists() and review_file.exists():
        shutil.copy2(review_file, backup)

    workbook = load_workbook(review_file)
    sheet = workbook.active
    headers = [cell.value for cell in sheet[1]]
    crop_col = headers.index("crop_path") + 1
    text_col = headers.index("text") + 1
    sample_col = headers.index("sample_id") + 1

    last_data_row = 1
    for row in range(2, sheet.max_row + 1):
        if sheet.cell(row, sample_col).value not in (None, ""):
            last_data_row = row
    if sheet.max_row > last_data_row:
        sheet.delete_rows(last_data_row + 1, sheet.max_row - last_data_row)

    for row in range(1, sheet.max_row + 1):
        sheet.cell(row, text_col).number_format = "@"

    updated = 0
    for row in range(2, sheet.max_row + 1):
        cell = sheet.cell(row, crop_col)
        if not cell.value:
            continue
        crop_path = Path(str(cell.value))
        target = enhanced_dir / crop_path.name
        if target.exists():
            cell.value = str(target.resolve())
            cell.hyperlink = str(target.resolve())
            cell.style = "Hyperlink"
            updated += 1

    try:
        workbook.save(review_file)
        saved_to = review_file
    except PermissionError:
        saved_to = review_file.with_name(f"{review_file.stem}.pending{review_file.suffix}")
        workbook.save(saved_to)

    csv_path = review_file.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.writer(csv_file)
        for row in sheet.iter_rows(values_only=True):
            if row[0] in (None, "") and row != tuple(headers):
                continue
            writer.writerow(["" if value is None else value for value in row])

    print(f"Updated crop_path rows: {updated}")
    print(f"Review workbook: {saved_to}")
    print(f"Backup workbook: {backup}")
    print(f"CSV: {csv_path}")
    return saved_to


def make_preview(original_dir: Path, enhanced_dir: Path, output_path: Path, names: list[str]) -> None:
    panels = []
    for name in names:
        original = cv2.imread(str(original_dir / name), cv2.IMREAD_COLOR)
        enhanced = cv2.imread(str(enhanced_dir / name), cv2.IMREAD_COLOR)
        if original is None or enhanced is None:
            continue
        original = cv2.resize(original, (enhanced.shape[1], enhanced.shape[0]), interpolation=cv2.INTER_CUBIC)
        label_h = 28
        width = enhanced.shape[1]
        row = np.full((enhanced.shape[0] * 2 + label_h * 2 + 10, width, 3), 255, dtype=np.uint8)
        cv2.putText(row, f"{name} original", (8, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
        row[label_h : label_h + original.shape[0], :] = original
        y = label_h + original.shape[0] + 10
        cv2.putText(row, f"{name} enhanced", (8, y + 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
        row[y + label_h : y + label_h + enhanced.shape[0], :] = enhanced
        panels.append(row)
    if not panels:
        return
    max_width = max(panel.shape[1] for panel in panels)
    padded = []
    for panel in panels:
        if panel.shape[1] < max_width:
            pad = np.full((panel.shape[0], max_width - panel.shape[1], 3), 255, dtype=np.uint8)
            panel = np.concatenate([panel, pad], axis=1)
        padded.append(panel)
    preview = np.concatenate(padded, axis=0)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), preview, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])


def main() -> int:
    parser = argparse.ArgumentParser(description="Enhance OCR crop images for manual review.")
    parser.add_argument("--input-dir", default="paddle_dataset/ocr_review/crops")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--review-file", default="paddle_dataset/ocr_review/ocr_labels_review_gemini_flash_clean_130_142.xlsx")
    parser.add_argument("--mode", choices=["visual", "clean", "soft"], default="soft")
    parser.add_argument("--min-height", type=int, default=96)
    parser.add_argument("--no-update-review", action="store_true")
    args = parser.parse_args()

    root = Path.cwd()
    input_dir = (root / args.input_dir).resolve()
    default_output = {
        "clean": "paddle_dataset/ocr_review/crops_clean",
        "soft": "paddle_dataset/ocr_review/crops_soft",
        "visual": "paddle_dataset/ocr_review/crops_enhanced",
    }[args.mode]
    output_dir = (root / (args.output_dir or default_output)).resolve()
    review_file = (root / args.review_file).resolve()

    count = process_crops(input_dir, output_dir, mode=args.mode, min_height=args.min_height)
    print(f"Processed crops: {count}")
    preview_path = output_dir.parent / f"{args.mode}_preview.png"
    make_preview(
        input_dir,
        output_dir,
        preview_path,
        ["sample001_email.jpg", "sample001_high_school.jpg", "sample017_email.jpg"],
    )
    print(f"Preview: {preview_path}")

    if not args.no_update_review:
        update_review_paths(review_file, input_dir, output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
