from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.services.postprocess import postprocess_field, should_call_vision  # noqa: E402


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


def field_from_image(value: str) -> str:
    stem = Path(value).stem
    return re.sub(r"^sample\d+_", "", stem)


def update_metrics(metrics: dict[str, float], truth: str, prediction: str) -> None:
    metrics["rows"] += 1
    metrics["exact"] += int(truth == prediction)
    metrics["edit_distance"] += edit_distance(truth, prediction)
    metrics["chars"] += max(len(truth), 1)


def rates(metrics: dict[str, float]) -> tuple[float, float]:
    rows = metrics["rows"]
    chars = metrics["chars"]
    exact = metrics["exact"] / rows if rows else 0.0
    char_acc = 1 - metrics["edit_distance"] / chars if chars else 0.0
    return exact, char_acc


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate prediction CSV before and after field post-processing.")
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--output-summary", required=True, type=Path)
    parser.add_argument("--output-details", required=True, type=Path)
    args = parser.parse_args()

    by_field: dict[str, dict[str, dict[str, float]]] = defaultdict(
        lambda: {
            "raw": defaultdict(float),
            "post": defaultdict(float),
            "vision": defaultdict(float),
        }
    )
    overall = {
        "raw": defaultdict(float),
        "post": defaultdict(float),
        "vision": defaultdict(float),
    }

    details: list[dict[str, str]] = []
    with args.predictions.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            field = field_from_image(row.get("image", ""))
            truth_raw = row.get("ground_truth") or row.get("actual") or ""
            prediction_raw = row.get("prediction") or ""
            truth_post, truth_valid, truth_score = postprocess_field(field, truth_raw)
            prediction_post, prediction_valid, prediction_score = postprocess_field(field, prediction_raw)
            vision_needed = should_call_vision(field, prediction_raw)

            update_metrics(by_field[field]["raw"], truth_raw, prediction_raw)
            update_metrics(by_field[field]["post"], truth_post, prediction_post)
            by_field[field]["vision"]["candidates"] += int(vision_needed)

            update_metrics(overall["raw"], truth_raw, prediction_raw)
            update_metrics(overall["post"], truth_post, prediction_post)
            overall["vision"]["candidates"] += int(vision_needed)

            details.append(
                {
                    "image": row.get("image", ""),
                    "field": field,
                    "ground_truth_raw": truth_raw,
                    "prediction_raw": prediction_raw,
                    "ground_truth_post": truth_post,
                    "prediction_post": prediction_post,
                    "prediction_valid": str(bool(prediction_valid)).lower(),
                    "prediction_score": f"{prediction_score:.4f}",
                    "vision_candidate": str(bool(vision_needed)).lower(),
                    "raw_exact": str(int(truth_raw == prediction_raw)),
                    "post_exact": str(int(truth_post == prediction_post)),
                }
            )

    args.output_summary.parent.mkdir(parents=True, exist_ok=True)
    with args.output_summary.open("w", encoding="utf-8-sig", newline="") as handle:
        headers = [
            "field",
            "rows",
            "raw_exact",
            "raw_char_acc",
            "post_exact",
            "post_char_acc",
            "vision_candidates",
            "vision_candidate_rate",
        ]
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()

        def write_row(field: str, metric_group: dict[str, dict[str, float]]) -> None:
            raw_exact, raw_char = rates(metric_group["raw"])
            post_exact, post_char = rates(metric_group["post"])
            rows = int(metric_group["raw"]["rows"])
            candidates = int(metric_group["vision"]["candidates"])
            writer.writerow(
                {
                    "field": field,
                    "rows": rows,
                    "raw_exact": f"{raw_exact:.4f}",
                    "raw_char_acc": f"{raw_char:.4f}",
                    "post_exact": f"{post_exact:.4f}",
                    "post_char_acc": f"{post_char:.4f}",
                    "vision_candidates": candidates,
                    "vision_candidate_rate": f"{(candidates / rows if rows else 0):.4f}",
                }
            )

        write_row("__overall__", overall)
        for field in sorted(by_field):
            write_row(field, by_field[field])

    args.output_details.parent.mkdir(parents=True, exist_ok=True)
    with args.output_details.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(details[0].keys()) if details else ["image"])
        writer.writeheader()
        writer.writerows(details)

    print(args.output_summary)
    print(args.output_details)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
