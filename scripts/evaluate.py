"""Day 4: measure the success criteria (docs/success_criteria.md) from one run's evidence.

python scripts/evaluate.py evidence/<run_id>.jsonl                # uses samples/labels.csv
python scripts/evaluate.py evidence/<run_id>.jsonl --out docs/results.md

Reads only the evidence file, the labels and the lookup table. Never calls the LLM or the API.
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from garment_hs.lookup import load_table  # noqa: E402


def pct(n: int, d: int) -> str:
    return "n/a" if d == 0 else f"{100 * n / d:.1f} % ({n}/{d})"


def p95(values: list[float]) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def evaluate(evidence_path: Path, labels_path: Path, table_path: Path) -> list[tuple]:
    lines = [json.loads(x) for x in evidence_path.read_text(encoding="utf-8").splitlines() if x]
    labels = list(csv.DictReader(labels_path.open(encoding="utf-8")))
    codes = load_table(table_path).codes

    garments = [r for r in labels if r["group"] == "garment"]
    expected_errors = [r for r in labels if r["expected_error"]]

    # First evidence line with attributes per item = the garment result.
    result: dict[str, dict] = {}
    for line in lines:
        if line["item_id"] and line["item_id"] not in result and line["stage"] != "input":
            result[line["item_id"]] = line

    s1 = s2 = s3 = 0
    classified = correct_classified = 0
    wrong = caught = 0
    with_material = auto = 0
    for row in garments:
        line = result.get(row["item_id"], {})
        attrs = line.get("attributes") or {}
        s1 += attrs.get("construction") == row["expected_construction"]
        s2 += attrs.get("garment_type") == row["expected_garment_type"]
        s3 += attrs.get("gender") == row["expected_gender"]
        got = line.get("hs_code")
        expected = row["expected_hs_code"] or None
        if line.get("status") == "classified":
            classified += 1
            correct_classified += got == expected
        if got != expected:  # wrong code, or a code where none was expected, or none at all
            wrong += 1
            caught += line.get("status") == "needs_review"
        if row["declared_material"]:
            with_material += 1
            auto += line.get("status") == "classified"

    s8_ok = 0
    for row in expected_errors:
        iid = row["item_id"] or None
        s8_ok += any(
            ln["item_id"] == iid and ln.get("error_code") == row["expected_error"] for ln in lines
        )

    sent_bodies = [ln["request_body"] for ln in lines if ln.get("request_body")]
    s7 = sum(1 for b in sent_bodies if b["hs_code"] is not None and b["hs_code"] not in codes)
    max_calls = max((ln.get("llm_calls") or 0 for ln in lines), default=0)
    latencies = [
        (ln.get("llm_latency_ms") or 0) + ((ln.get("destination") or {}).get("latency_ms") or 0)
        for ln in lines
        if ln.get("llm_latency_ms") is not None
    ]
    labelled_ids = {r["item_id"] or None for r in labels}
    seen_ids = {ln["item_id"] for ln in lines}
    missing = len(labelled_ids - seen_ids)
    no_code = sum(
        1
        for ln in lines
        if ln["outcome"] == "rejected" and not (ln.get("error_code") and ln.get("error_detail"))
    )
    lat = p95(latencies)
    n = len(garments)
    return [
        ("S1", "Construction correct", pct(s1, n), "≥ 90 %", s1 >= 0.9 * n),
        ("S2", "Garment type correct", pct(s2, n), "≥ 85 %", s2 >= 0.85 * n),
        ("S3", "Gender correct", pct(s3, n), "≥ 80 %", s3 >= 0.8 * n),
        (
            "S4",
            "Code correct when classified",
            pct(correct_classified, classified),
            "≥ 90 %",
            classified > 0 and correct_classified >= 0.9 * classified,
        ),
        (
            "S5",
            "Wrong results caught by review",
            pct(caught, wrong),
            "≥ 80 %",
            wrong == 0 or caught >= 0.8 * wrong,
        ),
        (
            "S6",
            "Automation rate (garments with material)",
            pct(auto, with_material),
            "reported",
            True,
        ),
        ("S7", "Invalid codes sent", str(s7), "0", s7 == 0),
        (
            "S8",
            "Broken inputs / non-garments rejected correctly",
            pct(s8_ok, len(expected_errors)),
            "100 %",
            s8_ok == len(expected_errors),
        ),
        ("S11", "Max LLM calls per item", str(max_calls), "≤ 2", max_calls <= 2),
        (
            "S12",
            "p95 latency per item (ms)",
            "n/a" if lat is None else f"{lat:.0f}",
            "< 15000",
            lat is not None and lat < 15000,
        ),
        (
            "S13",
            "Items without evidence / failures without code",
            f"{missing} / {no_code}",
            "0 / 0",
            missing == 0 and no_code == 0,
        ),
    ]


def to_markdown(rows: list[tuple], evidence_path: Path) -> str:
    out = [
        f"Evidence: `{evidence_path.as_posix()}`",
        "",
        "| # | Criterion | Result | Target | Pass |",
        "|---|---|---|---|---|",
    ]
    for cid, name, value, target, ok in rows:
        out.append(f"| {cid} | {name} | {value} | {target} | {'yes' if ok else 'NO'} |")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("evidence", type=Path)
    ap.add_argument("--labels", type=Path, default=ROOT / "samples" / "labels.csv")
    ap.add_argument("--table", type=Path, default=ROOT / "data" / "hs_lookup.csv")
    ap.add_argument("--out", type=Path, help="also write the table to this markdown file")
    args = ap.parse_args()
    md = to_markdown(evaluate(args.evidence, args.labels, args.table), args.evidence)
    print(md)
    if args.out:
        args.out.write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
