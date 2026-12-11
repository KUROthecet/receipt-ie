# Receipt IE

BTL Deep Learning (IT3320E): **Information Extraction from Receipt Images Using OCR and Small Language Models**

Ảnh hoá đơn → PaddleOCR (phát hiện + nhận dạng chữ) → Small Language Model → JSON theo [`schema/receipt.schema.json`](schema/receipt.schema.json)

## Cấu trúc thư mục

| Thư mục | Nội dung | Người phụ trách |
|---|---|---|
| `docs/` | Tài liệu chốt phạm vi, schema, dữ liệu | Nguyệt Anh |
| `schema/` | JSON Schema đầu ra + ví dụ | Nguyệt Anh |
| `common/` | Hàm chuẩn hoá ngày, giờ, tiền, số lượng dùng chung | Tuấn |
| `data/` | Script chuyển nhãn (dữ liệu không đưa lên Git) | Minh Dương |
| `ocr/` | Config, script baseline và fine-tune OCR | Sỹ Nguyên, Nguyệt Anh |
| `slm/` | Chuẩn bị văn bản (Bước 6), prompt, fine-tune SLM | Tuấn, Dũng, Nguyệt Anh |
| `baselines/` | Baseline không dùng LLM: regex, SDMGR (Bước 7) | Tuấn, Nguyệt Anh |
| `eval/` | Script chấm điểm, bảng kết quả | Limialy |
| `app/` | Demo Gradio / Streamlit | Minh Dương |
| `reports/` | Báo cáo, slide, hình | Limialy |
| `tests/` | Test tự động (`python -m pytest`) | Cả nhóm |

Chạy lệnh từ thư mục gốc của repo, vd. `python -m slm.build_inputs ...`. Thư viện cần cho phần đã có: `jsonschema`, `pytest`.

## Tài liệu

- [Chốt phạm vi, schema và dữ liệu](docs/01_pham_vi_schema_du_lieu.md)
- [Cách tải dữ liệu](data/README.md)
- [Bước 6: chuẩn bị văn bản đưa vào SLM](slm/README.md)
- [Bước 7: baseline regex và SDMGR](baselines/README.md)
