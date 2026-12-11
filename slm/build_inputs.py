"""Step 6: turn OCR boxes into SLM input text (plain and layout).

Examples:
    python -m slm.build_inputs --dataset sroie --src data/raw/sroie --out data/processed/inputs/sroie_gt.jsonl
    python -m slm.build_inputs --dataset cord --split test --src data/raw/cord --out data/processed/inputs/cord_test_gt.jsonl
    python -m slm.build_inputs --dataset wildreceipt --split test --src data/raw/wildreceipt --out data/processed/inputs/wild_test_gt.jsonl
    python -m slm.build_inputs --dataset paddleocr --src <dir with *_res.json> --source ocr_pretrained --out ...
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from slm import ocr_lines
from slm.reading_order import reading_order
from slm.serialize import to_layout, to_plain

DATASETS = {
    "sroie": lambda args: ocr_lines.iter_sroie(args.src),
    "cord": lambda args: ocr_lines.iter_cord(args.src, args.split),
    "wildreceipt": lambda args: ocr_lines.iter_wildreceipt(args.src, args.split),
    "paddleocr": lambda args: ocr_lines.iter_paddleocr(args.src),
}


def build_record(receipt_id: str, boxes: list[ocr_lines.OcrBox], source: str) -> dict:
    rows = reading_order(boxes)
    return {"id": receipt_id, "source": source, "plain": to_plain(rows), "layout": to_layout(rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", required=True, choices=DATASETS)
    parser.add_argument("--src", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--split", default="test")
    parser.add_argument("--source", default="ocr_gt", help="ocr_gt | ocr_pretrained | ocr_finetuned")
    args = parser.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(args.out, "w", encoding="utf-8") as f:
        for receipt_id, boxes in DATASETS[args.dataset](args):
            f.write(json.dumps(build_record(receipt_id, boxes, args.source), ensure_ascii=False) + "\n")
            count += 1
    print(f"{count} receipts -> {args.out}")


if __name__ == "__main__":
    main()
