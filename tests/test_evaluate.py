"""scripts/evaluate.py computes the success criteria from evidence lines."""

import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("evaluate", ROOT / "scripts" / "evaluate.py")
evaluate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluate)

FIELDS = [
    "item_id",
    "group",
    "expected_garment_type",
    "expected_construction",
    "expected_gender",
    "declared_material",
    "expected_hs_code",
    "expected_status",
    "expected_error",
]


def test_scores_from_evidence(tmp_path, table):
    code = table.rows[("knitted", "t_shirt", "any", "cotton")]
    rows = [
        ["A", "garment", "t_shirt", "knitted", "men", "cotton", code, "classified", ""],
        ["B", "garment", "dress", "woven", "women", "", "", "needs_review", ""],
        ["X", "broken_input", "", "", "", "", "", "", "INVALID_IMAGE"],
    ]
    labels = tmp_path / "labels.csv"
    with labels.open("w", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow(dict(zip(FIELDS, row, strict=True)))
    attrs = {"garment_type": "t_shirt", "construction": "knitted", "gender": "men"}
    lines = [
        {
            "item_id": "A",
            "outcome": "sent",
            "stage": "destination",
            "attributes": attrs,
            "hs_code": code,
            "status": "classified",
            "llm_calls": 1,
            "llm_latency_ms": 900,
            "destination": {"latency_ms": 100},
            "request_body": {"hs_code": code},
        },
        {
            "item_id": "B",
            "outcome": "sent",
            "stage": "destination",
            "attributes": {**attrs, "garment_type": "dress", "construction": "knitted"},
            "hs_code": None,
            "status": "needs_review",
            "llm_calls": 2,
            "llm_latency_ms": 1500,
            "destination": {"latency_ms": 100},
            "request_body": {"hs_code": None},
        },
        {
            "item_id": "X",
            "outcome": "rejected",
            "stage": "input",
            "error_code": "INVALID_IMAGE",
            "error_detail": "truncated",
        },
    ]
    ev = tmp_path / "run.jsonl"
    ev.write_text("\n".join(json.dumps(x) for x in lines))
    rows = {r[0]: r for r in evaluate.evaluate(ev, labels, ROOT / "data" / "hs_lookup.csv")}
    assert rows["S1"][2] == "50.0 % (1/2)" and rows["S1"][4] is False
    assert rows["S4"][2] == "100.0 % (1/1)"
    assert rows["S7"][2] == "0" and rows["S8"][4] is True
    assert rows["S11"][2] == "2" and rows["S12"][2] == "1600"
    assert rows["S13"][4] is True
