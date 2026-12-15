"""Deterministic step. Expected codes are read from the table, never typed from memory."""

import csv

import pytest

from garment_hs.errors import ErrorCode, PipelineError
from garment_hs.lookup import FIBRE_GROUP, classify, load_table
from garment_hs.models import GarmentAttributes
from tests.conftest import ROOT


def attrs(**kw):
    base = {
        "garment_type": "trousers",
        "construction": "woven",
        "gender": "women",
        "short_description": "Blue straight-leg trousers with five pockets.",
        "confidence": "high",
    }
    return GarmentAttributes(**{**base, **kw})


def test_table_self_check(table):
    rows = list(csv.DictReader((ROOT / "data" / "hs_lookup.csv").open()))
    assert len(table.rows) == len(rows)  # keys are unique
    for (construction, *_), code in table.rows.items():
        assert code[:2] == {"knitted": "61", "woven": "62"}[construction]
    assert len(table.version) == 12


def test_table_rejects_duplicate_key(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text(
        "construction,garment_type,gender,fibre_group,hs_code\n"
        "knitted,t_shirt,any,cotton,610910\nknitted,t_shirt,any,cotton,610990\n"
    )
    with pytest.raises(ValueError, match="duplicate key"):
        load_table(p)


@pytest.mark.parametrize(
    "line",
    [
        "woven,t_shirt,any,cotton,610910",
        "knitted,t_shirt,any,cotton,6109.10",
        "knitted,t_shirt,any,cotton,640299",
    ],
)
def test_table_rejects_bad_codes(tmp_path, line):
    p = tmp_path / "t.csv"
    p.write_text("construction,garment_type,gender,fibre_group,hs_code\n" + line + "\n")
    with pytest.raises(ValueError, match="bad code"):
        load_table(p)


def test_classified(table):
    r = classify(attrs(), "cotton", table)
    assert r.status == "classified" and r.review_reasons == []
    assert r.hs_code == table.rows[("woven", "trousers", "women", "cotton")]
    assert r.lookup_key == "woven|trousers|women|cotton"


def test_every_table_row_is_reachable(table):
    material_for = {g: m for m, g in reversed(FIBRE_GROUP.items())}
    for (con, gt, gender, fibre), code in table.rows.items():
        g = "men" if gender == "any" else gender
        r = classify(attrs(construction=con, garment_type=gt, gender=g), material_for[fibre], table)
        assert (r.hs_code, r.status) == (code, "classified")


def test_gender_ignored_for_t_shirts(table):
    r = classify(
        attrs(garment_type="t_shirt", construction="knitted", gender="unknown"), "cotton", table
    )
    assert r.status == "classified"
    assert r.hs_code == table.rows[("knitted", "t_shirt", "any", "cotton")]


def test_construction_uncertain(table):
    r = classify(attrs(construction="uncertain"), "cotton", table)
    assert (r.hs_code, r.status, r.review_reasons) == (
        None,
        "needs_review",
        ["construction_uncertain"],
    )


def test_material_unknown(table):
    r = classify(attrs(), None, table)
    assert (r.hs_code, r.status, r.review_reasons) == (None, "needs_review", ["material_unknown"])
    assert r.fibre_group == "none"


def test_low_confidence_keeps_code_but_needs_review(table):
    r = classify(attrs(confidence="low"), "cotton", table)
    assert r.hs_code == table.rows[("woven", "trousers", "women", "cotton")]
    assert (r.status, r.review_reasons) == ("needs_review", ["low_confidence"])


def test_unisex_goes_to_womens_heading_and_review(table):
    r = classify(attrs(gender="unisex"), "polyester", table)
    assert r.hs_code == table.rows[("woven", "trousers", "women", "synthetic")]
    assert r.review_reasons == ["gender_unisex_note9"]


def test_gender_unknown_for_gendered_heading(table):
    r = classify(attrs(gender="unknown"), "cotton", table)
    assert (r.hs_code, r.review_reasons) == (None, ["gender_unknown"])


def test_garment_type_other(table):
    r = classify(attrs(garment_type="other"), "cotton", table)
    assert (r.hs_code, r.review_reasons) == (None, ["garment_type_other"])


@pytest.mark.parametrize(
    "kw",
    [
        {"garment_type": "t_shirt", "construction": "woven"},
        {"garment_type": "sweater", "construction": "woven"},
        {"garment_type": "skirt", "gender": "men"},
    ],
)
def test_no_table_match(table, kw):
    r = classify(attrs(**kw), "cotton", table)
    assert (r.hs_code, r.review_reasons) == (None, ["no_table_match"])


def test_several_reasons_together(table):
    r = classify(attrs(construction="uncertain", confidence="low"), None, table)
    assert r.review_reasons == ["construction_uncertain", "material_unknown", "low_confidence"]


def test_not_a_garment(table):
    with pytest.raises(PipelineError) as exc:
        classify(attrs(garment_type="not_a_garment"), "cotton", table)
    assert exc.value.code == ErrorCode.NOT_A_GARMENT


def test_artificial_fibre_has_own_dress_code(table):
    r = classify(attrs(garment_type="dress", construction="knitted"), "viscose", table)
    assert r.hs_code == table.rows[("knitted", "dress", "women", "artificial")]
    assert r.hs_code != table.rows[("knitted", "dress", "women", "synthetic")]
