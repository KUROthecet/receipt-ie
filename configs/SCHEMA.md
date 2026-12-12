# Common receipt JSON schema

The project uses two related schemas:

- `../schema/receipt.schema.json`: the team's canonical structured JSON returned by the extraction pipeline.
- `dataset_record.schema.json`: one converted training/evaluation record, including image metadata, OCR lines, ground truth fields, and source provenance.

Converted datasets should be stored as JSONL with one `dataset_record` object per line. Paths use `/` and are relative to the project root. Text and labels use UTF-8.

## Required conventions

- Normalize strings, monetary values, dates, times, and quantities during conversion with `common/normalize.py`, so `fields` validates directly against the canonical receipt schema. OCR line text remains unchanged.
- Every extraction object always has the same keys. Use `null` for a missing scalar and `[]` for no item rows.
- `annotated_fields` determines which ground-truth fields a dataset actually supervises. Never score or train a field merely because its value is `null`.
- Preserve the original line label in `source_label`; put its common equivalent in `label`.
- Set `ignore` to `true` for empty or illegible text regions. Do not silently delete them during initial conversion.
- Keep the official test split unchanged. A `dev` split must be created only from the original training split when a dataset has no official validation set.

## Dataset coverage and initial mapping

| Source dataset | Common extraction fields | Split policy |
| --- | --- | --- |
| SROIE | `merchant_name`, `merchant_address`, `date`, `total` | Split original train into train/dev; preserve original test |
| CORD | store/address/date/time where available; item fields; subtotal/tax/total where available | Preserve official train/validation/test; rename validation to dev |
| WildReceipt | line labels for store/address/date/time/items/subtotal/tax/total | Split original train into train/dev; preserve original test |

### SROIE entity mapping

| Source | Common |
| --- | --- |
| `company` | `merchant_name` |
| `address` | `merchant_address` |
| `date` | `date` |
| `total` | `total` |

### WildReceipt line-label mapping

Both `*_key` and `*_value` labels map to the same common semantic label for OCR/KIE experiments. The original distinction remains available in `source_label`.

| Source label prefix | Common line label |
| --- | --- |
| `Store_name_*` | `merchant_name` |
| `Store_addr_*` | `merchant_address` |
| `Date_*` | `date` |
| `Time_*` | `time` |
| `Prod_item_*` | `item_name` |
| `Prod_quantity_*` | `item_quantity` |
| `Prod_price_*` | `item_total_price` |
| `Subtotal_*` | `subtotal` |
| `Tax_*` | `tax` |
| `Total_*` | `total` |
| `Ignore` | `ignore` |
| `Others`, unsupported fields | `other` |

`Tips_*` is retained in `source_label` but maps to `other`, because tips is outside the agreed final output fields.

## Versioning

The initial schema version is `1.0.0`. Increment:

- patch for documentation or constraints that do not change record meaning;
- minor when adding backward-compatible optional fields;
- major when renaming/removing fields or changing their meaning.
