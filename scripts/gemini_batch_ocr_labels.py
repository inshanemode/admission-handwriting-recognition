from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont


FIELD_NAMES = [
    "aspiration_1",
    "aspiration_2",
    "aspiration_3",
    "date_of_birth",
    "email",
    "high_school",
    "high_school_province_city",
    "permanent_address",
    "phone",
    "province_city",
    "student_name",
    "ward_commune",
]

REVIEW_FIELD_ORDER = {
    field: index
    for index, field in enumerate(
        [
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
    )
}

HEADERS = [
    "sample_id",
    "field",
    "text",
    "crop_path",
    "image_path",
    "yolo_confidence",
    "source",
    "needs_review",
    "error",
]


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def sample_sort_key(path: Path) -> tuple[int, str]:
    match = re.search(r"sample(\d+)", path.stem)
    return (int(match.group(1)) if match else 999999, path.name)


def parse_sample_number(sample_id: str) -> int:
    match = re.search(r"sample(\d+)", sample_id)
    return int(match.group(1)) if match else 999999


def parse_yolo_label(label_path: Path) -> list[dict[str, Any]]:
    detections = []
    if not label_path.exists():
        return detections
    for line in label_path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        class_id = int(float(parts[0]))
        if not 0 <= class_id < len(FIELD_NAMES):
            continue
        detections.append(
            {
                "field": FIELD_NAMES[class_id],
                "xc": float(parts[1]),
                "yc": float(parts[2]),
                "w": float(parts[3]),
                "h": float(parts[4]),
                "confidence": float(parts[5]) if len(parts) >= 6 else "",
            }
        )
    return sorted(detections, key=lambda item: REVIEW_FIELD_ORDER.get(item["field"], 999))


def crop_detection(image: Image.Image, detection: dict[str, Any], padding: float) -> Image.Image:
    width, height = image.size
    box_w = detection["w"] * width
    box_h = detection["h"] * height
    left = detection["xc"] * width - box_w / 2
    top = detection["yc"] * height - box_h / 2
    right = detection["xc"] * width + box_w / 2
    bottom = detection["yc"] * height + box_h / 2
    pad_x = box_w * padding
    pad_y = box_h * padding
    crop_box = (
        max(0, int(left - pad_x)),
        max(0, int(top - pad_y)),
        min(width, int(right + pad_x)),
        min(height, int(bottom + pad_y)),
    )
    return image.crop(crop_box)


def normalize_prediction(field: str, value: Any) -> str:
    if value is None:
        return ""
    text = " ".join(str(value).strip().split())
    text = text.strip("\"'` ")
    if text.lower() in {"null", "none", "n/a", "na", "unknown", "unclear"}:
        return ""
    if field == "phone":
        return re.sub(r"\D+", "", text)
    if field == "date_of_birth":
        return text.replace("-", "/").replace(".", "/")
    return text


def extract_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(1))


def read_review_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    workbook = load_workbook(path, data_only=True)
    sheet = workbook.active
    raw_headers = [str(cell.value or "").strip() for cell in sheet[1]]
    indexes = {header: raw_headers.index(header) for header in HEADERS if header in raw_headers}
    rows: list[dict[str, Any]] = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        row = {header: values[indexes[header]] if header in indexes else "" for header in HEADERS}
        if not row["sample_id"] or not row["field"]:
            continue
        rows.append({key: "" if value is None else value for key, value in row.items()})
    return rows


def write_xlsx(rows: list[dict[str, Any]], output_path: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "ocr_labels_review"
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="D9EAF7")

    for row in rows:
        sheet.append([row.get(header, "") for header in HEADERS])
        excel_row = sheet.max_row
        for header in ("crop_path", "image_path"):
            cell = sheet.cell(excel_row, HEADERS.index(header) + 1)
            if cell.value:
                cell.hyperlink = str(cell.value)
                cell.style = "Hyperlink"

    widths = {
        "A": 13,
        "B": 28,
        "C": 42,
        "D": 95,
        "E": 70,
        "F": 16,
        "G": 18,
        "H": 14,
        "I": 45,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{sheet.max_row}"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        workbook.save(output_path)
        return output_path
    except PermissionError:
        fallback_path = output_path.with_name(f"{output_path.stem}.pending{output_path.suffix}")
        workbook.save(fallback_path)
        return fallback_path


def write_csv(rows: list[dict[str, Any]], output_path: Path) -> Path:
    try:
        target = output_path
        csv_file = target.open("w", newline="", encoding="utf-8-sig")
    except PermissionError:
        target = output_path.with_name(f"{output_path.stem}.pending{output_path.suffix}")
        csv_file = target.open("w", newline="", encoding="utf-8-sig")
    with csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)
    return target


