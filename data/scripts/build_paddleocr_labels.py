"""Build PaddleOCR detection and recognition data from canonical JSONL files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np


SPLITS = ("train", "dev", "test")


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "datasets",
        nargs="*",
        default=["cord", "sroie", "wildreceipt"],
        help="Processed dataset names (default: cord sroie wildreceipt).",
    )
    parser.add_argument("--project-root", type=Path, default=default_root)
    return parser.parse_args()


def read_image(path: Path) -> np.ndarray:
    encoded = np.fromfile(path, dtype=np.uint8)
    # WildReceipt boxes use raw JPEG coordinates even when EXIF requests a
    # display rotation. Ignore EXIF orientation so pixels and labels align.
    image = cv2.imdecode(
        encoded, cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
    )
    if image is None:
        raise ValueError(f"Could not decode image: {path}")
    return image


def write_png(path: Path, image: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise ValueError(f"Could not encode crop: {path}")
    encoded.tofile(path)


def order_points(points: list[list[float]]) -> np.ndarray:
    array = np.asarray(points, dtype=np.float32)
    if array.shape != (4, 2):
        raise ValueError(f"Expected polygon shape (4, 2), found {array.shape}")
    ordered = np.zeros((4, 2), dtype=np.float32)
    coordinate_sum = array.sum(axis=1)
    coordinate_difference = np.diff(array, axis=1).reshape(-1)
    ordered[0] = array[np.argmin(coordinate_sum)]
    ordered[2] = array[np.argmax(coordinate_sum)]
    ordered[1] = array[np.argmin(coordinate_difference)]
    ordered[3] = array[np.argmax(coordinate_difference)]
    if len({tuple(point) for point in ordered.tolist()}) != 4:
        raise ValueError(f"Could not determine four unique polygon corners: {points}")
    return ordered


def perspective_crop(image: np.ndarray, points: list[list[float]]) -> np.ndarray:
    source = order_points(points)
    width = max(
        np.linalg.norm(source[2] - source[3]),
        np.linalg.norm(source[1] - source[0]),
    )
    height = max(
        np.linalg.norm(source[1] - source[2]),
        np.linalg.norm(source[0] - source[3]),
    )
    output_width = max(1, int(round(float(width))))
    output_height = max(1, int(round(float(height))))
    destination = np.asarray(
        [
            [0, 0],
            [output_width - 1, 0],
            [output_width - 1, output_height - 1],
            [0, output_height - 1],
        ],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(source, destination)
    crop = cv2.warpPerspective(
        image,
        transform,
        (output_width, output_height),
        borderMode=cv2.BORDER_REPLICATE,
        flags=cv2.INTER_CUBIC,
    )
    if crop.shape[0] / max(crop.shape[1], 1) >= 1.5:
        crop = np.rot90(crop)
    return np.ascontiguousarray(crop)


def polygon_is_degenerate(points: list[list[float]]) -> bool:
    try:
        ordered = order_points(points)
    except ValueError:
        return True
    width = max(
        np.linalg.norm(ordered[2] - ordered[3]),
        np.linalg.norm(ordered[1] - ordered[0]),
    )
    height = max(
        np.linalg.norm(ordered[1] - ordered[2]),
        np.linalg.norm(ordered[0] - ordered[3]),
    )
    return width < 2 or height < 2


def clean_recognition_text(text: str) -> str:
    return " ".join(text.replace("\t", " ").splitlines()).strip()


def build_split(
    dataset: str,
    split: str,
    project_root: Path,
    output_root: Path,
) -> dict[str, int]:
    input_path = project_root / "data" / "processed" / dataset / f"{split}.jsonl"
    detection_path = output_root / dataset / "detection" / f"{split}.txt"
    recognition_path = output_root / dataset / "recognition" / f"{split}.txt"
    crop_root = output_root / dataset / "recognition" / "crops" / split
    detection_path.parent.mkdir(parents=True, exist_ok=True)
    recognition_path.parent.mkdir(parents=True, exist_ok=True)
    crop_root.mkdir(parents=True, exist_ok=True)

    temporary_detection = detection_path.with_suffix(".txt.tmp")
    temporary_recognition = recognition_path.with_suffix(".txt.tmp")
    stats = {
        "images": 0,
        "detection_boxes": 0,
        "ignored_boxes": 0,
        "degenerate_boxes": 0,
        "recognition_crops": 0,
    }

    try:
        with (
            input_path.open("r", encoding="utf-8") as input_stream,
            temporary_detection.open("w", encoding="utf-8", newline="\n") as det,
            temporary_recognition.open(
                "w", encoding="utf-8", newline="\n"
            ) as rec,
        ):
            for line_number, raw_line in enumerate(input_stream, start=1):
                record = json.loads(raw_line)
                image_relative = record["image"]["path"]
                image_path = project_root / Path(image_relative)
                image = read_image(image_path)
                actual_height, actual_width = image.shape[:2]
                expected = (record["image"]["width"], record["image"]["height"])
                if (actual_width, actual_height) != expected:
                    raise ValueError(
                        f"{input_path}:{line_number}: decoded image size "
                        f"{(actual_width, actual_height)} != record size {expected}"
                    )

                detection_labels: list[dict[str, Any]] = []
                for ocr_line in record["ocr_lines"]:
                    degenerate = polygon_is_degenerate(ocr_line["polygon"])
                    ignored = (
                        ocr_line["ignore"]
                        or not ocr_line["text"].strip()
                        or degenerate
                    )
                    transcription = "###" if ignored else ocr_line["text"]
                    detection_labels.append(
                        {
                            "transcription": transcription,
                            "points": ocr_line["polygon"],
                        }
                    )
                    stats["detection_boxes"] += 1
                    if ignored:
                        stats["ignored_boxes"] += 1
                        if degenerate:
                            stats["degenerate_boxes"] += 1
                        continue

                    recognition_text = clean_recognition_text(ocr_line["text"])
                    if not recognition_text:
                        continue
                    crop = perspective_crop(image, ocr_line["polygon"])
                    crop_name = f"{record['id']}__{ocr_line['id']}.png"
                    crop_path = crop_root / crop_name
                    write_png(crop_path, crop)
                    crop_relative = crop_path.relative_to(project_root).as_posix()
                    rec.write(f"{crop_relative}\t{recognition_text}\n")
                    stats["recognition_crops"] += 1

                det.write(
                    f"{image_relative}\t"
                    f"{json.dumps(detection_labels, ensure_ascii=False, separators=(',', ':'))}\n"
                )
                stats["images"] += 1

        temporary_detection.replace(detection_path)
        temporary_recognition.replace(recognition_path)
    finally:
        if temporary_detection.exists():
            temporary_detection.unlink()
        if temporary_recognition.exists():
            temporary_recognition.unlink()
    return stats


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    output_root = project_root / "data" / "processed" / "paddleocr"
    all_stats: dict[str, dict[str, dict[str, int]]] = {}

    for dataset in args.datasets:
        all_stats[dataset] = {}
        for split in SPLITS:
            stats = build_split(dataset, split, project_root, output_root)
            all_stats[dataset][split] = stats
            print(
                f"{dataset}/{split}: {stats['images']} images, "
                f"{stats['detection_boxes']} boxes, "
                f"{stats['recognition_crops']} recognition crops"
            , flush=True)

    stats_path = output_root / "stats.json"
    stats_path.parent.mkdir(parents=True, exist_ok=True)
    stats_path.write_text(
        json.dumps(all_stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"stats={stats_path}")


if __name__ == "__main__":
    main()
