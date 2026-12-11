# Bước 6: Chuẩn bị văn bản đưa vào SLM

Đọc box chữ (từ nhãn gốc hoặc từ PaddleOCR) → sắp theo thứ tự đọc → xuất 2 kiểu văn bản cho SLM.

```bash
# OCR đúng (lấy từ nhãn gốc)
python -m slm.build_inputs --dataset sroie --src data/raw/sroie --out data/processed/inputs/sroie_gt.jsonl
python -m slm.build_inputs --dataset cord --split test --src data/raw/cord --out data/processed/inputs/cord_test_gt.jsonl
python -m slm.build_inputs --dataset wildreceipt --split test --src data/raw/wildreceipt --out data/processed/inputs/wild_test_gt.jsonl

# OCR chưa fine-tune / đã fine-tune: thư mục chứa các file *_res.json của PaddleOCR (res.save_to_json)
python -m slm.build_inputs --dataset paddleocr --src <thư mục> --source ocr_pretrained --out data/processed/inputs/sroie_ocr_pretrained.jsonl
python -m slm.build_inputs --dataset paddleocr --src <thư mục> --source ocr_finetuned --out data/processed/inputs/sroie_ocr_finetuned.jsonl
```

## Đầu ra

Mỗi dòng một hoá đơn:

```json
{"id": "000", "source": "ocr_gt", "plain": "...", "layout": "..."}
```

- `plain`: mỗi hàng ngang một dòng, các box trong hàng nối bằng dấu cách
- `layout`: mỗi cụm chữ một dòng, kèm toạ độ `[x0,y0,x1,y1]` chuẩn hoá 0–1000 theo vùng có chữ

```
plain                                   layout
BOOK TA .K(TAMAN DAYA) SDN BND          [55,60,993,101] BOOK TA .K(TAMAN DAYA) SDN BND
TOTAL: 9.00                             [428,101,620,120] 789417-W
```

## Cách sắp thứ tự đọc (`reading_order.py`)

- Sắp box theo tâm theo chiều dọc
- Box chồng lên hàng hiện tại ≥ 50% chiều cao → cùng hàng, không thì mở hàng mới
- Trong hàng: sắp trái → phải; 2 box cách nhau ≤ 1 lần chiều cao chữ → gộp thành 1 cụm (dùng cho `layout`)
- Toạ độ chuẩn hoá theo vùng có chữ nên không cần kích thước ảnh

## Ba nguồn văn bản (để so sánh lỗi OCR lan sang trích xuất)

| `source` | Lấy từ | Khi nào có |
|---|---|---|
| `ocr_gt` | Nhãn gốc của bộ dữ liệu | Có ngay |
| `ocr_pretrained` | PaddleOCR chưa fine-tune | Sau Bước 4 |
| `ocr_finetuned` | PaddleOCR đã fine-tune | Sau Bước 5 |

## Lưu ý theo bộ dữ liệu

- SROIE: chữ trong file box có lỗi nhỏ so với nhãn trường (`SDN BND` thay vì `SDN BHD`), kể cả ở nguồn `ocr_gt`
- CORD: nhãn ở mức từ; chỉ lấy `valid_line` (vùng che thông tin cửa hàng bị bỏ qua)
- WildReceipt: chữ trong mỗi box đã bị bỏ dấu cách (`THANKYOUFORSHOPPING`)
