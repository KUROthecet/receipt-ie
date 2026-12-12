"""Generate EDA tables and plots from canonical receipt JSONL datasets."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import cv2
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


DATASETS = ("cord", "sroie", "wildreceipt")
SPLITS = ("train", "dev", "test")
FIELD_NAMES = (
    "merchant_name",
    "merchant_address",
    "date",
    "time",
    "items",
    "subtotal",
    "tax",
    "total",
)


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=default_root)
    return parser.parse_args()


def percentile(values: list[float], q: float) -> float:
    return float(np.percentile(values, q)) if values else 0.0


def read_gray(path: Path) -> np.ndarray:
    encoded = np.fromfile(path, dtype=np.uint8)
    gray = cv2.imdecode(
        encoded, cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION
    )
    if gray is None:
        raise ValueError(f"Could not decode image: {path}")
    longest = max(gray.shape)
    if longest > 1000:
        scale = 1000 / longest
        gray = cv2.resize(
            gray,
            (max(1, round(gray.shape[1] * scale)), max(1, round(gray.shape[0] * scale))),
            interpolation=cv2.INTER_AREA,
        )
    return gray


def estimate_skew(gray: np.ndarray) -> float:
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    min_length = max(30, gray.shape[1] // 5)
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=50,
        minLineLength=min_length,
        maxLineGap=20,
    )
    if lines is None:
        return 0.0
    angles: list[float] = []
    for x1, y1, x2, y2 in lines[:, 0]:
        angle = math.degrees(math.atan2(float(y2 - y1), float(x2 - x1)))
        angle = ((angle + 90) % 180) - 90
        if abs(angle) <= 30:
            angles.append(angle)
    return float(np.median(angles)) if angles else 0.0


def image_quality(path: Path) -> dict[str, float]:
    gray = read_gray(path)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    return {
        "blur_score": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
        "noise_score": float(
            np.mean(np.abs(gray.astype(np.float32) - blurred.astype(np.float32)))
        ),
        "brightness": float(gray.mean()),
        "skew_degrees": estimate_skew(gray),
    }


def is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return bool(value)
    return True


def load_records(project_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for dataset in DATASETS:
        for split in SPLITS:
            path = project_root / "data" / "processed" / dataset / f"{split}.jsonl"
            with path.open("r", encoding="utf-8") as stream:
                for raw_line in stream:
                    record = json.loads(raw_line)
                    texts = [line["text"] for line in record["ocr_lines"]]
                    nonempty = [text for text in texts if text.strip()]
                    rows.append(
                        {
                            "dataset": dataset,
                            "split": split,
                            "id": record["id"],
                            "image_path": record["image"]["path"],
                            "width": record["image"]["width"],
                            "height": record["image"]["height"],
                            "line_count": len(texts),
                            "ignored_count": sum(
                                1 for line in record["ocr_lines"] if line["ignore"]
                            ),
                            "char_lengths": [len(text) for text in nonempty],
                            "token_lengths": [len(text.split()) for text in nonempty],
                            "labels": [line["label"] for line in record["ocr_lines"]],
                            "fields": record["fields"],
                            "annotated_fields": set(record["annotated_fields"]),
                        }
                    )
    return rows


def build_summary(rows: list[dict[str, Any]]) -> pd.DataFrame:
    output: list[dict[str, Any]] = []
    for dataset in DATASETS:
        for split in SPLITS:
            group = [row for row in rows if row["dataset"] == dataset and row["split"] == split]
            line_counts = [row["line_count"] for row in group]
            char_lengths = [length for row in group for length in row["char_lengths"]]
            token_lengths = [length for row in group for length in row["token_lengths"]]
            total_lines = sum(line_counts)
            output.append(
                {
                    "dataset": dataset,
                    "split": split,
                    "images": len(group),
                    "ocr_lines": total_lines,
                    "lines_mean": round(float(np.mean(line_counts)), 2),
                    "lines_median": round(float(np.median(line_counts)), 2),
                    "lines_p95": round(percentile(line_counts, 95), 2),
                    "chars_mean": round(float(np.mean(char_lengths)), 2),
                    "chars_p95": round(percentile(char_lengths, 95), 2),
                    "tokens_mean": round(float(np.mean(token_lengths)), 2),
                    "ignored_rate": round(
                        sum(row["ignored_count"] for row in group)
                        / max(total_lines, 1),
                        5,
                    ),
                    "width_median": int(np.median([row["width"] for row in group])),
                    "height_median": int(np.median([row["height"] for row in group])),
                }
            )
    return pd.DataFrame(output)


def build_label_distribution(rows: list[dict[str, Any]]) -> pd.DataFrame:
    counts: dict[tuple[str, str, str], int] = {}
    for row in rows:
        for label in row["labels"]:
            name = "null" if label is None else label
            key = (row["dataset"], row["split"], name)
            counts[key] = counts.get(key, 0) + 1
    return pd.DataFrame(
        [
            {"dataset": key[0], "split": key[1], "label": key[2], "count": value}
            for key, value in sorted(counts.items())
        ]
    )


def build_field_coverage(rows: list[dict[str, Any]]) -> pd.DataFrame:
    output: list[dict[str, Any]] = []
    for dataset in DATASETS:
        group = [row for row in rows if row["dataset"] == dataset]
        for field in FIELD_NAMES:
            annotation_name = "items.name" if field == "items" else field
            annotated = sum(
                annotation_name in row["annotated_fields"] for row in group
            )
            nonempty = sum(is_present(row["fields"][field]) for row in group)
            output.append(
                {
                    "dataset": dataset,
                    "field": field,
                    "records": len(group),
                    "annotated_records": annotated,
                    "nonempty_records": nonempty,
                    "nonempty_rate": round(nonempty / max(len(group), 1), 5),
                }
            )
    return pd.DataFrame(output)


def build_quality(
    rows: list[dict[str, Any]], project_root: Path
) -> pd.DataFrame:
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        quality = image_quality(project_root / Path(row["image_path"]))
        output.append(
            {
                "dataset": row["dataset"],
                "split": row["split"],
                "id": row["id"],
                "image_path": row["image_path"],
                **{key: round(value, 4) for key, value in quality.items()},
            }
        )
        if index % 500 == 0:
            print(f"quality: {index}/{len(rows)}", flush=True)
    return pd.DataFrame(output)


def build_quality_candidates(quality: pd.DataFrame) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    specifications = (
        ("blur_candidate", "blur_score", True),
        ("noise_candidate", "noise_score", False),
        ("skew_candidate", "absolute_skew", False),
        ("dark_candidate", "brightness", True),
    )
    working = quality.copy()
    working["absolute_skew"] = working["skew_degrees"].abs()
    for candidate_type, column, ascending in specifications:
        selected = working.sort_values(column, ascending=ascending).head(20).copy()
        selected.insert(0, "candidate_type", candidate_type)
        selected.insert(1, "rank", range(1, len(selected) + 1))
        frames.append(selected)
    return pd.concat(frames, ignore_index=True)


def make_plots(rows: list[dict[str, Any]], quality: pd.DataFrame, output: Path) -> None:
    labels = [f"{dataset}/{split}" for dataset in DATASETS for split in SPLITS]
    values = [
        [row["line_count"] for row in rows if f"{row['dataset']}/{row['split']}" == label]
        for label in labels
    ]
    plt.figure(figsize=(12, 6))
    plt.boxplot(values, tick_labels=labels, showfliers=False)
    plt.xticks(rotation=35, ha="right")
    plt.ylabel("OCR lines per image")
    plt.tight_layout()
    plt.savefig(output / "lines_per_image.png", dpi=160)
    plt.close()

    plt.figure(figsize=(9, 6))
    for dataset in DATASETS:
        lengths = [
            length
            for row in rows
            if row["dataset"] == dataset
            for length in row["char_lengths"]
        ]
        clip = percentile(lengths, 99)
        plt.hist(
            [min(length, clip) for length in lengths],
            bins=60,
            alpha=0.45,
            density=True,
            label=dataset,
        )
    plt.xlabel("Characters per OCR line (clipped at each dataset's p99)")
    plt.ylabel("Density")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output / "text_length_distribution.png", dpi=160)
    plt.close()

    plt.figure(figsize=(9, 6))
    for dataset in DATASETS:
        group = quality[quality["dataset"] == dataset]
        plt.scatter(
            group["blur_score"],
            group["noise_score"],
            s=8,
            alpha=0.45,
            label=dataset,
        )
    plt.xscale("symlog")
    plt.xlabel("Laplacian variance (lower suggests blur)")
    plt.ylabel("High-frequency residual (higher suggests noise)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output / "quality_scatter.png", dpi=160)
    plt.close()


def write_report(
    output: Path,
    summary: pd.DataFrame,
    coverage: pd.DataFrame,
    quality: pd.DataFrame,
) -> None:
    quality_summary = quality.groupby("dataset")[
        ["blur_score", "noise_score", "brightness", "skew_degrees"]
    ].median()
    report = f"""# Receipt dataset EDA

