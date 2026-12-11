from __future__ import annotations

from slm.reading_order import Row

SCALE = 1000


def to_plain(rows: list[Row]) -> str:
    return "\n".join(row.text for row in rows)


def to_layout(rows: list[Row]) -> str:
    segments = [segment for row in rows for segment in row.segments]
    if not segments:
        return ""
    # coordinates are relative to the text area, so the image size is not needed
    x0 = min(s.bounds[0] for s in segments)
    y0 = min(s.bounds[1] for s in segments)
    width = max(max(s.bounds[2] for s in segments) - x0, 1.0)
    height = max(max(s.bounds[3] for s in segments) - y0, 1.0)

    lines = []
    for segment in segments:
        left, top, right, bottom = segment.bounds
        box = [
            round((left - x0) / width * SCALE),
            round((top - y0) / height * SCALE),
            round((right - x0) / width * SCALE),
            round((bottom - y0) / height * SCALE),
        ]
        lines.append(f"[{box[0]},{box[1]},{box[2]},{box[3]}] {segment.text}")
    return "\n".join(lines)
