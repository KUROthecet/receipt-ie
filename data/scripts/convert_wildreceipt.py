"""Convert WildReceipt to the project's canonical JSONL schema."""

from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.normalize import (  # noqa: E402
    clean_text,
    parse_date,
    parse_money,
    parse_quantity,
    parse_time,
)

SCHEMA_VERSION = "1.0.0"
LINE_LABEL_MAP = {
    "Store_name_value": "merchant_name",
    "Store_name_key": "merchant_name",
    "Store_addr_value": "merchant_address",
    "Store_addr_key": "merchant_address",
    "Date_value": "date",
    "Date_key": "date",
    "Time_value": "time",
    "Time_key": "time",
    "Prod_item_value": "item_name",
    "Prod_item_key": "item_name",
    "Prod_quantity_value": "item_quantity",
    "Prod_quantity_key": "item_quantity",
    "Prod_price_value": "item_total_price",
    "Prod_price_key": "item_total_price",
    "Subtotal_value": "subtotal",
    "Subtotal_key": "subtotal",
    "Tax_value": "tax",
    "Tax_key": "tax",
    "Total_value": "total",
    "Total_key": "total",
    "Ignore": "ignore",
}
ANNOTATED_FIELDS = [
    "merchant_name",
    "merchant_address",
    "date",
    "time",
    "items.name",
    "items.quantity",
    "items.total_price",
    "subtotal",
    "tax",
    "total",
]


@dataclass(frozen=True)
class SourceSample:
    source_id: str
    original_split: str
    annotation_line: int
    annotation_path: Path
    image_path: Path
    data: dict[str, Any]


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=default_root)
    parser.add_argument("--dev-ratio", type=float, default=0.10)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def project_relative(path: Path, project_root: Path) -> str:
    return path.resolve().relative_to(project_root.resolve()).as_posix()


def resolve_image(raw_root: Path, relative_name: str) -> Path:
    requested = raw_root / relative_name
    if requested.is_file():
        return requested

    # One official test entry contains a filename accidentally repeated and
    # concatenated. Recover it only when exactly one filename in the requested
    # directory is a substring of the malformed name.
    candidates = [
        path
        for path in requested.parent.iterdir()
        if path.is_file() and path.name in requested.name
    ]
    if len(candidates) == 1:
        return candidates[0]
    raise FileNotFoundError(
        f"Cannot resolve image {relative_name!r}; repair candidates={candidates}"
    )


def load_samples(raw_root: Path, original_split: str) -> list[SourceSample]:
    annotation_path = raw_root / f"{original_split}.txt"
    samples: list[SourceSample] = []
    with annotation_path.open("r", encoding="utf-8-sig") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            data = json.loads(raw_line)
            image_path = resolve_image(raw_root, data["file_name"])
            samples.append(
                SourceSample(
                    source_id=image_path.stem,
                    original_split=original_split,
                    annotation_line=line_number,
                    annotation_path=annotation_path,
                    image_path=image_path,
                    data=data,
                )
            )
    return samples


def annotation_center(annotation: dict[str, Any]) -> tuple[float, float]:
    box = annotation["box"]
    return (
        sum(float(box[index]) for index in (0, 2, 4, 6)) / 4,
        sum(float(box[index]) for index in (1, 3, 5, 7)) / 4,
    )


def reading_order(annotation: dict[str, Any]) -> tuple[float, float]:
    center_x, center_y = annotation_center(annotation)
    return center_y, center_x


def annotations_with_label(
    annotations: list[dict[str, Any]], class_names: list[str], label: str
) -> list[dict[str, Any]]:
    matches = [
        annotation
        for annotation in annotations
        if class_names[annotation["label"]] == label
    ]
    return sorted(matches, key=reading_order)


def joined_values(
    annotations: list[dict[str, Any]],
    class_names: list[str],
    label: str,
    separator: str = " ",
) -> str | None:
    values = [
        str(annotation.get("text", "")).strip()
        for annotation in annotations_with_label(annotations, class_names, label)
        if str(annotation.get("text", "")).strip()
    ]
    return separator.join(values) or None


def money_value(
    annotations: list[dict[str, Any]],
    class_names: list[str],
    label: str,
    *,
    take_last: bool = False,
) -> float | None:
    values = [
        value
        for value in (
            parse_money(annotation.get("text"))
            for annotation in annotations_with_label(
                annotations, class_names, label
            )
        )
        if value is not None
    ]
    if not values:
        return None
    return values[-1] if take_last else values[0]


