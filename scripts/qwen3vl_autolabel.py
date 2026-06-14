from __future__ import annotations

import argparse
import base64
import csv
import mimetypes
import re
import time
from pathlib import Path

import requests


FIELD_PROMPTS = {
    "student_name": "Read the handwritten Vietnamese full name in this crop. Output only the name, no explanation.",
    "date_of_birth": "Read the handwritten date of birth in this crop. Output only the date, preferably dd/mm/yyyy. No explanation.",
    "phone": "Read the handwritten phone number in this crop. Output only digits, no spaces, no explanation.",
    "email": "Read the handwritten email address in this crop. Output only the email, no explanation.",
    "permanent_address": "Read the handwritten permanent address text in this crop. Output only the text, no explanation.",
    "ward_commune": "Read the handwritten ward or commune in this crop. Output only the text, no explanation.",
    "province_city": "Read the handwritten province or city in this crop. Output only the text, no explanation.",
    "high_school": "Read the handwritten high school name in this crop. Output only the text, no explanation.",
    "high_school_province_city": "Read the handwritten high school province or city in this crop. Output only the text, no explanation.",
    "aspiration_1": "Read the handwritten major or first aspiration text in this crop. Output only the text, no explanation.",
    "aspiration_2": "Read the handwritten second aspiration text in this crop. Output only the text, no explanation.",
    "aspiration_3": "Read the handwritten third aspiration text in this crop. Output only the text, no explanation.",
}


FIELD_ORDER = {
    field: idx
    for idx, field in enumerate(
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


def infer_sample_and_field(path: Path) -> tuple[str, str]:
    match = re.match(r"^(sample\d+)_(.+)$", path.stem)
    if not match:
        return path.stem, ""
    return match.group(1), match.group(2)


def normalize_prediction(field: str, text: str) -> str:
    text = " ".join(text.strip().split())
    text = text.strip("\"'` ")
    if field == "phone":
        return re.sub(r"\D+", "", text)
    if field == "date_of_birth":
        text = text.replace("-", "/").replace(".", "/")
    return text


def image_data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def call_qwen(server_url: str, image_path: Path, field: str, timeout: int) -> str:
    prompt = FIELD_PROMPTS.get(field, "Read the handwritten text in this crop. Output only the text, no explanation.")
    payload = {
        "model": "qwen3vl-local",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url(image_path)}},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 96,
    }
    response = requests.post(f"{server_url.rstrip('/')}/v1/chat/completions", json=payload, timeout=timeout)
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return normalize_prediction(field, content)


def iter_images(input_dir: Path, sample_prefix: str | None) -> list[Path]:
    images = [p for p in input_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    if sample_prefix:
        prefixes = {part.strip() for part in sample_prefix.split(",") if part.strip()}
        images = [p for p in images if infer_sample_and_field(p)[0] in prefixes]
    return sorted(images, key=lambda p: (infer_sample_and_field(p)[0], FIELD_ORDER.get(infer_sample_and_field(p)[1], 999), p.name))


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-label YOLO field crops with a local Qwen3-VL llama-server.")
    parser.add_argument("--input-dir", required=True, type=Path, help="Directory containing sampleNNN_field.jpg crops.")
    parser.add_argument("--output", required=True, type=Path, help="CSV output path.")
    parser.add_argument("--server-url", default="http://127.0.0.1:8088", help="Local llama-server URL.")
    parser.add_argument("--sample-prefix", help="Comma-separated sample ids, for example sample130,sample131.")
    parser.add_argument("--limit", type=int, help="Maximum number of crops to label.")
    parser.add_argument("--timeout", type=int, default=300, help="Request timeout in seconds.")
    args = parser.parse_args()

    input_dir = args.input_dir.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    images = iter_images(input_dir, args.sample_prefix)
    if args.limit:
        images = images[: args.limit]

    rows = []
    for index, image_path in enumerate(images, start=1):
        sample_id, field = infer_sample_and_field(image_path)
        started = time.time()
        try:
            prediction = call_qwen(args.server_url, image_path, field, args.timeout)
            error = ""
        except Exception as exc:  # Keep batch labeling resumable.
            prediction = ""
            error = str(exc)
        seconds = round(time.time() - started, 2)
        rows.append(
            {
                "crop_path": str(image_path),
                "sample_id": sample_id,
                "field": field,
                "text": prediction,
                "seconds": seconds,
                "error": error,
            }
        )
        print(f"[{index}/{len(images)}] {image_path.name}\t{seconds}s\t{prediction or error}")

    with output.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["crop_path", "sample_id", "field", "text", "seconds", "error"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
