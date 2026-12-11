from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from slm.ocr_lines import OcrBox


@dataclass
class Segment:
    boxes: list[OcrBox]

    @property
    def text(self) -> str:
        return " ".join(box.text for box in self.boxes)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return (
            min(b.x_min for b in self.boxes),
            min(b.y_min for b in self.boxes),
            max(b.x_max for b in self.boxes),
            max(b.y_max for b in self.boxes),
        )


@dataclass
class Row:
    segments: list[Segment]

    @property
    def text(self) -> str:
        return " ".join(segment.text for segment in self.segments)

    @property
    def boxes(self) -> list[OcrBox]:
        return [box for segment in self.segments for box in segment.boxes]


def _vertical_overlap(box: OcrBox, row: list[OcrBox]) -> float:
    top = median(b.y_min for b in row)
    bottom = median(b.y_max for b in row)
    overlap = min(box.y_max, bottom) - max(box.y_min, top)
    return overlap / min(box.height, max(bottom - top, 1.0))


def group_rows(boxes: list[OcrBox], min_overlap: float = 0.5) -> list[list[OcrBox]]:
    rows: list[list[OcrBox]] = []
    for box in sorted(boxes, key=lambda b: (b.y_center, b.x_min)):
        # sorted by y, so a box can only join one of the last rows
        candidates = [(_vertical_overlap(box, row), row) for row in rows[-2:]]
        best = max(candidates, key=lambda c: c[0], default=(0.0, None))
        if best[1] is not None and best[0] >= min_overlap:
            best[1].append(box)
        else:
            rows.append([box])
    return [sorted(row, key=lambda b: b.x_min) for row in rows]


def split_segments(row: list[OcrBox], max_gap: float = 1.0) -> list[Segment]:
    row_height = median(b.height for b in row)
    segments = [Segment([row[0]])]
    for box in row[1:]:
        gap = box.x_min - segments[-1].boxes[-1].x_max
        if gap <= max_gap * row_height:
            segments[-1].boxes.append(box)
        else:
            segments.append(Segment([box]))
    return segments


def reading_order(boxes: list[OcrBox]) -> list[Row]:
    if not boxes:
        return []
    return [Row(split_segments(row)) for row in group_rows(boxes)]
