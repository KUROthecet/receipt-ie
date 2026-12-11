import json
from pathlib import Path

from jsonschema import Draft202012Validator

from baselines.regex_kie import extract

SCHEMA = json.loads((Path(__file__).parents[1] / "schema" / "receipt.schema.json").read_text(encoding="utf-8"))

SROIE_LIKE = """TAN WOON YANN
BOOK TA .K(TAMAN DAYA) SDN BHD
789417-W
NO.53 55,57 & 59, JALAN SAGU 18,
TAMAN DAYA,
81100 JOHOR BAHRU,
JOHOR.
DOCUMENT NO : TD01167104
DATE: 25/12/2018 8:13:39 PM
9556939040116 KF MODELLING CLAY KIDDY FISH
1 PC * 9.000 0.00 9.00
TOTAL: 9.00
ROUNDING ADJUSTMENT: 0.00
ROUNDED TOTAL (RM): 9.00
CASH 10.00
CHANGE 1.00
GST SUMMARY AMOUNT(RM) TAX(RM)
TOTAL : 8.49 0.51"""

CORD_LIKE = """Arem Arem
2 x @ 12.000 24.000
1 MINERAL 600 ML 7,727
Nasi Putih 2 10.000
Subtotal Rp 41.727
Tax (10.0%) Rp 4.173
Total Rp 45.900
Cash Rp 50.000
Change Rp 4.100"""


def test_sroie_like_receipt():
    result = extract(SROIE_LIKE)
    assert result["merchant_name"] == "BOOK TA .K(TAMAN DAYA) SDN BHD"
    assert result["merchant_address"] == "NO.53 55,57 & 59, JALAN SAGU 18, TAMAN DAYA, 81100 JOHOR BAHRU, JOHOR."
    assert result["date"] == "2018-12-25"
    assert result["time"] == "20:13"
    assert result["total"] == 9.0


def test_total_ignores_tax_summary_after_payment():
    assert extract(SROIE_LIKE)["total"] == 9.0


def test_cord_like_items_and_amounts():
    result = extract(CORD_LIKE)
    assert result["items"] == [
        {"name": "Arem Arem", "quantity": 2.0, "unit_price": 12000.0, "total_price": 24000.0},
        {"name": "MINERAL 600 ML", "quantity": 1.0, "unit_price": None, "total_price": 7727.0},
        {"name": "Nasi Putih", "quantity": 2.0, "unit_price": None, "total_price": 10000.0},
    ]
    assert (result["subtotal"], result["tax"], result["total"]) == (41727.0, 4173.0, 45900.0)


def test_output_matches_schema():
    validator = Draft202012Validator(SCHEMA)
    for text in (SROIE_LIKE, CORD_LIKE, ""):
        assert not list(validator.iter_errors(extract(text)))