def build_crop_candidates(
    images_dir: Path,
    labels_dir: Path,
    crops_dir: Path,
    existing_keys: set[tuple[str, str]],
    start_sample: str,
    padding: float,
    limit: int,
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    images = sorted(images_dir.glob("sample*.jpg"), key=sample_sort_key)
    for image_path in images:
        sample_id = image_path.stem
        if sample_id < start_sample:
            continue
        detections = parse_yolo_label(labels_dir / f"{sample_id}.txt")
        if not detections:
            continue
        with Image.open(image_path).convert("RGB") as image:
            for detection in detections:
                field = detection["field"]
                if (sample_id, field) in existing_keys:
                    continue
                crop_path = crops_dir / f"{sample_id}_{field}.jpg"
                crop = crop_detection(image, detection, padding)
                crop.save(crop_path, quality=95)
                candidates.append(
                    {
                        "sample_id": sample_id,
                        "field": field,
                        "text": "",
                        "crop_path": str(crop_path.resolve()),
                        "image_path": str(image_path.resolve()),
                        "yolo_confidence": detection["confidence"],
                        "source": "gemini_batch",
                        "needs_review": "yes",
                        "error": "",
                    }
                )
                if len(candidates) >= limit:
                    return candidates
    return candidates


def fit_crop(crop: Image.Image, width: int, height: int) -> Image.Image:
    crop = crop.convert("RGB")
    ratio = min(width / crop.width, height / crop.height)
    size = (max(1, int(crop.width * ratio)), max(1, int(crop.height * ratio)))
    return crop.resize(size, Image.Resampling.LANCZOS)


def make_contact_sheet(
    rows: list[dict[str, Any]],
    output_path: Path,
    columns: int,
    cell_width: int,
    cell_height: int,
) -> dict[str, dict[str, Any]]:
    header_h = 32
    gap = 12
    rows_count = (len(rows) + columns - 1) // columns
    sheet_w = columns * cell_width + (columns + 1) * gap
    sheet_h = rows_count * (cell_height + header_h) + (rows_count + 1) * gap
    sheet = Image.new("RGB", (sheet_w, sheet_h), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    id_map: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        label = f"r{index + 1:03d}"
        id_map[label] = row
        grid_row = index // columns
        grid_col = index % columns
        x = gap + grid_col * (cell_width + gap)
        y = gap + grid_row * (cell_height + header_h + gap)
        draw.rectangle([x, y, x + cell_width, y + header_h], fill="#f2f2f2", outline="#111111")
        draw.text((x + 8, y + 9), f"{label} | {row['sample_id']} | {row['field']}", fill="black", font=font)
        draw.rectangle([x, y + header_h, x + cell_width, y + header_h + cell_height], outline="#111111")
        with Image.open(row["crop_path"]) as crop:
            fitted = fit_crop(crop, cell_width - 12, cell_height - 12)
        paste_x = x + (cell_width - fitted.width) // 2
        paste_y = y + header_h + (cell_height - fitted.height) // 2
        sheet.paste(fitted, (paste_x, paste_y))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, quality=92)
    return id_map


def gemini_batch_prompt(rows: list[dict[str, Any]]) -> str:
    items = "\n".join(f"- r{index + 1:03d}: {row['sample_id']} {row['field']}" for index, row in enumerate(rows))
    return (
        "You are reading cropped handwritten Vietnamese form fields for OCR dataset labeling.\n"
        "The image is a contact sheet. Each cell has an id like r001 and a field name in the gray header.\n"
        "Read only the handwritten content inside the crop area. Ignore printed form text, dotted guide lines, "
        "the gray header, and the id label. Do not guess. If a crop is blank, crossed out beyond recognition, "
        "or unreadable, return an empty string.\n"
        "Keep Vietnamese diacritics if visible. For phone, return digits only. For date_of_birth, prefer dd/mm/yyyy. "
        "For email, return the email only.\n\n"
        "Return only JSON with this exact shape:\n"
        "{\"items\":[{\"id\":\"r001\",\"text\":\"...\"}]}\n\n"
        "Items to read:\n"
        f"{items}"
    )


def call_gemini_contact_sheet(image_path: Path, rows: list[dict[str, Any]], model: str, api_key: str, timeout: int) -> dict[str, str]:
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": gemini_batch_prompt(rows)},
                    {"inline_data": {"mime_type": "image/jpeg", "data": encoded}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0,
            "response_mime_type": "application/json",
        },
    }
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            content = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = extract_json(content)
            if isinstance(parsed, dict):
                parsed_items = parsed.get("items", parsed)
            else:
                parsed_items = parsed
            result: dict[str, str] = {}
            if isinstance(parsed_items, list):
                for item in parsed_items:
                    if isinstance(item, dict) and "id" in item:
                        result[str(item["id"])] = str(item.get("text", "") or "")
            elif isinstance(parsed_items, dict):
                result = {str(key): str(value or "") for key, value in parsed_items.items()}
            return result
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code == 429:
                raise RuntimeError("HTTP 429 Too Many Requests") from exc
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 3:
                raise
            time.sleep(4 * (attempt + 1))
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == 3:
                raise
            time.sleep(4 * (attempt + 1))
    raise last_error or RuntimeError("Gemini request failed")