Generated from the canonical JSONL files. The three datasets contain
{int(summary['images'].sum())} images and {int(summary['ocr_lines'].sum())} OCR lines.

## Split summary

{summary.to_markdown(index=False)}

## Field coverage

`annotated_records` reports whether the dataset supervises a field;
`nonempty_records` reports actual non-null content.

{coverage.to_markdown(index=False)}

## Image-quality proxies

These values are heuristics for triage, not ground-truth quality labels. Images
are resized to at most 1000 pixels on the longest side before measurement.
Lower Laplacian variance suggests blur; higher high-frequency residual suggests
noise; Hough-line angle estimates skew. Inspect the candidate images manually
before excluding or augmenting them.

{quality_summary.to_markdown()}

See `quality_candidates.csv` for the 20 strongest candidates in each category.
"""
    (output / "report.md").write_text(report, encoding="utf-8", newline="\n")


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    output = project_root / "reports" / "eda"
    output.mkdir(parents=True, exist_ok=True)

    rows = load_records(project_root)
    summary = build_summary(rows)
    labels = build_label_distribution(rows)
    coverage = build_field_coverage(rows)
    quality = build_quality(rows, project_root)
    candidates = build_quality_candidates(quality)

    summary.to_csv(output / "summary.csv", index=False, encoding="utf-8")
    labels.to_csv(output / "label_distribution.csv", index=False, encoding="utf-8")
    coverage.to_csv(output / "field_coverage.csv", index=False, encoding="utf-8")
    quality.to_csv(output / "image_quality.csv", index=False, encoding="utf-8")
    candidates.to_csv(
        output / "quality_candidates.csv", index=False, encoding="utf-8"
    )
    make_plots(rows, quality, output)
    write_report(output, summary, coverage, quality)
    print(f"EDA complete: {len(rows)} images")
    print(f"output={output}")


if __name__ == "__main__":
    main()
