# Dữ liệu

Dữ liệu không đưa lên Git. Mỗi người tự tải về đúng thư mục dưới đây.

```
data/
├── raw/            # dữ liệu gốc, giữ nguyên
│   ├── sroie/
│   ├── cord/
│   ├── wildreceipt/
│   └── mcocr/
└── processed/      # đã chuyển về schema chung + nhãn PaddleOCR
```

| Bộ | Nguồn tải |
|---|---|
| SROIE 2019 | https://rrc.cvc.uab.es/?ch=13 (cần đăng ký tài khoản) |
| CORD v2 | https://huggingface.co/datasets/naver-clova-ix/cord-v2 |
| WildReceipt | https://download.openmmlab.com/mmocr/data/wildreceipt.tar |
| WildReceipt (đã chuyển cho PaddleOCR) | https://paddleocr.bj.bcebos.com/ppstructure/dataset/wildreceipt.tar |
| MC-OCR 2021 | https://www.rivf2021-mc-ocr.vietnlp.com/ |

Chi tiết nhãn và cách ánh xạ: [`docs/01_pham_vi_schema_du_lieu.md`](../docs/01_pham_vi_schema_du_lieu.md)

## Chuẩn bị môi trường

Từ thư mục gốc của repository:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-data.txt
```

## Chuyển đổi và kiểm tra

Các script chuyển dữ liệu tạo JSONL với `fields` tuân thủ trực tiếp
[`schema/receipt.schema.json`](../schema/receipt.schema.json). Ngày, giờ, tiền và số
lượng được chuẩn hoá bằng [`common/normalize.py`](../common/normalize.py); chữ OCR
gốc trong `ocr_lines` không bị thay đổi.

```powershell
.venv\Scripts\python data/scripts/convert_cord.py
.venv\Scripts\python data/scripts/convert_sroie.py
.venv\Scripts\python data/scripts/convert_wildreceipt.py

.venv\Scripts\python data/scripts/validate_processed.py cord
.venv\Scripts\python data/scripts/validate_processed.py sroie
.venv\Scripts\python data/scripts/validate_processed.py wildreceipt

.venv\Scripts\python data/scripts/build_paddleocr_labels.py
.venv\Scripts\python data/scripts/validate_paddleocr.py
.venv\Scripts\python data/scripts/run_eda.py
```

SROIE và WildReceipt tạo tập `dev` quyết định với `seed=42` và
`dev_ratio=0.10`; tập test chính thức được giữ nguyên. CORD giữ nguyên ba tập
chính thức và đổi tên `validation` thành `dev`.
