from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


@dataclass
class OcrBox:
    text: str
    quad: list[tuple[float, float]]
    label: str | int | None = None

    @property
    def x_min(self) -> float:
        return min(x for x, _ in self.quad)

    @property
    def x_max(self) -> float:
        return max(x for x, _ in self.quad)

    @property
    def y_min(self) -> float:
        return min(y for _, y in self.quad)

    @property
    def y_max(self) -> float:
        return max(y for _, y in self.quad)

    @property
    def height(self) -> float:
        return max(self.y_max - self.y_min, 1.0)

    @property
    def y_center(self) -> float:
        return (self.y_min + self.y_max) / 2


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _pairs(values: list[float]) -> list[tuple[float, float]]:
    return [(float(values[i]), float(values[i + 1])) for i in range(0, len(values), 2)]


def load_sroie_box(path: Path) -> list[OcrBox]:
    boxes = []
    for line in _read_text(path).splitlines():
        parts = line.strip().split(",", 8)
        if len(parts) < 9 or not parts[8].strip():
            continue
        boxes.append(OcrBox(parts[8].strip(), _pairs([float(v) for v in parts[:8]])))
    return boxes


def iter_sroie(root: Path) -> Iterator[tuple[str, list[OcrBox]]]:
    for path in sorted((root / "box").glob("*.csv")):
        yield path.stem, load_sroie_box(path)


def load_cord_record(record: dict) -> list[OcrBox]:
    boxes = []
    for line in record["valid_line"]:
        for word in line["words"]:
            q = word["quad"]
            quad = [(q["x1"], q["y1"]), (q["x2"], q["y2"]), (q["x3"], q["y3"]), (q["x4"], q["y4"])]
            if word["text"].strip():
                boxes.append(OcrBox(word["text"].strip(), quad, line["category"]))
    return boxes


def iter_cord(root: Path, split: str) -> Iterator[tuple[str, list[OcrBox]]]:
    with open(root / f"{split}.jsonl", encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)
            yield f"{split}_{record['meta']['image_id']}", load_cord_record(record)


def load_kie_annotation(annotation: str | list) -> list[OcrBox]:
    items = json.loads(annotation) if isinstance(annotation, str) else annotation
    return [
        OcrBox(item["transcription"].strip(), _pairs([v for point in item["points"] for v in point]), item.get("label"))
        for item in items
        if item["transcription"].strip()
    ]


def iter_wildreceipt(root: Path, split: str) -> Iterator[tuple[str, list[OcrBox]]]:
    with open(root / f"wildreceipt_{split}.txt", encoding="utf-8") as f:
        for line in f:
            image_path, annotation = line.rstrip("\n").split("\t", 1)
            yield Path(image_path).stem, load_kie_annotation(annotation)


def load_paddleocr_json(path: Path) -> list[OcrBox]:
    result = json.loads(path.read_text(encoding="utf-8"))
    result = result.get("res", result)
    polys = result.get("rec_polys") or result.get("dt_polys") or []
    return [
        OcrBox(text.strip(), [tuple(point) for point in poly])
        for text, poly in zip(result["rec_texts"], polys)
        if text.strip()
    ]


def iter_paddleocr(root: Path) -> Iterator[tuple[str, list[OcrBox]]]:
    for path in sorted(root.glob("*_res.json")):
        yield path.name[: -len("_res.json")], load_paddleocr_json(path)
