"""Deterministic step: attributes (C2) + declared material (C1) -> HS code + status.

HS codes come only from data/hs_lookup.csv. No code is ever written here.
"""

import csv
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ErrorCode, PipelineError
from .models import GarmentAttributes

FIBRE_GROUP = {
    "cotton": "cotton",
    "wool": "wool",
    "cashmere": "cashmere",
    "silk": "silk",
    "polyester": "synthetic",
    "polyamide": "synthetic",
    "acrylic": "synthetic",
    "elastane": "synthetic",
    "viscose": "artificial",
    "modal": "artificial",
    "lyocell": "artificial",
    "linen": "other",
    "other": "other",
}
GENDER_NEUTRAL_TYPES = {"t_shirt", "sweater"}  # headings 6109 and 6110 are not split by gender
CODE_RE = re.compile(r"^(61|62)\d{4}$")
CHAPTER = {"knitted": "61", "woven": "62"}


@dataclass(frozen=True)
class LookupTable:
    rows: dict[tuple[str, str, str, str], str]
    version: str

    @property
    def codes(self) -> set[str]:
        return set(self.rows.values())


@dataclass
class LookupResult:
    hs_code: str | None
    status: str
    review_reasons: list[str] = field(default_factory=list)
    fibre_group: str = "none"
    lookup_key: str = ""


def load_table(path: Path) -> LookupTable:
    """Load and self-check the table. A broken table stops the run before anything is sent."""
    raw = path.read_bytes()
    rows: dict[tuple[str, str, str, str], str] = {}
    for n, row in enumerate(csv.DictReader(raw.decode("utf-8").splitlines()), start=2):
        key = (row["construction"], row["garment_type"], row["gender"], row["fibre_group"])
        code = row["hs_code"]
        if key in rows:
            raise ValueError(f"hs_lookup.csv line {n}: duplicate key {key}")
        if not CODE_RE.match(code) or code[:2] != CHAPTER.get(key[0]):
            raise ValueError(f"hs_lookup.csv line {n}: bad code {code!r} for {key[0]}")
        rows[key] = code
    return LookupTable(rows=rows, version=hashlib.sha256(raw).hexdigest()[:12])


def classify(
    attrs: GarmentAttributes, declared_material: str | None, table: LookupTable
) -> LookupResult:
    if attrs.garment_type == "not_a_garment":
        raise PipelineError(ErrorCode.NOT_A_GARMENT, "LLM says the photos show no garment", "llm")

    reasons: list[str] = []
    blocked = False  # True when a 6-digit code cannot be chosen

    if attrs.construction == "uncertain":
        reasons.append("construction_uncertain")
        blocked = True

    fibre = FIBRE_GROUP[declared_material] if declared_material else "none"
    if fibre == "none":
        reasons.append("material_unknown")
        blocked = True

    if attrs.confidence == "low":
        reasons.append("low_confidence")

    if attrs.garment_type == "other":
        reasons.append("garment_type_other")
        blocked = True

    if attrs.garment_type in GENDER_NEUTRAL_TYPES:
        gender_key = "any"
    elif attrs.gender in ("men", "women"):
        gender_key = attrs.gender
    elif attrs.gender == "unisex":
        # HS Ch. 61 Note 9 / Ch. 62 Note 8: not identifiable as men's -> women's heading.
        gender_key = "women"
        reasons.append("gender_unisex_note9")
    else:
        gender_key = "?"
        reasons.append("gender_unknown")
        blocked = True

    construction_key = attrs.construction if attrs.construction != "uncertain" else "?"
    key = (construction_key, attrs.garment_type, gender_key, fibre if fibre != "none" else "?")
    lookup_key = "|".join(key)

    code: str | None = None
    if not blocked:
        code = table.rows.get(key)
        if code is None:
            reasons.append("no_table_match")
        elif not CODE_RE.match(code) or code not in table.codes:
            raise PipelineError(
                ErrorCode.HS_CODE_INVALID, f"{code!r} from key {lookup_key}", "lookup"
            )

    return LookupResult(
        hs_code=code,
        status="needs_review" if reasons else "classified",
        review_reasons=reasons,
        fibre_group=fibre,
        lookup_key=lookup_key,
    )
