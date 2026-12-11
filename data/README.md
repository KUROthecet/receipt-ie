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
