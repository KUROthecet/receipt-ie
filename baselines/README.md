# Bước 7: Baseline không dùng LLM

Cả hai baseline đều xuất JSON theo [`schema/receipt.schema.json`](../schema/receipt.schema.json), mỗi dòng một hoá đơn, thêm khoá `id`.

## 7a. Regex / luật (`regex_kie.py`)

Đầu vào là file JSONL của Bước 6 (`slm/build_inputs.py`), dùng trường `plain`.

```bash
python -m baselines.regex_kie --inputs data/processed/inputs/sroie_gt.jsonl --out outputs/regex/sroie_gt.jsonl
python -m baselines.regex_kie --inputs data/processed/inputs/cord_test_gt.jsonl --out outputs/regex/cord_test_gt.jsonl
```

- Tên cửa hàng: dòng đầu có hậu tố công ty (SDN BHD, ENTERPRISE, MART…), nối dòng sau nếu tên bị xuống dòng
- Địa chỉ: các dòng ngay sau tên, dừng ở dòng TEL / GST / INVOICE / ngày / số điện thoại
- Ngày, giờ: regex nhiều định dạng (`25/12/2018`, `14-Mar-15`, `Mar 14, 2015`, `1:05 PM`…)
- Tổng tiền: dòng TOTAL cuối cùng **trước** phần thanh toán (CASH / CHANGE…), bỏ dòng SUBTOTAL, QTY, EXCL GST
- Tạm tính, thuế: dòng SUBTOTAL / TAX, GST, VAT, PB1, PAJAK…
- Món hàng: các dòng trước SUBTOTAL / TOTAL, giá là các số ở cuối dòng, số lượng ở đầu dòng; ghép món in trên 2 dòng

Luật được chỉnh trên SROIE `000–399` và CORD train + validation. Chỉ báo cáo kết quả trên phần còn lại (SROIE `400–625`, CORD test).

## 7b. SDMGR (`sdmgr/`)

| Việc | Người làm | Lệnh / file |
|---|---|---|
| Train, eval, dự đoán tập test | Nguyệt Anh | `bash baselines/sdmgr/run_kaggle.sh` trên Kaggle (GPU T4) |
| Chuyển kết quả về schema | Tuấn | `python -m baselines.sdmgr.to_schema ...` |

- `run_kaggle.sh`:
  - Clone PaddleOCR đúng commit `5cf9233`, cài `paddlepaddle-gpu==3.2.0` (CUDA 12.6)
  - Cài thêm `paddlenlp==2.6.1` + `huggingface_hub==0.19.4`
    - PaddleOCR vẫn import `paddlenlp` khi build model KIE, kể cả SDMGR, nhưng `requirements.txt` không có
    - Bản 2.5.2 PaddleOCR ghi trong `ppstructure/kie/requirements.txt` dùng `paddle.fluid`, đã bị xoá ở Paddle 3 → lỗi
  - Tải WildReceipt bản đã chuyển cho PaddleOCR
  - Train với config gốc `configs/kie/sdmgr/kie_unet_sdmgr.yml` (60 epoch, Adam, lr 0.001)
    - Ghi đè `Optimizer.lr.decay_epochs=[60,80]`: config gốc có 3 mốc giảm lr nhưng chỉ 3 giá trị lr, Paddle 3 báo lỗi
    - Với 60 epoch, lr vẫn giữ 0.001 sau 2 epoch warmup như config gốc
  - Eval (hmean) và dự đoán tập test
- Đã chạy thử toàn bộ quy trình trên CPU (Python 3.11, Paddle 3.2.0, 1 epoch, 8 ảnh): train, eval, dự đoán, `to_schema` đều chạy; chưa chạy thử bản GPU
- Chạy trên Windows: đặt `PYTHONUTF8=1`, nếu không `infer_kie.py` lỗi khi ghi ký tự lạ (vd. `￥`)
- Nguyệt Anh gửi lại 3 file trong `PaddleOCR/output/sdmgr/`:
  - `best_accuracy.pdparams` (+ `best_accuracy.pdopt`, `best_accuracy.states`)
  - `train.log`, `eval.log`
  - `predicts_kie.txt`
- Chuyển kết quả về schema:

```bash
python -m baselines.sdmgr.to_schema --labels data/raw/wildreceipt/wildreceipt_test.txt \
    --classes data/raw/wildreceipt/class_list.txt --preds <predicts_kie.txt> --out outputs/sdmgr/wild_test_pred.jsonl
# Nhãn đúng của cùng tập test, để chấm điểm
python -m baselines.sdmgr.to_schema --labels data/raw/wildreceipt/wildreceipt_test.txt \
    --classes data/raw/wildreceipt/class_list.txt --out outputs/sdmgr/wild_test_gold.jsonl
```

- Quy tắc ghép nhãn box thành JSON:
  - Nhiều box cùng nhãn tên / địa chỉ → nối theo thứ tự đọc
  - `subtotal`, `tax` lấy box đầu tiên; `total` lấy box cuối cùng
  - Món hàng: mỗi hàng ngang có `Prod_item_value` là một món; số lượng, giá lấy trong cùng hàng, nếu không có thì lấy ở hàng ngay dưới
  - WildReceipt không phân biệt đơn giá và thành tiền → `unit_price` luôn `null`
- Lưu ý: chữ trong WildReceipt đã bị bỏ dấu cách (`THANKYOUFORSHOPPING`) → khi chấm tên và địa chỉ nên so sau khi bỏ khoảng trắng
