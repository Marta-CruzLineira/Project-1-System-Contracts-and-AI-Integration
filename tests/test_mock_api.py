"""Destination system on its own: contract enforcement, duplicates, auth."""

from tests.conftest import API_KEY

AUTH = {"Authorization": f"Bearer {API_KEY}"}


def body(**kw):
    b = {
        "item_id": "15970",
        "hs_code": "610910",
        "hs_version": "HS2022",
        "status": "classified",
        "review_reasons": [],
        "garment_type": "t_shirt",
        "construction": "knitted",
        "gender": "men",
        "declared_material": "cotton",
        "fibre_group": "cotton",
        "short_description": "Navy short-sleeve crew-neck T-shirt.",
        "confidence": "high",
        "trace": {
            "run_id": "r1",
            "lookup_key": "knitted|t_shirt|any|cotton",
            "table_version": "0123456789ab",
            "prompt_version": "fixture",
            "model": "fixture",
            "input_sha256": "a" * 64,
        },
    }
    b.update(kw)
    return b


def test_created_then_duplicate(api):
    r1 = api.post("/classifications", json=body(), headers=AUTH)
    assert r1.status_code == 201
    r2 = api.post("/classifications", json=body(), headers=AUTH)
    assert r2.status_code == 409
    assert r2.json()["classification_id"] == r1.json()["classification_id"]
    assert api.get("/health").json()["classifications"] == 1


def test_get_classification(api):
    api.post("/classifications", json=body(), headers=AUTH)
    assert api.get("/classifications/15970", headers=AUTH).json()["hs_code"] == "610910"
    assert api.get("/classifications/nope", headers=AUTH).status_code == 404


def test_needs_review_with_null_code_is_accepted(api):
    b = body(
        hs_code=None,
        status="needs_review",
        review_reasons=["material_unknown"],
        declared_material=None,
        fibre_group="none",
    )
    assert api.post("/classifications", json=b, headers=AUTH).status_code == 201


def test_unauthorised(api):
    assert api.post("/classifications", json=body()).status_code == 401
    assert (
        api.post(
            "/classifications", json=body(), headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )


def test_rejects_bad_bodies(api):
    bad = [
        body(hs_code=None),  # classified without code
        body(review_reasons=["low_confidence"]),  # classified with reasons
        body(status="needs_review", review_reasons=[]),  # needs_review without reason
        body(hs_code="6109.10"),
        body(hs_code=610910),
        body(hs_code="640299"),
        {**body(), "material_guess": "cotton"},  # extra field
    ]
    for b in bad:
        assert api.post("/classifications", json=b, headers=AUTH).status_code == 422, b
    assert api.post("/classifications", content=b"not json", headers=AUTH).status_code == 422


def test_fault_injection(api):
    api.post("/_faults", json={"fail_next": 1, "status": 503})
    assert api.post("/classifications", json=body(), headers=AUTH).status_code == 503
    assert api.post("/classifications", json=body(), headers=AUTH).status_code == 201


def test_idempotency_key_must_match_item_id(api):
    b = body()
    bad = api.post("/classifications", json=b, headers={**AUTH, "Idempotency-Key": "OTHER"})
    assert bad.status_code == 422
    ok = api.post("/classifications", json=b, headers={**AUTH, "Idempotency-Key": b["item_id"]})
    assert ok.status_code == 201
