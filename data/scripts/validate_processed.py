"""Validate canonical processed-dataset JSONL files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource


def parse_args() -> argparse.Namespace:
    default_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "dataset",
        help="Processed dataset directory name, for example: sroie",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=default_root,
        help="Project root (default: inferred from this script).",
    )
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def build_validator(project_root: Path) -> Draft202012Validator:
    config_root = project_root / "configs"
    extraction_schema = load_json(project_root / "schema" / "receipt.schema.json")
    record_schema = load_json(config_root / "dataset_record.schema.json")
    Draft202012Validator.check_schema(extraction_schema)
    Draft202012Validator.check_schema(record_schema)
    registry = Registry().with_resource(
        "https://receipt-ocr.local/schemas/receipt.schema.json",
        Resource.from_contents(extraction_schema),
    )
    return Draft202012Validator(record_schema, registry=registry)


def format_schema_error(error: Any) -> str:
    location = ".".join(str(part) for part in error.absolute_path) or "<record>"
    return f"{location}: {error.message}"


def validate_record_invariants(
    record: dict[str, Any], split: str, project_root: Path
) -> list[str]:
    errors: list[str] = []
    if record["split"] != split:
        errors.append(
            f"record split is {record['split']!r}, expected {split!r} from filename"
        )

    relative_image = Path(record["image"]["path"])
    if relative_image.is_absolute():
        errors.append("image.path must be relative to the project root")
    elif not (project_root / relative_image).is_file():
        errors.append(f"image does not exist: {relative_image.as_posix()}")

    width = record["image"]["width"]
    height = record["image"]["height"]
    for line_index, line in enumerate(record["ocr_lines"]):
        for point_index, (x, y) in enumerate(line["polygon"]):
            if x > width or y > height:
                errors.append(
                    f"ocr_lines.{line_index}.polygon.{point_index}: "
                    f"point {(x, y)} exceeds image bounds {(width, height)}"
                )
    return errors


def main() -> None:
    args = parse_args()
    project_root = args.project_root.resolve()
    dataset_root = project_root / "data" / "processed" / args.dataset
    validator = build_validator(project_root)

    seen_record_ids: dict[str, str] = {}
    seen_source_keys: dict[tuple[str, str], str] = {}
    total = 0
    failures: list[str] = []

    for split in ("train", "dev", "test"):
        path = dataset_root / f"{split}.jsonl"
        if not path.is_file():
            failures.append(f"{path}: file not found")
            continue

        split_count = 0
        with path.open("r", encoding="utf-8") as stream:
            for line_number, raw_line in enumerate(stream, start=1):
                try:
                    record = json.loads(raw_line)
                except json.JSONDecodeError as error:
                    failures.append(f"{path}:{line_number}: invalid JSON: {error}")
                    continue

                prefix = f"{path}:{line_number}"
                schema_errors = sorted(
                    validator.iter_errors(record), key=lambda error: list(error.path)
                )
                failures.extend(
                    f"{prefix}: {format_schema_error(error)}"
                    for error in schema_errors
                )
                if schema_errors:
                    continue

                failures.extend(
                    f"{prefix}: {message}"
                    for message in validate_record_invariants(
                        record, split, project_root
                    )
                )

                record_id = record["id"]
                if record_id in seen_record_ids:
                    failures.append(
                        f"{prefix}: duplicate record id; first seen in "
                        f"{seen_record_ids[record_id]}"
                    )
                else:
                    seen_record_ids[record_id] = prefix

                source_key = (
                    record["source"]["original_split"],
                    record["source"]["original_id"],
                )
                if source_key in seen_source_keys:
                    failures.append(
                        f"{prefix}: source sample {source_key!r} appears in multiple "
                        f"output splits; first seen in {seen_source_keys[source_key]}"
                    )
                else:
                    seen_source_keys[source_key] = prefix

                split_count += 1
                total += 1
        print(f"{args.dataset}/{split}: {split_count} records")

    if failures:
        preview = "\n".join(failures[:50])
        suffix = "" if len(failures) <= 50 else f"\n... {len(failures) - 50} more"
        raise SystemExit(f"Validation failed with {len(failures)} error(s):\n{preview}{suffix}")

    print(f"Validation passed: {total} records, no split overlap")


if __name__ == "__main__":
    main()
