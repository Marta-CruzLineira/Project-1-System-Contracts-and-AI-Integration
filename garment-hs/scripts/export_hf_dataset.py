"""Build the source-system export from Hugging Face `Marqo/KAGL` (licence: MIT on the card).

Writes:
  samples/images/<item_id>.jpg
  samples/items.json            C1 records (declared_material from material_overrides.csv)
  samples/labels.csv            ground truth template, filled in by hand
  samples/SOURCE.md             dataset name, revision, licence, selection, skipped images

Usage:
  pip install -e ".[dataset]"
  python scripts/export_hf_dataset.py --per-type 4 --non-garments 5 --revision <commit-sha>

Images are read as raw bytes (decode=False) and opened one by one, so a corrupt image in the
dataset is skipped and replaced by another item instead of crashing the export.
"""

import argparse
import csv
import io
import json
import random
from collections.abc import Iterable
from pathlib import Path

from PIL import Image

DATASET = "Marqo/KAGL"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples"

# KAGL category3 (article type) -> our garment_type. Anything else is skipped.
TYPE_MAP = {
    "Tshirts": "t_shirt",
    "Tops": "t_shirt",
    "Shirts": "shirt_blouse",
    "Sweaters": "sweater",
    "Sweatshirts": "sweater",
    "Jackets": "coat",  # KAGL jackets are mostly padded/wind/track jackets = 61.01/62.01
    "Blazers": "jacket",
    "Rain Jacket": "coat",
    "Trousers": "trousers",
    "Jeans": "trousers",
    "Track Pants": "trousers",
    "Shorts": "shorts",
    "Skirts": "skirt",
    "Dresses": "dress",
}
GENDER_MAP = {"Men": "men", "Boys": "men", "Women": "women", "Girls": "women", "Unisex": "unisex"}


def decode(image_field) -> Image.Image | None:
    """Open the raw image; None if it is missing or corrupt."""
    data = image_field.get("bytes") if isinstance(image_field, dict) else None
    if not data:
        return None
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        return img.convert("RGB")
    except Exception:
        return None


def select(rows: Iterable[dict], per_type: int, non_garments: int, seed: int, scan: int):
    """Bucket rows, shuffle each bucket and keep the first ones whose image decodes.

    Returns (chosen, skipped): chosen = [(garment_type, row, PIL image)], skipped = [item_id].
    """
    buckets: dict[str, list[dict]] = {t: [] for t in sorted(set(TYPE_MAP.values()))}
    others: list[dict] = []
    for i, row in enumerate(rows):
        if i >= scan:
            break
        gtype = TYPE_MAP.get(row.get("category3"))
        if row.get("category1") == "Apparel" and gtype and row.get("gender") in GENDER_MAP:
            buckets[gtype].append(row)
        elif row.get("category1") in ("Footwear", "Accessories"):
            others.append(row)

    rng = random.Random(seed)
    chosen, skipped = [], []

    def take(gtype: str, pool: list[dict], n: int) -> None:
        pool = pool[:]
        rng.shuffle(pool)
        got = 0
        for row in pool:
            if got == n:
                break
            img = decode(row.get("image"))
            if img is None:
                skipped.append(str(row.get("item_ID")))
                continue
            chosen.append((gtype, row, img))
            got += 1
        if got < n:
            print(f"warning: only {got}/{n} usable images for {gtype}; try a larger --scan")

    for gtype, pool in buckets.items():
        take(gtype, pool, per_type)
    take("not_a_garment", others, non_garments)
    return chosen, skipped


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-type", type=int, default=4, help="garments per garment_type")
    ap.add_argument("--non-garments", type=int, default=5)
    ap.add_argument("--revision", default="main", help="pin a commit sha for reproducibility")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--scan", type=int, default=6000, help="rows to scan from the stream")
    args = ap.parse_args()

    from datasets import Image as HFImage  # optional dependency
    from datasets import load_dataset

    ds = load_dataset(DATASET, split="data", streaming=True, revision=args.revision)
    ds = ds.cast_column("image", HFImage(decode=False))  # raw bytes: we decode ourselves
    chosen, skipped = select(ds, args.per_type, args.non_garments, args.seed, args.scan)

    overrides = {}
    ov_path = OUT / "material_overrides.csv"
    if ov_path.exists():
        with ov_path.open(encoding="utf-8") as fh:
            overrides = {r["item_id"]: r["declared_material"] for r in csv.DictReader(fh)}

    (OUT / "images").mkdir(parents=True, exist_ok=True)
    items, labels = [], []
    for gtype, row, img in chosen:
        item_id = str(row["item_ID"])
        rel = f"images/{item_id}.jpg"
        img.save(OUT / rel, "JPEG", quality=90)
        rec = {"item_id": item_id, "image_paths": [rel]}
        if overrides.get(item_id):
            rec["declared_material"] = overrides[item_id]
        items.append(rec)
        labels.append(
            {
                "item_id": item_id,
                "kagl_category3": row.get("category3"),
                "kagl_gender": row.get("gender"),
                "kagl_text": (row.get("text") or "")[:120],
                "expected_garment_type": gtype,
                "expected_gender": GENDER_MAP.get(row.get("gender"), "unknown"),
                "expected_construction": "",  # fill by hand: knitted / woven
                "declared_material": overrides.get(item_id, ""),  # fill by hand or leave empty
                "expected_hs_code": "",  # filled from data/hs_lookup.csv
            }
        )

    (OUT / "items.json").write_text(json.dumps(items, indent=2), encoding="utf-8")
    with (OUT / "labels.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(labels[0]))
        w.writeheader()
        w.writerows(labels)
    (OUT / "SOURCE.md").write_text(
        f"# Source data\n\n- Dataset: https://huggingface.co/datasets/{DATASET}\n"
        f"- Revision: `{args.revision}`\n- Licence: MIT (dataset card). The card states Marqo does "
        "not own the data; it originates from the Kaggle 'Fashion Product Images' dataset "
        f"(Param Aggarwal).\n- Selection: seed {args.seed}, {args.per_type} per garment type, "
        f"{args.non_garments} non-garments, first {args.scan} rows scanned.\n"
        f"- Skipped (corrupt image in the dataset): {', '.join(skipped) or 'none'}\n"
        "- Images are not committed (see .gitignore).\n",
        encoding="utf-8",
    )
    print(
        f"wrote {len(items)} items to {OUT / 'items.json'} ({len(skipped)} corrupt images skipped)"
    )


if __name__ == "__main__":
    main()
