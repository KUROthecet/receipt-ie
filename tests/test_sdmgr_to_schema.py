from baselines.sdmgr.to_schema import boxes_to_receipt
from slm.ocr_lines import load_kie_annotation


def item(label, text, x0, y0, x1, y1):
    return {"label": label, "transcription": text, "points": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}


ANNOTATION = [
    item("Store_name_value", "SAFEWAY", 100, 0, 300, 30),
    item("Store_addr_value", "123MAINST", 80, 40, 320, 60),
    item("Store_addr_value", "SANJOSE,CA", 80, 65, 320, 85),
    item("Date_value", "03/14/2015", 10, 100, 150, 120),
    item("Time_value", "1:05PM", 200, 100, 300, 120),
    item("Prod_item_value", "MILK", 10, 140, 100, 160),
    item("Prod_price_value", "3.49", 300, 140, 350, 160),
    item("Prod_item_value", "BREAD", 10, 170, 100, 190),
    item("Prod_quantity_value", "2", 150, 195, 170, 215),
    item("Prod_price_value", "5.00", 300, 195, 350, 215),
    item("Subtotal_value", "8.49", 300, 230, 350, 250),
    item("Tax_value", "0.51", 300, 255, 350, 275),
    item("Total_value", "9.00", 300, 280, 350, 300),
    item("Others", "THANKYOU", 100, 320, 300, 340),
]


def test_gold_labels_to_receipt():
    receipt = boxes_to_receipt(load_kie_annotation(ANNOTATION), dayfirst=False)
    assert receipt == {
        "merchant_name": "SAFEWAY",
        "merchant_address": "123MAINST SANJOSE,CA",
        "date": "2015-03-14",
        "time": "13:05",
        "items": [
            {"name": "MILK", "quantity": None, "unit_price": None, "total_price": 3.49},
            {"name": "BREAD", "quantity": 2.0, "unit_price": None, "total_price": 5.0},
        ],
        "subtotal": 8.49,
        "tax": 0.51,
        "total": 9.0,
    }


def test_empty_receipt():
    receipt = boxes_to_receipt([])
    assert receipt["items"] == [] and receipt["total"] is None
