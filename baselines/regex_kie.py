"""Step 7: rule/regex baseline, OCR text (one row per line) -> receipt JSON.

Example:
    python -m baselines.regex_kie --inputs data/processed/inputs/sroie_gt.jsonl --out outputs/regex/sroie_gt.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from common.normalize import clean_text, find_date, find_time, parse_money, parse_quantity

MONEY = re.compile(
    r"(?<![\w.,/:-])-?(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+[.,]\d{1,2}|\d+)(?![\w.,/:%-]*\d)(?!\s?%)"
)
COMPANY_HINT = re.compile(
    r"\b(SDN|S/B|BHD|BERHAD|ENTERPRISES?|TRADING|RESTAURANT|RESTORAN|STORES?|MART|MARKET"
    r"|CAFE|PLT|COMPANY|CO\.|LTD|LIMITED|INC|LLC|CORP|HARDWARE|BAKERY|SHOP|SUPERMARKET|PHARMACY"
    r"|STATIONERY|BOOKSTORE|KEDAI|PERNIAGAAN)\b",
    re.I,
)
NOT_MERCHANT = re.compile(
    r"INVOICE|RECEIPT|WELCOME|CASH\s*BILL|\b(TEL|FAX|PHONE|GST|DATE|TIME|COPY)\b|^\W*$", re.I
)
REGISTRATION = re.compile(
    r"^\(?\s*(CO\.?\s*|COMPANY\s*)?(REG\.?\s*)?(NO\.?\s*)?[:.]?\s*\(?[A-Z]{0,3}\d{4,}[\s-]*[A-Z]?\)?\s*$|ROC|\bREG\b",
    re.I,
)
TRAILING_CODE = re.compile(r"\s*\(?\b[A-Z]{0,3}\d{4,}[\dA-Z-]*\)?\s*$", re.I)
ADDRESS_STOP = re.compile(
    r"\b(TEL\w*|FAX|PHONE|H/P|GST|INVOICE|RECEIPT|CASHIER|DOC(UMENT)?|BILL|EMAIL|E-MAIL|WWW|HTTP|SST|ID|REG"
    r"|TABLE|COUNTER|TERMINAL|POS|TRN|DATE)\b|@",
    re.I,
)
ADDRESS_HINT = re.compile(
    r"\d|,|\b(JALAN|JLN|TAMAN|LOT|NO\.?|LORONG|PERSIARAN|KAWASAN|BANDAR|ROAD|RD|STREET|ST|AVE|AVENUE"
    r"|BLVD|SUITE|FLOOR|BLOCK|BLK|KUALA|LUMPUR|SELANGOR|JOHOR|PENANG|PERAK|PAHANG|KEDAH|MELAKA|SABAH|SARAWAK)\b",
    re.I,
)
COMPANY_SUFFIX = re.compile(r"^\(?M?\)?\s*(SDN\.?\s*B[HN]D|BHD|BERHAD|ENTERPRISES?|TRADING|PLT|S/B)\.?$", re.I)
PHONE = re.compile(r"\b0\d{1,2}[\s-]?\d{3,4}[\s-]?\d{3,4}\b")
LEADING_CODE = re.compile(r"^\([^)]*\d{4,}[^)]*\)\s*")
PAYMENT_ROW = re.compile(
    r"\b(CASH|CHANGE|TENDER\w*|PAYMENT|VISA|MASTER\w*|CARD|KEMBALI\w*|TUNAI|PAID|DEBIT|CREDIT)\b", re.I
)
TOTAL_ROW = re.compile(r"TOTAL|AMOUNT\s*DUE|AMT\s*DUE|BALANCE\s*DUE|JUMLAH|NET\s*AMOUNT|NET\s*AMT|GRAND|\bTL\b", re.I)
CURRENCY_PREFIX = re.compile(r"\b(RM|RP|MYR|IDR|USD|EUR)\.?(?=\d)", re.I)
NOT_TOTAL = re.compile(
    r"SUB\s*-?\s*(TOTAL|TTL|TOT\b)|QTY|QUANTITY|ITEM|DISC|SAVING|POINT|EXCL|CHANGE|TENDER|CASH(?!\s*BILL)", re.I
)
TAX_WORD = re.compile(r"\b(GST|TAX|SST|VAT)\b", re.I)
SUBTOTAL_ROW = re.compile(r"SUB\s*-?\s*(TOTAL|TTL|TOT\b)", re.I)
TAX_ROW = re.compile(r"\b(TAX|GST|VAT|PB\s*1|PPN|SST|PAJAK|P\.?\s*REST\w*)\b", re.I)
NOT_TAX = re.compile(r"\b(ID|REG|NO|INCL\w*|EXCL\w*|SUMMARY|INVOICE|TOTAL)\b|(?<![\d.,])0(?:[.,]0+)?\s*%", re.I)
NOT_ITEM = re.compile(
    r"TOTAL|\b(TTL|CASH|CHANGE|KEMBALI\w*|TUNAI|TAX|GST|VAT|PB\s*1|PAJAK|SERVICE|SVC|DISC\w*|ROUND\w*|PAYMENT|CARD"
    r"|CREDIT|DEBIT|BALANCE|POINTS?|TENDER\w*|AMOUNT|QTY|ITEMS?|SUBTTL|DATE|TIME|TEL|INVOICE|NO\s*:|TABLE|CASHIER)\b",
    re.I,
)
PRICE_TOKEN = re.compile(r"^(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+[.,]\d{1,2}|\d{3,})$")
QUANTITY_TOKEN = re.compile(r"^(?:(\d+(?:[.,]\d+)?)[xX]?|[xX](\d+))$")
FILLER_TOKEN = re.compile(r"^(@|X|\*|=|RP\.?|RM|IDR|\$)$", re.I)


def _money_values(row: str) -> list[float]:
    row = CURRENCY_PREFIX.sub(r"\1 ", row)
    return [v for v in (parse_money(m.group()) for m in MONEY.finditer(row)) if v is not None]


def _amount_near(rows: list[str], index: int) -> float | None:
    values = _money_values(rows[index])
    if values:
        return values[-1]
    if index + 1 < len(rows):
        following = _money_values(rows[index + 1])
        if following and not re.search(r"[A-Za-z]{3,}", rows[index + 1]):
            return following[0]
    return None


def find_merchant(rows: list[str]) -> tuple[int, int] | None:
    head = rows[:6]
    allowed = [i for i, row in enumerate(head) if not NOT_MERCHANT.search(row)]
    start = next((i for i in allowed if COMPANY_HINT.search(head[i])), None)
    if start is None:
        start = next((i for i in allowed if len(re.findall(r"[A-Za-z]", head[i])) >= 3), None)
    if start is None:
        return None
    if COMPANY_SUFFIX.match(rows[start]) and start > 0 and not NOT_MERCHANT.search(rows[start - 1]):
        return start - 1, start + 1
    end = start + 1
    while end < len(rows) and end - start < 3:
        unclosed = rows[end - 1].count("(") > rows[end - 1].count(")")
        if unclosed or rows[end - 1].rstrip().endswith("&") or COMPANY_SUFFIX.match(rows[end]):
            end += 1
        else:
            break
    return start, end


def find_address(rows: list[str], merchant: tuple[int, int] | None) -> str | None:
    start = 0 if merchant is None else merchant[1]
    parts = []
    for row in rows[start:start + 8]:
        if REGISTRATION.search(row) and not parts:
            continue
        if ADDRESS_STOP.search(row) or PHONE.search(row) or find_date(row) or find_time(row):
            break
        row = LEADING_CODE.sub("", row) if not parts else row
        if not row or (not ADDRESS_HINT.search(row) and not parts):
            continue
        parts.append(row)
        if len(parts) == 5:
            break
    return clean_text(" ".join(parts))


def _is_total_row(row: str) -> bool:
    if not TOTAL_ROW.search(row) or NOT_TOTAL.search(row):
        return False
    return not TAX_WORD.search(row) or re.search(r"INCL|WITH", row, re.I) is not None


def find_total(rows: list[str]) -> float | None:
    candidates = [(i, _amount_near(rows, i)) for i, row in enumerate(rows) if _is_total_row(row)]
    candidates = [(i, value) for i, value in candidates if value is not None]
    if not candidates:
        subtotals = [_amount_near(rows, i) for i, row in enumerate(rows) if SUBTOTAL_ROW.search(row)]
        subtotals = [value for value in subtotals if value is not None]
        return subtotals[-1] if subtotals else None
    # totals printed after the payment lines are usually the tax summary table
    first = candidates[0][0]
    payment = next(
        (i for i, row in enumerate(rows) if i > first and PAYMENT_ROW.search(row) and not TOTAL_ROW.search(row)),
        len(rows),
    )
    return [value for i, value in candidates if i < payment][-1]


def find_keyword_amount(rows: list[str], keyword: re.Pattern, exclude: re.Pattern | None = None) -> float | None:
    for i, row in enumerate(rows):
        if keyword.search(row) and not (exclude and exclude.search(row)):
            value = _amount_near(rows, i)
            if value is not None:
                return value
    return None


def _split_item_row(row: str) -> tuple[float | None, str, list[float], bool]:
    tokens = row.split()
    prices: list[float] = []
    has_at = "@" in row
    while tokens:
        token = re.sub(r"^(@|RP\.?|RM|IDR|\$)", "", tokens[-1], flags=re.I).rstrip(".,")
        if FILLER_TOKEN.match(tokens[-1]):
            tokens.pop()
        elif PRICE_TOKEN.match(token):
            prices.insert(0, parse_money(token))
            tokens.pop()
        else:
            break

    quantity = None
    if tokens and QUANTITY_TOKEN.match(tokens[0]) and (len(tokens) == 1 or not PRICE_TOKEN.match(tokens[0])):
        quantity = parse_quantity(tokens.pop(0))
        while tokens and FILLER_TOKEN.match(tokens[0]):
            tokens.pop(0)
    elif len(tokens) >= 2 and tokens[-1].upper() == "X" and QUANTITY_TOKEN.match(tokens[-2]):
        quantity = parse_quantity(tokens[-2])
        tokens = tokens[:-2]
    elif tokens and re.match(r"^(\d+[xX]|[xX]\d+)$", tokens[-1]):
        quantity = parse_quantity(tokens.pop())
    elif prices and len(tokens) >= 2 and re.match(r"^\d{1,2}$", tokens[-1]):
        quantity = parse_quantity(tokens.pop())

    name = clean_text(" ".join(tokens)) or ""
    return quantity, name, prices, has_at


def find_items(rows: list[str]) -> list[dict]:
    end = next((i for i, row in enumerate(rows) if SUBTOTAL_ROW.search(row) or TOTAL_ROW.search(row)), len(rows))
    items: list[dict] = []
    pending_name = None
    pending_quantity, pending_unit = None, None

    def add(name: str, quantity: float | None, prices: list[float], unit: float | None) -> None:
        unit_price = prices[0] if len(prices) >= 2 else unit
        items.append({"name": name, "quantity": quantity, "unit_price": unit_price, "total_price": prices[-1]})

    for row in rows[:end]:
        if NOT_ITEM.search(row):
            pending_name = None
            continue
        quantity, name, prices, has_at = _split_item_row(row)
        has_name = len(re.findall(r"[A-Za-z]", name)) >= 2
        if has_name and prices:
            add(name, quantity if quantity is not None else pending_quantity, prices, pending_unit)
            pending_name, pending_quantity, pending_unit = None, None, None
        elif has_name:
            pending_name = name
        elif prices and (quantity is not None or has_at):
            if pending_name:
                add(pending_name, quantity, prices, None)
                pending_name = None
            else:
                pending_quantity = quantity
                pending_unit = prices[-1] if has_at else None
    return items


def extract(text: str, dayfirst: bool = True) -> dict:
    rows = [row for row in (clean_text(r) for r in text.splitlines()) if row]
    merchant = find_merchant(rows)
    merchant_name = TRAILING_CODE.sub("", " ".join(rows[merchant[0]:merchant[1]])) if merchant else None
    date_rows = [r for r in rows if re.search(r"DATE|TARIKH|TANGGAL|DATUM", r, re.I)]
    return {
        "merchant_name": clean_text(merchant_name),
        "merchant_address": find_address(rows, merchant),
        "date": next(filter(None, (find_date(r, dayfirst) for r in date_rows + rows)), None),
        "time": next(filter(None, (find_time(r) for r in rows)), None),
        "items": find_items(rows),
        "subtotal": find_keyword_amount(rows, SUBTOTAL_ROW),
        "tax": find_keyword_amount(rows, TAX_ROW, NOT_TAX),
        "total": find_total(rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inputs", required=True, type=Path, help="JSONL from slm.build_inputs")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--monthfirst", action="store_true", help="read 03/04/2015 as March 4")
    args = parser.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(args.inputs, encoding="utf-8") as src, open(args.out, "w", encoding="utf-8") as out:
        for line in src:
            record = json.loads(line)
            result = extract(record["plain"], dayfirst=not args.monthfirst)
            out.write(json.dumps({"id": record["id"], **result}, ensure_ascii=False) + "\n")
            count += 1
    print(f"{count} receipts -> {args.out}")


if __name__ == "__main__":
    main()
