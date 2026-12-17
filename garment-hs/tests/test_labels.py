"""The test-set labels must stay consistent with the lookup table and the input file."""

import csv
import json

from garment_hs.lookup import classify
from garment_hs.models import GarmentAttributes
from tests.conftest import ROOT

SAMPLES = ROOT / "samples"


def labels():
    with (SAMPLES / "labels.csv").open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_counts():
    groups = [r["group"] for r in labels()]
    assert (groups.count("garment"), groups.count("non_garment"), groups.count("broken_input")) == (
        32,
        5,
        5,
    )


def test_expected_codes_match_lookup(table):
    for r in labels():
        if r["group"] != "garment":
            continue
        attrs = GarmentAttributes(
            garment_type=r["expected_garment_type"],
            construction=r["expected_construction"],
            gender=r["expected_gender"],
            short_description="label consistency check",
            confidence="high",
        )
        res = classify(attrs, r["declared_material"] or None, table)
        assert (res.hs_code or "", res.status) == (r["expected_hs_code"], r["expected_status"]), r


def test_materials_match_items_file():
    items = json.loads((SAMPLES / "items.json").read_text(encoding="utf-8"))
    declared = {i["item_id"]: i.get("declared_material") for i in items if "item_id" in i}
    for r in labels():
        if r["group"] == "garment":
            assert declared[r["item_id"]] == (r["declared_material"] or None), r["item_id"]
