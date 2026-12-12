
from datasets import load_dataset
from pathlib import Path
from tqdm import tqdm
import json

dataset = load_dataset("naver-clova-ix/cord-v2")

root = Path("data/raw/cord")

for split in ["train", "validation", "test"]:
    image_dir = root / split / "images"
    label_dir = root / split / "labels"

    image_dir.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)

    for i, sample in enumerate(tqdm(dataset[split], desc=split)):
        name = f"{i:04d}"

        sample["image"].convert("RGB").save(
            image_dir / f"{name}.png"
        )

        ground_truth = json.loads(sample["ground_truth"])

        with open(
            label_dir / f"{name}.json",
            "w",
            encoding="utf-8"
        ) as f:
            json.dump(
                ground_truth,
                f,
                ensure_ascii=False,
                indent=2
            )

    print(f"{split}: {len(dataset[split])} samples")

print("Download CORD v2 completed!")
