"""Validate generated PaddleOCR labels, crop paths, and split counts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SPLITS = ("train", "dev", "test")


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "datasets",
        nargs="*",
        default=["cord", "sroie", "wildreceipt"],
    )
    parser.add_argument("--project-root", type=Path, default=default_root)
    return parser.parse_args()


def canonical_count(path: Path) -> int:
    with path.open("r", encoding="utf-8") as stream:
        return sum(1 for line in stream if line.strip())


def validate_detection(
    path: Path, project_root: Path, seen_images: set[str]
) -> tuple[dict[str, int], list[str]]:
    errors: list[str] = []
    images = 0
    boxes = 0
    ignored = 0
    with path.open("r", encoding="utf-8") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            try:
                image_path, raw_labels = raw_line.rstrip("\n").split("\t", 1)
                labels = json.loads(raw_labels)
            except (ValueError, json.JSONDecodeError) as error:
                errors.append(f"{path}:{line_number}: malformed detection line: {error}")
                continue

            if image_path in seen_images:
                errors.append(f"{path}:{line_number}: duplicate image path {image_path}")
            seen_images.add(image_path)
            if not (project_root / Path(image_path)).is_file():
                errors.append(f"{path}:{line_number}: image not found: {image_path}")
            if not isinstance(labels, list):
                errors.append(f"{path}:{line_number}: labels must be a JSON array")
                continue

            for label_index, label in enumerate(labels):
                points = label.get("points") if isinstance(label, dict) else None
                text = label.get("transcription") if isinstance(label, dict) else None
                if not isinstance(points, list) or len(points) != 4:
                    errors.append(
                        f"{path}:{line_number}: label {label_index} has invalid points"
                    )
                if not isinstance(text, str):
                    errors.append(
                        f"{path}:{line_number}: label {label_index} has invalid text"
                    )
                elif text == "###":
                    ignored += 1
                boxes += 1
            images += 1
    return {"images": images, "detection_boxes": boxes, "ignored_boxes": ignored}, errors


def validate_recognition(
    path: Path, project_root: Path, seen_crops: set[str]
) -> tuple[int, list[str]]:
    errors: list[str] = []
    crops = 0
    with path.open("r", encoding="utf-8") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            try:
                crop_path, text = raw_line.rstrip("\n").split("\t", 1)
            except ValueError:
                errors.append(f"{path}:{line_number}: missing tab separator")
                continue
            if not text.strip():
                errors.append(f"{path}:{line_number}: empty recognition text")
            if crop_path in seen_crops:
                errors.append(f"{path}:{line_number}: duplicate crop path {crop_path}")
            seen_crops.add(crop_path)
            crop = project_root / Path(crop_path)
            if not crop.is_file() or crop.stat().st_size == 0:
                errors.append(f"{path}:{line_number}: crop missing or empty: {crop_path}")
            crops += 1
    return crops, errors


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    canonical_root = project_root / "data" / "processed"
    paddle_root = canonical_root / "paddleocr"
    all_stats: dict[str, dict[str, dict[str, int]]] = {}
    failures: list[str] = []
    seen_images: set[str] = set()
    seen_crops: set[str] = set()

    for dataset in args.datasets:
        all_stats[dataset] = {}
        for split in SPLITS:
            canonical_path = canonical_root / dataset / f"{split}.jsonl"
            detection_path = paddle_root / dataset / "detection" / f"{split}.txt"
            recognition_path = (
                paddle_root / dataset / "recognition" / f"{split}.txt"
            )
            if not detection_path.is_file() or not recognition_path.is_file():
                failures.append(f"Missing PaddleOCR labels for {dataset}/{split}")
                continue

            det_stats, det_errors = validate_detection(
                detection_path, project_root, seen_images
            )
            recognition_crops, rec_errors = validate_recognition(
                recognition_path, project_root, seen_crops
            )
            failures.extend(det_errors)
            failures.extend(rec_errors)
            expected_images = canonical_count(canonical_path)
            if det_stats["images"] != expected_images:
                failures.append(
                    f"{dataset}/{split}: {det_stats['images']} detection images, "
                    f"expected {expected_images} canonical records"
                )
            det_stats["recognition_crops"] = recognition_crops
            all_stats[dataset][split] = det_stats
            print(
                f"{dataset}/{split}: {det_stats['images']} images, "
                f"{det_stats['detection_boxes']} boxes, "
                f"{recognition_crops} crops"
            )

    if failures:
        preview = "\n".join(failures[:50])
        suffix = "" if len(failures) <= 50 else f"\n... {len(failures) - 50} more"
        raise SystemExit(
            f"PaddleOCR validation failed with {len(failures)} error(s):\n"
            f"{preview}{suffix}"
        )

    stats_path = paddle_root / "stats.json"
    stats_path.write_text(
        json.dumps(all_stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        f"Validation passed: {len(seen_images)} images, "
        f"{len(seen_crops)} recognition crops"
    )
    print(f"stats={stats_path}")


if __name__ == "__main__":
    main()
