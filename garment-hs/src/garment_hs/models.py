"""Pydantic models for the three contracts. Mirrors contracts/*.schema.json."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ItemId = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")

Material = Literal[
    "cotton",
    "wool",
    "cashmere",
    "silk",
    "linen",
    "polyester",
    "polyamide",
    "acrylic",
    "elastane",
    "viscose",
    "modal",
    "lyocell",
    "other",
]
GarmentType = Literal[
    "t_shirt",
    "shirt_blouse",
    "sweater",
    "coat",
    "jacket",
    "trousers",
    "shorts",
    "skirt",
    "dress",
    "other",
    "not_a_garment",
]
Construction = Literal["knitted", "woven", "uncertain"]
Gender = Literal["men", "women", "unisex", "unknown"]
Confidence = Literal["high", "medium", "low"]
FibreGroup = Literal[
    "cotton", "wool", "cashmere", "silk", "synthetic", "artificial", "other", "none"
]
ReviewReason = Literal[
    "construction_uncertain",
    "material_unknown",
    "low_confidence",
    "gender_unknown",
    "gender_unisex_note9",
    "garment_type_other",
    "no_table_match",
]


class InputRecord(BaseModel):
    """C1. Shape and types only; file checks happen in source.py."""

    model_config = ConfigDict(extra="forbid", strict=True)

    item_id: str = ItemId
    image_paths: list[str] = Field(min_length=1, max_length=3)
    declared_material: Material | None = None


class GarmentAttributes(BaseModel):
    """C2. The only thing the LLM may return."""

    model_config = ConfigDict(extra="forbid", strict=True)

    garment_type: GarmentType
    construction: Construction
    gender: Gender
    short_description: str = Field(min_length=10, max_length=200)
    confidence: Confidence


class Trace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1, max_length=64)
    lookup_key: str = Field(max_length=80)
    table_version: str = Field(pattern=r"^[0-9a-f]{12}$")
    prompt_version: str = Field(max_length=32)
    model: str = Field(max_length=64)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ClassificationRequest(BaseModel):
    """C3. Body of POST /classifications."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = ItemId
    hs_code: str | None = Field(pattern=r"^(61|62)\d{4}$")
    hs_version: Literal["HS2022"] = "HS2022"
    status: Literal["classified", "needs_review"]
    review_reasons: list[ReviewReason]
    garment_type: Literal[
        "t_shirt",
        "shirt_blouse",
        "sweater",
        "coat",
        "jacket",
        "trousers",
        "shorts",
        "skirt",
        "dress",
        "other",
    ]
    construction: Construction
    gender: Gender
    declared_material: Material | None
    fibre_group: FibreGroup
    short_description: str = Field(min_length=10, max_length=200)
    confidence: Confidence
    trace: Trace

    @model_validator(mode="after")
    def status_rules(self) -> "ClassificationRequest":
        if len(set(self.review_reasons)) != len(self.review_reasons):
            raise ValueError("review_reasons must be unique")
        if self.status == "classified":
            if self.hs_code is None:
                raise ValueError("classified requires an hs_code")
            if self.review_reasons:
                raise ValueError("classified must have no review_reasons")
        elif not self.review_reasons:
            raise ValueError("needs_review requires at least one review_reason")
        return self
