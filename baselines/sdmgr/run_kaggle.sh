#!/usr/bin/env bash
# Train + eval + predict SDMGR on WildReceipt (Kaggle GPU T4 / Colab).
# Usage in a notebook cell:  !bash run_kaggle.sh
set -euo pipefail

WORK=${WORK:-/kaggle/working}
PADDLEOCR_COMMIT=5cf92330404ea5860077b488557bdce2268e980e
CFG=configs/kie/sdmgr/kie_unet_sdmgr.yml
OUT=./output/sdmgr

cd "$WORK"

if [ ! -d PaddleOCR ]; then
  git init -q PaddleOCR
  git -C PaddleOCR remote add origin https://github.com/PaddlePaddle/PaddleOCR.git
  git -C PaddleOCR fetch -q --depth 1 origin "$PADDLEOCR_COMMIT"
  git -C PaddleOCR checkout -q FETCH_HEAD
fi
python -m pip install -q paddlepaddle-gpu==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
python -m pip install -q -r PaddleOCR/requirements.txt
# the kie backbones import paddlenlp even for SDMGR; 2.5.2 still uses paddle.fluid (gone in Paddle 3)
python -m pip install -q paddlenlp==2.6.1 huggingface_hub==0.19.4
export PYTHONUTF8=1

if [ ! -d wildreceipt ]; then
  wget -q https://paddleocr.bj.bcebos.com/ppstructure/dataset/wildreceipt.tar
  tar xf wildreceipt.tar
fi
mkdir -p PaddleOCR/train_data
ln -sfn "$WORK/wildreceipt" PaddleOCR/train_data/wildreceipt

cd PaddleOCR
mkdir -p "$OUT"
# train.py writes its own log to $OUT/train.log
# the stock config has 3 lr boundaries for 3 values, which Paddle 3 rejects
python tools/train.py -c "$CFG" -o Global.save_model_dir="$OUT" Global.use_visualdl=False "Optimizer.lr.decay_epochs=[60,80]"
python tools/eval.py -c "$CFG" -o Global.checkpoints="$OUT/best_accuracy" 2>&1 | tee "$OUT/eval.log"
python tools/infer_kie.py -c "$CFG" -o \
  Global.checkpoints="$OUT/best_accuracy" \
  Global.infer_img=./train_data/wildreceipt/wildreceipt_test.txt \
  Global.save_res_path="$OUT/predicts_kie.txt"
