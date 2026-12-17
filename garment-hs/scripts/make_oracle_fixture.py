"""Build tests/fixtures/oracle_attributes.json from samples/labels.csv.

The "oracle" answers exactly what the human labels say. Running send-fixture with it measures
everything AFTER the LLM (lookup, status, destination, evidence) as if the LLM were perfect.
It is NOT a measurement of the LLM: S1-S3 with it are 100 % by construction.
"""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    out = {}
    for row in csv.DictReader((ROOT / "samples" / "labels.csv").open(encoding="utf-8")):
        if row["group"] == "garment":
            out[row["item_id"]] = {
                "garment_type": row["expected_garment_type"],
                "construction": row["expected_construction"],
                "gender": row["expected_gender"],
                "short_description": f"Oracle label: {row['kagl_category3']} ({row['group']})",
                "confidence": "high",
            }
        elif row["group"] == "non_garment":
            out[row["item_id"]] = {
                "garment_type": "not_a_garment",
                "construction": "uncertain",
                "gender": "unknown",
                "short_description": f"Oracle label: {row['kagl_category3']}",
                "confidence": "high",
            }
    path = ROOT / "tests" / "fixtures" / "oracle_attributes.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(out)} items to {path}")


if __name__ == "__main__":
    main()
