# Chốt phạm vi, schema và dữ liệu (Bước 1)

## 1. Các trường cần trích xuất

| Trường | Kiểu | Ý nghĩa | Ví dụ |
|---|---|---|---|
| `merchant_name` | chuỗi / null | Tên cửa hàng | `"STARBUCKS STORE #10208"` |
| `merchant_address` | chuỗi / null | Địa chỉ cửa hàng | `"11302 EUCLID AVENUE, CLEVELAND, OH"` |
| `date` | chuỗi / null | Ngày, dạng `YYYY-MM-DD` | `"2015-03-14"` |
| `time` | chuỗi / null | Giờ, dạng `HH:MM` (24h) | `"09:42"` |
| `items` | danh sách | Các món đã mua | xem dưới |
| `items[].name` | chuỗi | Tên món | `"Grande Latte"` |
| `items[].quantity` | số / null | Số lượng | `1` |
| `items[].unit_price` | số / null | Đơn giá | `4.5` |
| `items[].total_price` | số / null | Thành tiền của món | `4.5` |
| `subtotal` | số / null | Tạm tính | `4.95` |
| `tax` | số / null | Thuế | `null` |
| `total` | số / null | Tổng tiền | `4.95` |

## 2. Schema JSON

- File schema: [`schema/receipt.schema.json`](../schema/receipt.schema.json) (JSON Schema 2020-12)
- File ví dụ: [`schema/example_receipt.json`](../schema/example_receipt.json)
- Quy tắc:
  - Luôn đủ 8 khoá, không thêm khoá khác
  - Trường không có trên hoá đơn → `null`
  - Không có món nào → `items: []`
  - Ngày → `YYYY-MM-DD`
    - Hoá đơn Malaysia, Indonesia, Việt Nam ghi ngày trước tháng → đọc theo `dd/mm/yyyy`
    - Nếu đọc kiểu ngày trước không hợp lệ (vd. `03/14/2015`) thì đổi sang tháng trước
    - WildReceipt có cả hoá đơn Mỹ (`mm/dd`) lẫn châu Âu (`dd.mm`) → nhãn đúng và dự đoán phải dùng cùng một quy tắc
  - Giờ → `HH:MM` 24h, bỏ giây
  - Tiền → số, bỏ ký hiệu tiền tệ và dấu phân cách hàng nghìn
    - `"RM 4.95"` (SROIE) → `4.95`
    - `"25,000"` (CORD) → `25000`
    - `"45.000"` (hoá đơn Việt) → `45000`
    - Được phép âm: phiếu điều chỉnh / hoàn tiền (SROIE có hoá đơn tổng `-1.73`)
  - Chuỗi → giữ nguyên như in trên hoá đơn, chỉ gộp khoảng trắng thừa
  - `quantity` > 0, được phép số lẻ (vd. 1.5 kg)
  - Không lấy: giảm giá, phí dịch vụ, tiền khách đưa, tiền thối lại
- Các quy tắc trên đã viết thành hàm trong [`common/normalize.py`](../common/normalize.py): `parse_money`, `parse_date`, `parse_time`, `parse_quantity`, `clean_text` → script chuyển nhãn và script chấm điểm dùng chung

## 3. Bộ dữ liệu

| Bộ | Hoá đơn | Số ảnh | Nhãn có sẵn | Dùng cho |
|---|---|---|---|---|
| SROIE 2019 | Malaysia, tiếng Anh | 626 train + tập test | Box + chữ từng dòng; 4 trường | Fine-tune OCR; chấm 4 trường |
| CORD v2 | Indonesia | 800 / 100 / 100 | Box + chữ từng từ; món hàng, tạm tính, thuế, tổng | Chấm danh sách món, tạm tính, thuế, tổng |
| WildReceipt | Tiếng Anh | 1267 / 472 | Box + chữ + 1 trong 26 nhãn cho từng box | Baseline SDMGR; chấm gần đủ trường |
| MC-OCR 2021 (mở rộng) | Việt Nam | kiểm tra khi tải | 4 trường | Phần tiếng Việt |

- Lưu ý:
  - **CORD không phải hoá đơn tiếng Anh** mà là hoá đơn Indonesia
    - Bản công khai đã xoá thông tin cửa hàng và thanh toán
    - → Không có tên, địa chỉ, ngày, giờ
  - SROIE chỉ có 4 trường, không có món hàng
  - Không bộ nào có đủ mọi trường
    - → Mỗi trường chỉ chấm trên các bộ có nhãn cho trường đó (xem bảng 4)
  - MC-OCR: từ điển PP-OCRv6 thiếu phần lớn chữ có dấu tiếng Việt
    - → Phải mở rộng từ điển và fine-tune nhận dạng chữ

## 4. Ánh xạ nhãn gốc → schema

| Trường | SROIE | CORD v2 | WildReceipt | MC-OCR 2021 |
|---|---|---|---|---|
| `merchant_name` | `company` | – | `Store_name_value` | `SELLER` |
| `merchant_address` | `address` | – | `Store_addr_value` | `ADDRESS` |
| `date` | `date` | – | `Date_value` | `TIMESTAMP` (phần ngày) |
| `time` | – | – | `Time_value` | `TIMESTAMP` (phần giờ) |
| `items[].name` | – | `menu.nm` | `Prod_item_value` | – |
| `items[].quantity` | – | `menu.cnt` | `Prod_quantity_value` | – |
| `items[].unit_price` | – | `menu.unitprice` | – | – |
| `items[].total_price` | – | `menu.price` | `Prod_price_value` | – |
| `subtotal` | – | `sub_total.subtotal_price` | `Subtotal_value` | – |
| `tax` | – | `sub_total.tax_price` | `Tax_value` | – |
| `total` | `total` | `total.total_price` | `Total_value` | `TOTAL_COST` |

- Ghi chú khi chuyển nhãn:
  - SROIE:
    - `total` có thể kèm ký hiệu tiền → chuẩn hoá về số
    - `date` có cả dạng `"20180304"` → `parse_date` đã xử lý
    - Chữ trong file box có lỗi nhỏ so với nhãn trường (`SDN BND` / `SDN BHD`)
  - CORD:
    - `menu.cnt` có dạng `"2"`, `"1 x"`, `"x1"`, `"1.00"` → lấy số
    - `menu`, `sub_total` có khi là object, có khi là list → luôn đưa về list
    - Món con nằm trong `menu[].sub` → bỏ; bỏ cả món huỷ (`void_menu`)
  - WildReceipt:
    - Nhãn gắn cho từng box, không có liên kết món ↔ số lượng ↔ giá
    - → Ghép thành món theo hàng ngang khi tạo JSON đúng (đã làm trong `baselines/sdmgr/to_schema.py`)
    - → Danh sách món của WildReceipt chỉ để tham khảo, không đưa vào bảng kết quả chính
    - Chữ trong box đã bị bỏ dấu cách → so tên, địa chỉ sau khi bỏ khoảng trắng
  - MC-OCR: `TIMESTAMP` chứa cả ngày và giờ → tách thành `date` và `time`
    - Tên nhãn lấy theo mô tả của ban tổ chức, kiểm tra lại khi tải dữ liệu

## 5. Ai dùng file này

- Bước 2 (Minh Dương): script chuyển nhãn theo bảng 4, quy tắc chuẩn hoá ở mục 2
- Bước 8–9 (Dũng, Nguyệt Anh): prompt và constrained decoding dùng `schema/receipt.schema.json`
- Bước 10 (Limialy): script chấm điểm dùng cùng quy tắc chuẩn hoá ở mục 2
