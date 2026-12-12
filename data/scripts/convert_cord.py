"""Convert CORD v2 to the project's canonical JSONL schema."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common.normalize import clean_text, parse_money, parse_quantity  # noqa: E402

SCHEMA_VERSION = "1.0.0"
SPLIT_MAP = {"train": "train", "validation": "dev", "test": "test"}
LINE_LABEL_MAP = {
    "menu.nm": "item_name",
    "menu.sub.nm": "item_name",
    "menu.cnt": "item_quantity",
    "menu.sub.cnt": "item_quantity",
    "menu.unitprice": "item_unit_price",
    "menu.sub.unitprice": "item_unit_price",
    "menu.price": "item_total_price",
    "menu.sub.price": "item_total_price",
    "menu.itemsubtotal": "item_total_price",
    "menu.discountprice": "item_total_price",
    "sub_total.subtotal_price": "subtotal",
    "sub_total.tax_price": "tax",
    "total.total_price": "total",
}


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=default_root)
    return parser.parse_args()


def project_relative(path: Path, project_root: Path) -> str:
    return path.resolve().relative_to(project_root.resolve()).as_posix()


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def normalized_text(value: Any) -> str | None:
    return clean_text(" ".join(str(part) for part in as_list(value) if part is not None))


def normalized_quantity(value: Any) -> float | None:
    for part in as_list(value):
        quantity = parse_quantity(part)
        if quantity is not None:
            return quantity
    return None


def normalized_money(value: Any) -> float | None:
    for part in reversed(as_list(value)):
        amount = parse_money(part)
        if amount is not None:
            return amount
    return None


def canonical_item(raw_item: dict[str, Any]) -> dict[str, Any] | None:
    name = normalized_text(raw_item.get("nm"))
    if not name and isinstance(raw_item.get("cnt"), list):
        name = clean_text(
            " ".join(
                str(part)
                for part in raw_item["cnt"]
                if parse_quantity(part) is None
            )
        )
    if not name:
        return None
    return {
        "name": name,
        "quantity": normalized_quantity(raw_item.get("cnt")),
        "unit_price": normalized_money(raw_item.get("unitprice")),
        "total_price": normalized_money(raw_item.get("price")),
    }


def flatten_menu(raw_menu: Any) -> tuple[list[dict[str, Any]], set[str]]:
    """Convert CORD menu entries, excluding modifier rows as agreed by the team."""
    items: list[dict[str, Any]] = []
    annotated: set[str] = set()
    field_map = {
        "nm": "items.name",
        "cnt": "items.quantity",
        "unitprice": "items.unit_price",
        "price": "items.total_price",
    }

    for raw_item in as_list(raw_menu):
        if not isinstance(raw_item, dict):
            continue
        item = canonical_item(raw_item)
        if item is not None:
            items.append(item)
        annotated.update(
            common for source, common in field_map.items() if source in raw_item
        )
    return items, annotated


def merged_line_polygon(words: list[dict[str, Any]]) -> list[list[int]]:
    points: list[tuple[int, int]] = []
    for word in words:
        quad = word["quad"]
        points.extend(
            (int(quad[f"x{index}"]), int(quad[f"y{index}"]))
            for index in range(1, 5)
        )
    if not points:
        raise ValueError("CORD valid_line entry has no word quadrilaterals")
    left = min(x for x, _ in points)
    right = max(x for x, _ in points)
    top = min(y for _, y in points)
    bottom = max(y for _, y in points)
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


def convert_ocr_lines(
    raw_lines: list[dict[str, Any]],
    repeating_symbols: list[list[dict[str, Any]]],
    dontcare_groups: list[list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for raw_line in raw_lines:
        words = raw_line.get("words", [])
        text = " ".join(str(word.get("text", "")).strip() for word in words).strip()
        source_label = raw_line.get("category")
        converted.append(
            {
                "id": f"line_{len(converted):04d}",
                "text": text,
                "polygon": merged_line_polygon(words),
                "label": LINE_LABEL_MAP.get(source_label, "other"),
                "source_label": source_label,
                "ignore": not bool(text),
            }
        )

    for group in repeating_symbols:
        text = " ".join(str(word.get("text", "")).strip() for word in group).strip()
        converted.append(
            {
                "id": f"line_{len(converted):04d}",
                "text": text,
                "polygon": merged_line_polygon(group),
                "label": "ignore",
                "source_label": "repeating_symbol",
                "ignore": True,
            }
        )

    for group in dontcare_groups:
        wrapped_quads = [{"quad": quad} for quad in group]
        converted.append(
            {
                "id": f"line_{len(converted):04d}",
                "text": "",
                "polygon": merged_line_polygon(wrapped_quads),
                "label": "ignore",
                "source_label": "dontcare",
                "ignore": True,
            }
        )
    return converted


def find_image(split_root: Path, source_id: str) -> Path:
    matches = [path for path in (split_root / "images").glob(f"{source_id}.*")]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one image for {source_id} in {split_root}, found {len(matches)}"
        )
    return matches[0]


def build_record(
    annotation_path: Path,
    original_split: str,
    output_split: str,
    project_root: Path,
) -> dict[str, Any]:
    with annotation_path.open("r", encoding="utf-8-sig") as stream:
        source = json.load(stream)

    source_id = annotation_path.stem
    split_root = annotation_path.parents[1]
    image_path = find_image(split_root, source_id)
    with Image.open(image_path) as image:
        width, height = image.size

    meta_size = source.get("meta", {}).get("image_size", {})
    if meta_size and (meta_size.get("width"), meta_size.get("height")) != (
        width,
        height,
    ):
        raise ValueError(
            f"{annotation_path}: metadata size {meta_size} differs from image "
            f"size {(width, height)}"
        )

    ocr_lines = convert_ocr_lines(
        source.get("valid_line", []),
        source.get("repeating_symbol", []),
        source.get("dontcare", []),
    )
    # CORD contains a small number of points up to seven pixels beyond an
    # image edge. Clamp only those coordinates so every polygon is usable by
    # downstream image-cropping and PaddleOCR tooling.
    for line in ocr_lines:
        line["polygon"] = [
            [min(max(x, 0), width), min(max(y, 0), height)]
            for x, y in line["polygon"]
        ]

    gt_parse = source.get("gt_parse", {})
    items, item_annotations = flatten_menu(gt_parse.get("menu"))
    sub_total = gt_parse.get("sub_total")
    sub_total = sub_total if isinstance(sub_total, dict) else {}
    total_group = gt_parse.get("total")
    total_group = total_group if isinstance(total_group, dict) else {}

    annotated_fields = set(item_annotations)
    if "subtotal_price" in sub_total:
        annotated_fields.add("subtotal")
    if "tax_price" in sub_total:
        annotated_fields.add("tax")
    if "total_price" in total_group:
        annotated_fields.add("total")

    field_order = [
        "items.name",
        "items.quantity",
        "items.unit_price",
        "items.total_price",
        "subtotal",
        "tax",
        "total",
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "id": f"cord_{output_split}_{source_id}",
        "dataset": "cord",
        "split": output_split,
        "image": {
            "path": project_relative(image_path, project_root),
            "width": width,
            "height": height,
        },
        "ocr_lines": ocr_lines,
        "fields": {
            "merchant_name": None,
            "merchant_address": None,
            "date": None,
            "time": None,
            "items": items,
            "subtotal": parse_money(sub_total.get("subtotal_price")),
            "tax": parse_money(sub_total.get("tax_price")),
            "total": parse_money(total_group.get("total_price")),
        },
        "annotated_fields": [
            field for field in field_order if field in annotated_fields
        ],
        "source": {
            "original_id": source_id,
            "original_split": original_split,
            "annotation_path": project_relative(annotation_path, project_root),
        },
    }


def write_jsonl(
    path: Path,
    annotations: Iterable[Path],
    original_split: str,
    output_split: str,
    project_root: Path,
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    count = 0
    try:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as stream:
            for annotation_path in annotations:
                record = build_record(
                    annotation_path, original_split, output_split, project_root
                )
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
                stream.write("\n")
                count += 1
        temporary_path.replace(path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return count


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    raw_root = project_root / "data" / "raw" / "cord"
    output_root = project_root / "data" / "processed" / "cord"
    split_root = project_root / "data" / "splits"
    split_root.mkdir(parents=True, exist_ok=True)

    for original_split, output_split in SPLIT_MAP.items():
        annotations = sorted((raw_root / original_split / "labels").glob("*.json"))
        count = write_jsonl(
            output_root / f"{output_split}.jsonl",
            annotations,
            original_split,
            output_split,
            project_root,
        )
        manifest = "".join(f"{path.stem}\n" for path in annotations)
        (split_root / f"cord_{output_split}.txt").write_text(
            manifest, encoding="utf-8", newline="\n"
        )
        print(f"cord/{output_split}: {count} samples")

    print(f"output={output_root}")


if __name__ == "__main__":
    main()
