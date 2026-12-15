"""The JSON Schemas (shared contracts) and the Pydantic models must agree."""

import json

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from garment_hs.models import ClassificationRequest, GarmentAttributes, InputRecord
from tests.conftest import ROOT
from tests.test_llm_output import GOOD
from tests.test_mock_api import body


def schema(name):
    return Draft202012Validator(json.loads((ROOT / "contracts" / name).read_text()))


def agree(model, validator, data):
    try:
        model.model_validate(data)
        pyd = True
    except ValidationError:
        pyd = False
    assert pyd == validator.is_valid(data), data
    return pyd


@pytest.mark.parametrize(
    "data,ok",
    [
        (
            {
                "item_id": "15970",
                "image_paths": ["images/15970.jpg"],
                "declared_material": "cotton",
            },
            True,
        ),
        ({"item_id": "A1", "image_paths": ["a.jpg", "b.png"]}, True),
        ({"item_id": "A1", "image_paths": ["a.jpg"], "declared_material": None}, True),
        ({"image_paths": ["a.jpg"]}, False),
        ({"item_id": 1, "image_paths": ["a.jpg"]}, False),
        ({"item_id": "A1", "image_paths": []}, False),
        ({"item_id": "A1", "image_paths": ["a", "b", "c", "d"]}, False),
        ({"item_id": "A1", "image_paths": ["a.jpg"], "extra": 1}, False),
        ({"item_id": "A1", "image_paths": ["a.jpg"], "declared_material": "100% cotton"}, False),
    ],
)
def test_input_record(data, ok):
    v = schema("input_record.schema.json")
    assert v.is_valid(data) == ok
    if "image_paths" in data and all(p.endswith((".jpg", ".png")) for p in data["image_paths"]):
        assert agree(InputRecord, v, data) == ok


@pytest.mark.parametrize(
    "patch,ok",
    [
        ({}, True),
        ({"hs_code": "610910"}, False),
        ({"construction": "uncertain"}, True),
        ({"gender": "unisex"}, True),
        ({"confidence": "0.9"}, False),
        ({"garment_type": "hoodie"}, False),
    ],
)
def test_llm_output(patch, ok):
    assert agree(GarmentAttributes, schema("llm_output.schema.json"), {**GOOD, **patch}) == ok


@pytest.mark.parametrize(
    "patch,ok",
    [
        ({}, True),
        ({"hs_code": None, "status": "needs_review", "review_reasons": ["material_unknown"]}, True),
        ({"hs_code": None}, False),
        ({"review_reasons": ["low_confidence"]}, False),
        ({"status": "needs_review", "review_reasons": []}, False),
        ({"hs_code": "6109.10"}, False),
        ({"hs_code": "640299"}, False),
        ({"garment_type": "not_a_garment"}, False),
        ({"extra": 1}, False),
    ],
)
def test_classification_request(patch, ok):
    assert agree(ClassificationRequest, schema("classification.schema.json"), body(**patch)) == ok
