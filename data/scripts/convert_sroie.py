"""Convert the SROIE dataset to the project's canonical JSONL schema.

The official SROIE test set is preserved. A deterministic development set is
created only from the official training set.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.normalize import clean_text, parse_date, parse_money  # noqa: E402

SCHEMA_VERSION = "1.0.0"
ENTITY_TO_COMMON = {
    "company": "merchant_name",
    "address": "merchant_address",
    "date": "date",
    "total": "total",
}


@dataclass(frozen=True)
class SourceSample:
    source_id: str
    original_split: str
    image_path: Path
    box_path: Path
    entity_path: Path


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-root",
        type=Path,
        default=default_root,
        help="Project root (default: inferred from this script).",
    )
    parser.add_argument(
        "--dev-ratio",
        type=float,
        default=0.10,
        help="Fraction of official training samples assigned to dev (default: 0.10).",
    )
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def project_relative(path: Path, project_root: Path) -> str:
    return path.resolve().relative_to(project_root.resolve()).as_posix()


def normalized_text(value: str) -> str:
    """Normalize only for label matching; output text remains unchanged."""
    return re.sub(r"[^0-9a-z]+", "", value.casefold())


def read_entities(path: Path) -> tuple[dict[str, str | None], set[str]]:
    with path.open("r", encoding="utf-8-sig") as stream:
        raw = json.load(stream)

    present_fields = set(ENTITY_TO_COMMON) & set(raw)
    entities = {
        key: str(raw[key]).strip() if key in raw and raw[key] is not None else None
        for key in ENTITY_TO_COMMON
    }
    return entities, present_fields


def read_ocr_lines(path: Path) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            raw_line = raw_line.rstrip("\r\n")
            if not raw_line.strip():
                continue

            parts = raw_line.split(",", 8)
            if len(parts) != 9:
                raise ValueError(
                    f"{path}:{line_number}: expected 8 coordinates followed by text"
                )
            try:
                coordinates = [int(value.strip()) for value in parts[:8]]
            except ValueError as error:
                raise ValueError(
                    f"{path}:{line_number}: coordinates must be integers"
                ) from error

            polygon = [
                [coordinates[0], coordinates[1]],
                [coordinates[2], coordinates[3]],
                [coordinates[4], coordinates[5]],
                [coordinates[6], coordinates[7]],
            ]
            lines.append(
                {
                    "id": f"line_{len(lines):04d}",
                    "text": parts[8].strip(),
                    "polygon": polygon,
                    "label": None,
                    "source_label": None,
                    "ignore": not bool(parts[8].strip()),
                }
            )
    return lines


def assign_entity_labels(
    ocr_lines: list[dict[str, Any]], entities: dict[str, str | None]
) -> None:
    """Conservatively link SROIE OCR lines to its document-level entities.

    Address lines are labeled when their normalized text is contained in the
    normalized address. For each other scalar field, only the single best line
    is labeled. Fuzzy matching is used for company because the box transcript
    and entity annotation occasionally differ by one OCR character.
    """
    normalized_lines = [normalized_text(line["text"]) for line in ocr_lines]

    address = normalized_text(entities["address"] or "")
    if address:
        for index, line_text in enumerate(normalized_lines):
            if len(line_text) >= 4 and line_text in address:
                ocr_lines[index]["label"] = "merchant_address"
                ocr_lines[index]["source_label"] = "address"

    thresholds = {"company": 0.80, "date": 0.95, "total": 1.0}
    for source_field, threshold in thresholds.items():
        target = normalized_text(entities[source_field] or "")
        if not target:
            continue

        candidates: list[tuple[float, int]] = []
        for index, line_text in enumerate(normalized_lines):
            if not line_text:
                continue
            score = SequenceMatcher(None, line_text, target).ratio()
            candidates.append((score, index))

        if not candidates:
            continue
        best_score, best_index = max(candidates)
        if best_score >= threshold:
            ocr_lines[best_index]["label"] = ENTITY_TO_COMMON[source_field]
            ocr_lines[best_index]["source_label"] = source_field


def discover_samples(raw_root: Path, original_split: str) -> list[SourceSample]:
    split_root = raw_root / original_split
    image_by_id = {
        path.stem: path
        for path in (split_root / "img").iterdir()
        if path.is_file()
    }
    box_by_id = {path.stem: path for path in (split_root / "box").glob("*.txt")}
    entity_by_id = {
        path.stem: path for path in (split_root / "entities").glob("*.txt")
    }

    image_ids = set(image_by_id)
    if image_ids != set(box_by_id) or image_ids != set(entity_by_id):
        missing_boxes = sorted(image_ids - set(box_by_id))
        missing_entities = sorted(image_ids - set(entity_by_id))
        orphan_boxes = sorted(set(box_by_id) - image_ids)
        orphan_entities = sorted(set(entity_by_id) - image_ids)
        raise ValueError(
            f"Unpaired files in {split_root}: "
            f"missing_boxes={missing_boxes[:5]}, "
            f"missing_entities={missing_entities[:5]}, "
            f"orphan_boxes={orphan_boxes[:5]}, "
            f"orphan_entities={orphan_entities[:5]}"
        )

    return [
        SourceSample(
            source_id=source_id,
            original_split=original_split,
            image_path=image_by_id[source_id],
            box_path=box_by_id[source_id],
            entity_path=entity_by_id[source_id],
        )
        for source_id in sorted(image_ids)
    ]


def build_record(
    sample: SourceSample, output_split: str, project_root: Path
) -> dict[str, Any]:
    entities, present_fields = read_entities(sample.entity_path)
    ocr_lines = read_ocr_lines(sample.box_path)
    assign_entity_labels(ocr_lines, entities)

    with Image.open(sample.image_path) as image:
        width, height = image.size

    for line in ocr_lines:
        for x, y in line["polygon"]:
            if x < 0 or y < 0 or x > width or y > height:
                raise ValueError(
                    f"{sample.box_path}: point {(x, y)} is outside image "
                    f"bounds {(width, height)}"
                )

    return {
        "schema_version": SCHEMA_VERSION,
        "id": f"sroie_{output_split}_{sample.source_id}",
        "dataset": "sroie",
        "split": output_split,
        "image": {
            "path": project_relative(sample.image_path, project_root),
            "width": width,
            "height": height,
        },
        "ocr_lines": ocr_lines,
        "fields": {
            "merchant_name": clean_text(entities["company"]),
            "merchant_address": clean_text(entities["address"]),
            "date": parse_date(entities["date"], dayfirst=True),
            "time": None,
            "items": [],
            "subtotal": None,
            "tax": None,
            "total": parse_money(entities["total"]),
        },
        "annotated_fields": [
            ENTITY_TO_COMMON[field]
            for field in ENTITY_TO_COMMON
            if field in present_fields
        ],
        "source": {
            "original_id": sample.source_id,
            "original_split": sample.original_split,
            "annotation_path": project_relative(sample.entity_path, project_root),
        },
    }


def split_training_samples(
    samples: list[SourceSample], dev_ratio: float, seed: int
) -> tuple[list[SourceSample], list[SourceSample]]:
    if not 0 < dev_ratio < 1:
        raise ValueError("--dev-ratio must be strictly between 0 and 1")
    shuffled = list(samples)
    random.Random(seed).shuffle(shuffled)
    dev_count = max(1, round(len(shuffled) * dev_ratio))
    dev_ids = {sample.source_id for sample in shuffled[:dev_count]}
    train = [sample for sample in samples if sample.source_id not in dev_ids]
    dev = [sample for sample in samples if sample.source_id in dev_ids]
    return train, dev


def write_jsonl(
    path: Path,
    samples: Iterable[SourceSample],
    output_split: str,
    project_root: Path,
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    count = 0
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as stream:
            for sample in samples:
                record = build_record(sample, output_split, project_root)
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
                stream.write("\n")
                count += 1
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return count


def write_manifest(path: Path, samples: Iterable[SourceSample]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(f"{sample.source_id}\n" for sample in samples)
    path.write_text(content, encoding="utf-8", newline="\n")


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    raw_root = project_root / "data" / "raw" / "sroie"
    output_root = project_root / "data" / "processed" / "sroie"
    split_root = project_root / "data" / "splits"

    official_train = discover_samples(raw_root, "train")
    official_test = discover_samples(raw_root, "test")
    train, dev = split_training_samples(official_train, args.dev_ratio, args.seed)
    split_samples = {"train": train, "dev": dev, "test": official_test}

    for split, samples in split_samples.items():
        count = write_jsonl(
            output_root / f"{split}.jsonl", samples, split, project_root
        )
        write_manifest(split_root / f"sroie_{split}.txt", samples)
        print(f"sroie/{split}: {count} samples")

    print(f"seed={args.seed} dev_ratio={args.dev_ratio}")
    print(f"output={output_root}")


if __name__ == "__main__":
    main()