def sort_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda row: (
            parse_sample_number(str(row.get("sample_id", ""))),
            REVIEW_FIELD_ORDER.get(str(row.get("field", "")), 999),
        ),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch label OCR field crops with Gemini contact sheets.")
    parser.add_argument("--images-dir", default="paddle_dataset/images_normalized")
    parser.add_argument("--labels-dir", default="runs/detect/form_fields_v4_images_normalized_filtered/labels")
    parser.add_argument("--output-dir", default="paddle_dataset/ocr_review")
    parser.add_argument("--review-file", default="paddle_dataset/ocr_review/ocr_labels_review_gemini_flash_clean_130_142.xlsx")
    parser.add_argument("--env-file", default="backend/.env")
    parser.add_argument("--model", default="gemini-2.5-pro")
    parser.add_argument("--start-sample", default="sample161")
    parser.add_argument("--target-total", type=int, default=1000)
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--padding", type=float, default=0.10)
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--sleep", type=float, default=1.0)
    args = parser.parse_args()

    root = Path.cwd()
    load_env(root / args.env_file)
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or os.environ.get("VISION_API_KEY")
    if not api_key:
        raise SystemExit("Gemini API key not found in environment or backend/.env")

    images_dir = (root / args.images_dir).resolve()
    labels_dir = (root / args.labels_dir).resolve()
    output_dir = (root / args.output_dir).resolve()
    review_file = (root / args.review_file).resolve()
    crops_dir = output_dir / "crops"
    batches_dir = output_dir / "gemini_batches"
    crops_dir.mkdir(parents=True, exist_ok=True)
    batches_dir.mkdir(parents=True, exist_ok=True)

    existing_rows = read_review_rows(review_file)
    existing_keys = {(str(row["sample_id"]), str(row["field"])) for row in existing_rows}
    needed = max(0, args.target_total - len(existing_rows))
    print(f"Existing rows: {len(existing_rows)}")
    print(f"Target total: {args.target_total}; new rows needed: {needed}")
    if needed == 0:
        rows = sort_rows(existing_rows)
        actual_xlsx = write_xlsx(rows, review_file)
        actual_csv = write_csv(rows, review_file.with_suffix(".csv"))
        print(f"Updated XLSX: {actual_xlsx}")
        print(f"Updated CSV: {actual_csv}")
        return 0

    candidates = build_crop_candidates(
        images_dir=images_dir,
        labels_dir=labels_dir,
        crops_dir=crops_dir,
        existing_keys=existing_keys,
        start_sample=args.start_sample,
        padding=args.padding,
        limit=needed,
    )
    print(f"New crop candidates: {len(candidates)}")

    new_rows: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    for start in range(0, len(candidates), args.batch_size):
        batch = candidates[start : start + args.batch_size]
        batch_index = start // args.batch_size + 1
        sheet_path = batches_dir / f"gemini_batch_{timestamp}_{batch_index:03d}.jpg"
        id_map = make_contact_sheet(batch, sheet_path, columns=3, cell_width=520, cell_height=150)
        print(f"[{batch_index}/{(len(candidates) + args.batch_size - 1) // args.batch_size}] Gemini reading {len(batch)} crops with {args.model} ...", flush=True)
        error = ""
        try:
            predictions = call_gemini_contact_sheet(sheet_path, batch, args.model, api_key, args.timeout)
        except Exception as exc:
            predictions = {}
            error = str(exc)
            print(f"Batch {batch_index} failed: {error}", flush=True)
            if "429" in error or "Too Many Requests" in error:
                skipped_rows.extend(batch)
                print("Stopping early because Gemini quota/rate limit is active.", flush=True)
                break
        for label, row in id_map.items():
            row = dict(row)
            row["text"] = normalize_prediction(str(row["field"]), predictions.get(label, ""))
            row["source"] = args.model
            row["needs_review"] = "yes"
            row["error"] = error
            if error:
                skipped_rows.append(row)
            else:
                new_rows.append(row)
        time.sleep(args.sleep)

    rows = sort_rows(existing_rows + new_rows)
    actual_xlsx = write_xlsx(rows, review_file)
    actual_csv = write_csv(rows, review_file.with_suffix(".csv"))
    print(f"Updated XLSX: {actual_xlsx}")
    print(f"Updated CSV: {actual_csv}")
    print(f"Total rows: {len(rows)}")
    print(f"New rows: {len(new_rows)}")
    print(f"Skipped rows: {len(skipped_rows)}")
    print(f"Filled text rows: {sum(1 for row in rows if str(row.get('text', '')).strip())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
