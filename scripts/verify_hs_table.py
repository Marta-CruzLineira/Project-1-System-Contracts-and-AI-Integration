"""Check data/hs_lookup.csv against the official WCO HS 2022 text of chapters 61 and 62.

1. Download the official PDFs (WCO, HS Nomenclature 2022 edition):
   https://www.wcoomd.org/-/media/wco/public/global/pdf/topics/nomenclature/instruments-and-tools/hs-nomenclature-2022/2022/1161_2022e.pdf
   https://www.wcoomd.org/-/media/wco/public/global/pdf/topics/nomenclature/instruments-and-tools/hs-nomenclature-2022/2022/1162_2022e.pdf
2. Convert: pdftotext -layout 1161_2022e.pdf ch61.txt  (same for 62)
3. Run:     python scripts/verify_hs_table.py ch61.txt ch62.txt

For every row it checks that the code exists in HS 2022, that its subheading text matches the
row's fibre group, and that no more specific subheading exists for that fibre.
Exit code 1 if any row fails.
"""

import csv
import re
import sys
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1] / "data" / "hs_lookup.csv"
FIBRE_WORDS = {
    "cotton": ["cotton"],
    "wool": ["wool or fine animal hair", "of wool"],
    "cashmere": ["kashmir", "wool or fine animal hair"],
    "silk": ["silk"],
    "synthetic": ["synthetic fibres", "man-made fibres"],
    "artificial": ["artificial fibres", "man-made fibres"],
    "other": ["other textile materials"],
}
# Headings with a flat list of fibre subheadings (siblings = whole heading).
FLAT = {"6101", "6102", "6105", "6106", "6109", "6110", "6201", "6202", "6205", "6206"}


def parse(paths: list[str]) -> dict[str, str]:
    codes = {}
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*(?:6\d\.\d\d\s+)?(6[12]\d\d)\.(\d\d)\s+(.*)$", line)
            if m:
                codes[m.group(1) + m.group(2)] = m.group(3).strip()
    return codes


def main(paths: list[str]) -> int:
    codes = parse(paths)
    rows = list(csv.DictReader(TABLE.open(encoding="utf-8")))
    problems = 0
    for r in rows:
        code, fibre = r["hs_code"], r["fibre_group"]
        text = codes.get(code)
        if text is None:
            print(f"NOT IN HS 2022: {code} {r}")
            problems += 1
            continue
        low = text.lower()
        ok = any(w in low for w in FIBRE_WORDS[fibre])
        if fibre == "wool" and code == "611012":  # 6110.12 is cashmere only
            ok = False
        if fibre == "cashmere" and code[:4] == "6110" and code != "611012":
            ok = False
        if not ok and "other textile materials" in low:
            if code[:4] in FLAT:
                siblings = [k for k in codes if k[:4] == code[:4] and k != code]
            else:
                siblings = [k for k in codes if k[:5] == code[:5] and k != code]
            words = FIBRE_WORDS[fibre]
            more_specific = [k for k in siblings if any(w in codes[k].lower() for w in words)]
            ok = not more_specific
        if not ok:
            print(
                f"FIBRE MISMATCH: {code} '{text}' for {r['construction']}|{r['garment_type']}|"
                f"{r['gender']}|{fibre}"
            )
            problems += 1
    distinct = len({r["hs_code"] for r in rows})
    print(f"{len(rows)} rows, {distinct} distinct codes, {problems} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