def build_items(
    annotations: list[dict[str, Any]], class_names: list[str]
) -> list[dict[str, Any]]:
    names = [
        annotation
        for annotation in annotations_with_label(
            annotations, class_names, "Prod_item_value"
        )
        if clean_text(str(annotation.get("text", "")))
    ]
    quantities = annotations_with_label(
        annotations, class_names, "Prod_quantity_value"
    )
    prices = annotations_with_label(annotations, class_names, "Prod_price_value")
    item_count = len(names)

    def text_at(values: list[dict[str, Any]], index: int) -> str | None:
        if index >= len(values):
            return None
        return str(values[index].get("text", "")).strip() or None

    return [
        {
            "name": clean_text(text_at(names, index)) or "",
            "quantity": parse_quantity(text_at(quantities, index)),
            "unit_price": None,
            "total_price": parse_money(text_at(prices, index)),
        }
        for index in range(item_count)
    ]


def convert_ocr_lines(
    annotations: list[dict[str, Any]], class_names: list[str]
) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for annotation in sorted(annotations, key=reading_order):
        box = annotation["box"]
        if len(box) != 8:
            raise ValueError(f"Expected 8 box coordinates, found {len(box)}")
        source_label = class_names[annotation["label"]]
        text = str(annotation.get("text", "")).strip()
        converted.append(
            {
                "id": f"line_{len(converted):04d}",
                "text": text,
                "polygon": [
                    [float(box[0]), float(box[1])],
                    [float(box[2]), float(box[3])],
                    [float(box[4]), float(box[5])],
                    [float(box[6]), float(box[7])],
                ],
                "label": LINE_LABEL_MAP.get(source_label, "other"),
                "source_label": source_label,
                "ignore": source_label == "Ignore" or not bool(text),
            }
        )
    return converted


def build_record(
    sample: SourceSample,
    output_split: str,
    project_root: Path,
    class_names: list[str],
) -> dict[str, Any]:
    annotations = sample.data.get("annotations", [])
    for annotation in annotations:
        label = annotation.get("label")
        if not isinstance(label, int) or not 0 <= label < len(class_names):
            raise ValueError(
                f"{sample.annotation_path}:{sample.annotation_line}: invalid label {label}"
            )

    with Image.open(sample.image_path) as image:
        width, height = image.size

    ocr_lines = convert_ocr_lines(annotations, class_names)
    for line in ocr_lines:
        for x, y in line["polygon"]:
            if x < 0 or y < 0 or x > width or y > height:
                raise ValueError(
                    f"{sample.annotation_path}:{sample.annotation_line}: point "
                    f"{(x, y)} outside actual image size {(width, height)}"
                )

    return {
        "schema_version": SCHEMA_VERSION,
        "id": f"wildreceipt_{output_split}_{sample.source_id}",
        "dataset": "wildreceipt",
        "split": output_split,
        "image": {
            "path": project_relative(sample.image_path, project_root),
            "width": width,
            "height": height,
        },
        "ocr_lines": ocr_lines,
        "fields": {
            "merchant_name": clean_text(joined_values(
                annotations, class_names, "Store_name_value"
            )),
            "merchant_address": clean_text(joined_values(
                annotations, class_names, "Store_addr_value", " "
            )),
            "date": parse_date(
                joined_values(annotations, class_names, "Date_value"),
                dayfirst=True,
            ),
            "time": parse_time(
                joined_values(annotations, class_names, "Time_value")
            ),
            "items": build_items(annotations, class_names),
            "subtotal": money_value(
                annotations, class_names, "Subtotal_value"
            ),
            "tax": money_value(annotations, class_names, "Tax_value"),
            "total": money_value(
                annotations, class_names, "Total_value", take_last=True
            ),
        },
        "annotated_fields": ANNOTATED_FIELDS,
        "source": {
            "original_id": sample.source_id,
            "original_split": sample.original_split,
            "annotation_path": project_relative(sample.annotation_path, project_root),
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
    class_names: list[str],
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    count = 0
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as stream:
            for sample in samples:
                record = build_record(
                    sample, output_split, project_root, class_names
                )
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
    path.write_text(
        "".join(f"{sample.source_id}\n" for sample in samples),
        encoding="utf-8",
        newline="\n",
    )


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    raw_root = project_root / "data" / "raw" / "wildreceipt"
    output_root = project_root / "data" / "processed" / "wildreceipt"
    split_root = project_root / "data" / "splits"
    class_names = (raw_root / "class_list.txt").read_text(
        encoding="utf-8-sig"
    ).splitlines()

    official_train = load_samples(raw_root, "train")
    official_test = load_samples(raw_root, "test")
    train, dev = split_training_samples(official_train, args.dev_ratio, args.seed)
    split_samples = {"train": train, "dev": dev, "test": official_test}

    for split, samples in split_samples.items():
        count = write_jsonl(
            output_root / f"{split}.jsonl",
            samples,
            split,
            project_root,
            class_names,
        )
        write_manifest(split_root / f"wildreceipt_{split}.txt", samples)
        print(f"wildreceipt/{split}: {count} samples")

    print(f"seed={args.seed} dev_ratio={args.dev_ratio}")
    print(f"output={output_root}")


if __name__ == "__main__":
    main()
