"""export_hf_dataset.select must skip corrupt images instead of crashing (no network)."""

import importlib.util
import io

from PIL import Image

from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("export", ROOT / "scripts" / "export_hf_dataset.py")
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 100), (200, 0, 0)).save(buf, "JPEG")
    return buf.getvalue()


def row(i, cat3="Tshirts", cat1="Apparel", good=True):
    data = jpeg() if good else b"\xff\xd8\xff\xe0broken data stream"
    return {
        "item_ID": i,
        "category1": cat1,
        "category3": cat3,
        "gender": "Men",
        "image": {"bytes": data, "path": None},
    }


def test_corrupt_images_are_skipped_and_replaced():
    rows = [
        row(1, good=False),
        row(2),
        row(3, good=False),
        row(4),
        row(5),
        row(6, cat1="Footwear", cat3="Casual Shoes"),
        row(7, cat1="Footwear", good=False),
    ]
    chosen, skipped = export.select(rows, per_type=3, non_garments=1, seed=1, scan=100)
    tees = [r["item_ID"] for g, r, _ in chosen if g == "t_shirt"]
    assert sorted(tees) == [2, 4, 5]
    assert [r["item_ID"] for g, r, _ in chosen if g == "not_a_garment"] == [6]
    assert {"1", "3"} <= set(skipped)


def test_missing_image_bytes():
    assert export.decode(None) is None
    assert export.decode({"bytes": None, "path": "x.jpg"}) is None
