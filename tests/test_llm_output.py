"""C2 LLM output contract, tested with canned strings (no LLM)."""

import json

import pytest

from garment_hs.errors import ErrorCode, PipelineError
from garment_hs.pipeline import parse_attributes

GOOD = {
    "garment_type": "t_shirt",
    "construction": "knitted",
    "gender": "men",
    "short_description": "Navy short-sleeve crew-neck T-shirt, plain jersey.",
    "confidence": "high",
}


def expect(code, raw):
    with pytest.raises(PipelineError) as exc:
        parse_attributes(raw)
    assert exc.value.code == code, exc.value.detail


def test_valid():
    assert parse_attributes(json.dumps(GOOD)).construction == "knitted"


@pytest.mark.parametrize(
    "raw",
    [
        "Sure! Here is the JSON: " + json.dumps(GOOD),
        "```json\n" + json.dumps(GOOD) + "\n```",
        "",
        "{'garment_type': 't_shirt'}",
        json.dumps(GOOD)[:-1],
    ],
)
def test_invalid_json(raw):
    expect(ErrorCode.LLM_INVALID_JSON, raw)


def test_json_but_not_object():
    expect(ErrorCode.LLM_INVALID_JSON, json.dumps([GOOD]))


@pytest.mark.parametrize("field", list(GOOD))
def test_missing_each_field(field):
    data = {k: v for k, v in GOOD.items() if k != field}
    expect(ErrorCode.LLM_MISSING_FIELD, json.dumps(data))


@pytest.mark.parametrize("extra", [{"hs_code": "610910"}, {"material": "cotton"}, {"item_id": "X"}])
def test_llm_may_not_add_codes_materials_or_ids(extra):
    expect(ErrorCode.LLM_INVALID_VALUE, json.dumps({**GOOD, **extra}))


@pytest.mark.parametrize(
    "patch",
    [
        {"construction": "jersey"},
        {"gender": "male"},
        {"confidence": 0.9},
        {"garment_type": "hoodie"},
        {"short_description": "tee"},
        {"short_description": "x" * 201},
    ],
)
def test_invalid_values(patch):
    expect(ErrorCode.LLM_INVALID_VALUE, json.dumps({**GOOD, **patch}))
