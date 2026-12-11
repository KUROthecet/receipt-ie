"""Step 7: convert SDMGR box labels (WildReceipt classes) into receipt JSON.

Prediction from tools/infer_kie.py (one JSON list per line, same order as --labels):
    python -m baselines.sdmgr.to_schema --labels data/raw/wildreceipt/wildreceipt_test.txt \
        --classes data/raw/wildreceipt/class_list.txt --preds output/sdmgr_kie/predicts_kie.txt \
        --out outputs/sdmgr/wild_test_pred.jsonl
Gold labels of the same file (no --preds):
    python -m baselines.sdmgr.to_schema --labels data/raw/wildreceipt/wildreceipt_test.txt \
        --classes data/raw/wildreceipt/class_list.txt --out outputs/sdmgr/wild_test_gold.jsonl
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from common.normalize import clean_text, parse_date, parse_money, parse_quantity, parse_time
from slm.ocr_lines import OcrBox, load_kie_annotation
from slm.reading_order import group_rows

ITEM, QUANTITY, PRICE = "Prod_item_value", "Prod_quantity_value", "Prod_price_value"


def _texts(rows: list[list[OcrBox]], label: str) -> list[str]:
    return [box.text for row in rows for box in row if box.label == label]


def _joined(rows: list[list[OcrBox]], label: str) -> str | None:
    return clean_text(" ".join(_texts(rows, label)))


def _amounts(rows: list[list[OcrBox]], label: str) -> list[float]:
    return [v for v in (parse_money(t) for t in _texts(rows, label)) if v is not None]


def _items(rows: list[list[OcrBox]]) -> list[dict]:
    items: list[dict] = []
    for row in rows:
        name = clean_text(" ".join(b.text for b in row if b.label == ITEM))
        quantities = [parse_quantity(b.text) for b in row if b.label == QUANTITY]
        prices = [parse_money(b.text) for b in row if b.label == PRICE]
        quantity = next((q for q in quantities if q is not None), None)
        price = next((p for p in reversed(prices) if p is not None), None)
        if name:
            items.append({"name": name, "quantity": quantity, "unit_price": None, "total_price": price})
        elif items and (price is not None or quantity is not None):
            # quantity or price printed on the line below the item name
            last = items[-1]
            last["total_price"] = last["total_price"] if last["total_price"] is not None else price
            last["quantity"] = last["quantity"] if last["quantity"] is not None else quantity
    return items


def boxes_to_receipt(boxes: list[OcrBox], dayfirst: bool = True) -> dict:
    rows = group_rows(boxes) if boxes else []
    totals = _amounts(rows, "Total_value")
    subtotals = _amounts(rows, "Subtotal_value")
    taxes = _amounts(rows, "Tax_value")
    return {
        "merchant_name": _joined(rows, "Store_name_value"),
        "merchant_address": _joined(rows, "Store_addr_value"),
        "date": parse_date(_joined(rows, "Date_value"), dayfirst),
        "time": parse_time(_joined(rows, "Time_value")),
        "items": _items(rows),
        "subtotal": subtotals[0] if subtotals else None,
        "tax": taxes[0] if taxes else None,
        "total": totals[-1] if totals else None,
    }


def read_classes(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--labels", required=True, type=Path, help="wildreceipt_{split}.txt (image<TAB>boxes)")
    parser.add_argument("--classes", required=True, type=Path, help="class_list.txt, line index = class id")
    parser.add_argument("--preds", type=Path, help="predicts_kie.txt from tools/infer_kie.py")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--monthfirst", action="store_true", help="read 03/04/2015 as March 4")
    args = parser.parse_args()

    classes = read_classes(args.classes)
    label_lines = args.labels.read_text(encoding="utf-8").splitlines()
    pred_lines = args.preds.read_text(encoding="utf-8").splitlines() if args.preds else None
    if pred_lines is not None and len(pred_lines) != len(label_lines):
        raise SystemExit(f"{len(pred_lines)} prediction lines but {len(label_lines)} label lines")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as out:
        for index, line in enumerate(label_lines):
            image_path, annotation = line.split("\t", 1)
            boxes = load_kie_annotation(pred_lines[index] if pred_lines else annotation)
            for box in boxes:
                if isinstance(box.label, int):
                    box.label = classes[box.label]
            receipt = boxes_to_receipt(boxes, dayfirst=not args.monthfirst)
            out.write(json.dumps({"id": Path(image_path).stem, **receipt}, ensure_ascii=False) + "\n")
    print(f"{len(label_lines)} receipts -> {args.out}")


if __name__ == "__main__":
    main()
