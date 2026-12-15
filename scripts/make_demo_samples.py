"""Create a small offline demo source export (placeholder images) for Day 2 runs.

It covers the happy path and every required input failure, so the CLI can be shown working
before the real dataset is exported. Writes samples/demo/.
"""

import io
import json
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "samples" / "demo"


def img(name: str, fmt: str = "JPEG", size=(256, 320), color=(30, 50, 110)) -> str:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    (OUT / "images" / name).write_bytes(buf.getvalue())
    return f"images/{name}"


def main() -> None:
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    (OUT / "images" / "spec.pdf").write_bytes(b"%PDF-1.7 demo")
    (OUT / "images" / "fake.jpg").write_bytes(b"%PDF-1.7 demo pretending to be a jpg")
    a, b, c, d = img("a.jpg"), img("b.png", "PNG"), img("c.webp", "WEBP"), img("d.jpg")
    items = [
        {"item_id": "DEMO-TEE", "image_paths": [a], "declared_material": "cotton"},
        {"item_id": "DEMO-JEANS", "image_paths": [a, b], "declared_material": "cotton"},
        {"item_id": "DEMO-DRESS", "image_paths": [c], "declared_material": "viscose"},
        {"item_id": "DEMO-NO-MATERIAL", "image_paths": [a]},
        {"item_id": "DEMO-UNCERTAIN", "image_paths": [a], "declared_material": "wool"},
        {"item_id": "DEMO-BAD-JSON", "image_paths": [a], "declared_material": "cotton"},
        {"item_id": "DEMO-MISSING-FIELD", "image_paths": [a], "declared_material": "cotton"},
        {"image_paths": [a]},
        {"item_id": "DEMO-FOUR", "image_paths": [a, b, c, d]},
        {"item_id": "DEMO-PDF", "image_paths": ["images/spec.pdf"]},
        {"item_id": "DEMO-FAKE", "image_paths": ["images/fake.jpg"]},
        {"item_id": "DEMO-TEE", "image_paths": [a], "declared_material": "cotton"},
    ]
    (OUT / "items.json").write_text(json.dumps(items, indent=2))
    print(f"wrote {len(items)} records to {OUT / 'items.json'}")


if __name__ == "__main__":
    main()
