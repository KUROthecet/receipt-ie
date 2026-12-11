from slm.ocr_lines import OcrBox, load_paddleocr_json
from slm.reading_order import reading_order
from slm.serialize import to_layout, to_plain


def box(text, x0, y0, x1, y1):
    return OcrBox(text, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def test_rows_sorted_top_down_left_right():
    boxes = [
        box("9.00", 300, 52, 340, 70),
        box("TOTAL", 10, 50, 80, 70),
        box("SHOP", 10, 0, 80, 20),
    ]
    assert to_plain(reading_order(boxes)) == "SHOP\nTOTAL 9.00"


def test_slightly_skewed_boxes_stay_in_one_row():
    boxes = [box("NASI", 10, 100, 60, 120), box("GORENG", 65, 104, 130, 124), box("25,000", 300, 108, 360, 128)]
    rows = reading_order(boxes)
    assert len(rows) == 1
    assert [segment.text for segment in rows[0].segments] == ["NASI GORENG", "25,000"]


def test_layout_coordinates_are_scaled_to_text_area():
    boxes = [box("A", 100, 100, 200, 150), box("B", 300, 300, 500, 400)]
    assert to_layout(reading_order(boxes)) == "[0,0,250,167] A\n[500,667,1000,1000] B"


def test_paddleocr_json(tmp_path):
    path = tmp_path / "x_res.json"
    path.write_text(
        '{"res": {"rec_texts": ["TOTAL", "", "9.00"], '
        '"rec_polys": [[[0,0],[50,0],[50,10],[0,10]], [[0,20],[5,20],[5,30],[0,30]], '
        '[[90,0],[120,0],[120,10],[90,10]]]}}',
        encoding="utf-8",
    )
    boxes = load_paddleocr_json(path)
    assert [b.text for b in boxes] == ["TOTAL", "9.00"]
    assert to_plain(reading_order(boxes)) == "TOTAL 9.00"
