# Receipt dataset EDA

Generated from the canonical JSONL files. The three datasets contain
3712 images and 139535 OCR lines.

## Split summary

| dataset     | split   |   images |   ocr_lines |   lines_mean |   lines_median |   lines_p95 |   chars_mean |   chars_p95 |   tokens_mean |   ignored_rate |   width_median |   height_median |
|:------------|:--------|---------:|------------:|-------------:|---------------:|------------:|-------------:|------------:|--------------:|---------------:|---------------:|----------------:|
| cord        | train   |      800 |       11938 |        14.92 |             12 |       33    |         8.79 |          20 |          1.74 |        0.07966 |            864 |            1296 |
| cord        | dev     |      100 |        1355 |        13.55 |             12 |       26.1  |         8.55 |          20 |          1.77 |        0.10037 |            864 |            1296 |
| cord        | test    |      100 |        1426 |        14.26 |             12 |       32.05 |         8.92 |          20 |          1.78 |        0.08205 |            864 |            1296 |
| sroie       | train   |      563 |       30169 |        53.59 |             50 |       86    |        11.52 |          32 |          2.15 |        0       |            816 |            1681 |
| sroie       | dev     |       63 |        3457 |        54.87 |             49 |       92.8  |        11.37 |          32 |          2.14 |        0       |            761 |            1705 |
| sroie       | test    |      347 |       18705 |        53.9  |             51 |       86    |        11.31 |          31 |          2.12 |        0       |            880 |            1728 |
| wildreceipt | train   |     1140 |       47824 |        41.95 |             38 |       76    |         8.58 |          22 |          1    |        0.06909 |            400 |             478 |
| wildreceipt | dev     |      127 |        5394 |        42.47 |             38 |       75.7  |         8.76 |          22 |          1    |        0.07249 |            450 |             535 |
| wildreceipt | test    |      472 |       19267 |        40.82 |             37 |       74    |         8.77 |          22 |          1    |        0.05107 |            485 |             640 |

## Field coverage

`annotated_records` reports whether the dataset supervises a field;
`nonempty_records` reports actual non-null content.

| dataset     | field            |   records |   annotated_records |   nonempty_records |   nonempty_rate |
|:------------|:-----------------|----------:|--------------------:|-------------------:|----------------:|
| cord        | merchant_name    |      1000 |                   0 |                  0 |         0       |
| cord        | merchant_address |      1000 |                   0 |                  0 |         0       |
| cord        | date             |      1000 |                   0 |                  0 |         0       |
| cord        | time             |      1000 |                   0 |                  0 |         0       |
| cord        | items            |      1000 |                 995 |                996 |         0.996   |
| cord        | subtotal         |      1000 |                 661 |                661 |         0.661   |
| cord        | tax              |      1000 |                 444 |                439 |         0.439   |
| cord        | total            |      1000 |                 972 |                972 |         0.972   |
| sroie       | merchant_name    |       973 |                 973 |                973 |         1       |
| sroie       | merchant_address |       973 |                 972 |                972 |         0.99897 |
| sroie       | date             |       973 |                 973 |                972 |         0.99897 |
| sroie       | time             |       973 |                   0 |                  0 |         0       |
| sroie       | items            |       973 |                   0 |                  0 |         0       |
| sroie       | subtotal         |       973 |                   0 |                  0 |         0       |
| sroie       | tax              |       973 |                   0 |                  0 |         0       |
| sroie       | total            |       973 |                 973 |                972 |         0.99897 |
| wildreceipt | merchant_name    |      1739 |                1739 |               1308 |         0.75216 |
| wildreceipt | merchant_address |      1739 |                1739 |               1193 |         0.68603 |
| wildreceipt | date             |      1739 |                1739 |               1276 |         0.73376 |
| wildreceipt | time             |      1739 |                1739 |               1389 |         0.79873 |
| wildreceipt | items            |      1739 |                1739 |               1603 |         0.92179 |
| wildreceipt | subtotal         |      1739 |                1739 |               1234 |         0.7096  |
| wildreceipt | tax              |      1739 |                1739 |               1170 |         0.6728  |
| wildreceipt | total            |      1739 |                1739 |               1538 |         0.88442 |

## Image-quality proxies

These values are heuristics for triage, not ground-truth quality labels. Images
are resized to at most 1000 pixels on the longest side before measurement.
Lower Laplacian variance suggests blur; higher high-frequency residual suggests
noise; Hough-line angle estimates skew. Inspect the candidate images manually
before excluding or augmenting them.

| dataset     |   blur_score |   noise_score |   brightness |   skew_degrees |
|:------------|-------------:|--------------:|-------------:|---------------:|
| cord        |      255.687 |        1.5238 |      143.723 |              0 |
| sroie       |     1728.72  |        3.5059 |      239.429 |              0 |
| wildreceipt |     1332.03  |        3.4233 |      156.649 |              0 |

See `quality_candidates.csv` for the 20 strongest candidates in each category.
