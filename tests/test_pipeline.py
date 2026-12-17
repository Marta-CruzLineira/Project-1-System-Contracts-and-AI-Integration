"""Source -> (canned attributes, no LLM) -> lookup -> mock API -> evidence."""

import json

from garment_hs.pipeline import fixture_provider, run
from tests.conftest import API_KEY

TEE = {
    "garment_type": "t_shirt",
    "construction": "knitted",
    "gender": "men",
    "short_description": "Navy short-sleeve crew-neck T-shirt.",
    "confidence": "high",
}
JEANS = {
    "garment_type": "trousers",
    "construction": "woven",
    "gender": "women",
    "short_description": "Blue straight-leg denim jeans, five pockets.",
    "confidence": "medium",
}


def setup(src, tmp_path, records, canned):
    items = src.write(records)
    fx = tmp_path / "attributes.json"
    fx.write_text(json.dumps(canned))
    return items, fixture_provider(fx)


def lines(ev):
    return [json.loads(x) for x in ev.path.read_text().splitlines()]


def test_end_to_end_mixed(src, tmp_path, client, table, evidence, ledger, api):
    img = src.img("a.jpg")
    records = [
        {"item_id": "T1", "image_paths": [img], "declared_material": "cotton"},
        {"item_id": "J1", "image_paths": [img]},  # no material
        {"item_id": "BAD-JSON", "image_paths": [img]},
        {"item_id": "MISSING", "image_paths": [img]},
        {"item_id": "SHOE", "image_paths": [img]},
        {
            "item_id": "FOUR",
            "image_paths": [img, src.img("b.jpg"), src.img("c.jpg"), src.img("d.jpg")],
        },
        {"image_paths": [img]},
    ]
    canned = {
        "T1": TEE,
        "J1": JEANS,
        "BAD-JSON": "Here you go: {",
        "MISSING": {k: v for k, v in TEE.items() if k != "gender"},
        "SHOE": {**TEE, "garment_type": "not_a_garment"},
    }
    items, provider = setup(src, tmp_path, records, canned)
    ev = evidence()
    summary = run(
        items, provider, client, table, ev, ledger, prompt_version="fixture", model="fixture"
    )

    by_id = {(x["item_id"], x["error_code"]): x for x in lines(ev)}
    assert summary["items"] == len(records)  # S10: one line per item
    assert summary["outcomes"] == {"sent": 2, "rejected": 5}
    assert summary["error_codes"] == {
        "INVALID_IMAGE_COUNT": 1,
        "MISSING_FIELD": 1,
        "LLM_INVALID_JSON": 1,
        "LLM_MISSING_FIELD": 1,
        "NOT_A_GARMENT": 1,
    }
    t1 = by_id[("T1", None)]
    assert t1["request_body"]["hs_code"] == table.rows[("knitted", "t_shirt", "any", "cotton")]
    assert t1["status"] == "classified" and t1["destination"]["http_status"] == 201
    j1 = by_id[("J1", None)]
    assert (j1["hs_code"], j1["status"], j1["review_reasons"]) == (
        None,
        "needs_review",
        ["material_unknown"],
    )
    stored = api.get("/classifications/J1", headers={"Authorization": f"Bearer {API_KEY}"}).json()
    assert stored["status"] == "needs_review"
    assert API_KEY not in ev.path.read_text()


def test_same_item_three_times_creates_one(src, tmp_path, client, table, evidence, ledger, api):
    """S7. Run 1 sends; runs 2 and 3 are stopped by the ledger before the LLM."""
    items, base = setup(
        src,
        tmp_path,
        [{"item_id": "T1", "image_paths": [src.img("a.jpg")], "declared_material": "cotton"}],
        {"T1": TEE},
    )
    calls = []

    def provider(item):
        calls.append(item.record.item_id)
        return base(item)

    outcomes = []
    for n in range(3):
        ev = evidence(f"run-{n}")
        run(items, provider, client, table, ev, ledger, prompt_version="f", model="f")
        outcomes.append([(x["outcome"], x["error_code"]) for x in lines(ev)])
    assert api.get("/health").json()["classifications"] == 1
    assert calls == ["T1"]
    assert outcomes == [
        [("sent", None)],
        [("rejected", "DUPLICATE_ITEM")],
        [("rejected", "DUPLICATE_ITEM")],
    ]


def test_destination_409_when_ledger_is_lost(src, tmp_path, client, table, evidence, ledger, api):
    """If our ledger is wiped, the destination's 409 still prevents a second record."""
    items, provider = setup(
        src,
        tmp_path,
        [{"item_id": "T1", "image_paths": [src.img("a.jpg")], "declared_material": "cotton"}],
        {"T1": TEE},
    )
    run(items, provider, client, table, evidence("a"), ledger, prompt_version="f", model="f")
    ledger._db.execute("DELETE FROM sent")
    ev = evidence("b")
    run(items, provider, client, table, ev, ledger, prompt_version="f", model="f")
    assert [(x["outcome"], x["error_code"]) for x in lines(ev)] == [("duplicate", "DUPLICATE_ITEM")]
    assert api.get("/health").json()["classifications"] == 1


def test_destination_down_is_recorded(src, tmp_path, client, table, evidence, ledger, api):
    items, provider = setup(
        src,
        tmp_path,
        [{"item_id": "T1", "image_paths": [src.img("a.jpg")], "declared_material": "cotton"}],
        {"T1": TEE},
    )
    api.post("/_faults", json={"fail_next": 10, "status": 503})
    ev = evidence()
    run(items, provider, client, table, ev, ledger, prompt_version="f", model="f")
    (line,) = lines(ev)
    assert (line["outcome"], line["error_code"]) == ("rejected", "DESTINATION_UNAVAILABLE")
    assert line["destination"]["attempts"] == 4
    assert ledger.ids() == set()  # not sent, so it can be retried in a later run


def test_repair_call_recovers_and_is_counted(src, tmp_path, client, table, evidence, ledger):
    """Malformed LLM output -> one repair call -> valid -> sent. Evidence shows 2 calls."""
    items, provider = setup(
        src,
        tmp_path,
        [{"item_id": "T1", "image_paths": [src.img("a.jpg")], "declared_material": "cotton"}],
        {"T1": "```json\n{oops", "T1#repair": TEE},
    )
    ev = evidence()
    run(items, provider, client, table, ev, ledger, prompt_version="f", model="f")
    (line,) = lines(ev)
    assert (line["outcome"], line["llm_calls"]) == ("sent", 2)


def test_failed_repair_is_rejected_with_calls(src, tmp_path, client, table, evidence, ledger):
    items, provider = setup(
        src,
        tmp_path,
        [{"item_id": "T1", "image_paths": [src.img("a.jpg")]}],
        {"T1": "not json", "T1#repair": {**TEE, "material": "cotton"}},
    )
    ev = evidence()
    run(items, provider, client, table, ev, ledger, prompt_version="f", model="f")
    (line,) = lines(ev)
    assert (line["error_code"], line["llm_calls"]) == ("LLM_INVALID_VALUE", 2)
    assert line["error_detail"].startswith("after repair:")
    assert ledger.ids() == set()


def test_rejected_at_input_never_calls_llm(src, tmp_path, client, table, evidence, ledger):
    calls = []
    items = src.write([{"item_id": "X", "image_paths": [src.img("a.jpg")], "colour": "red"}])
    ev = evidence()
    run(items, calls.append, client, table, ev, ledger, prompt_version="f", model="f")
    (line,) = lines(ev)
    assert (line["error_code"], line["llm_calls"], calls) == ("UNKNOWN_FIELD", 0, [])


def test_bad_llm_key_stops_the_run(src, tmp_path, client, table, evidence, ledger):
    """401 on the first item: no more LLM calls, but every item still gets an evidence line."""
    from garment_hs.llm import LLMConfigError

    img = src.img("a.jpg")
    items = src.write([{"item_id": f"T{n}", "image_paths": [img]} for n in range(3)])
    calls = []

    def provider(item):
        calls.append(item.record.item_id)
        raise LLMConfigError("AuthenticationError 401: invalid API key")

    ev = evidence()
    summary = run(items, provider, client, table, ev, ledger, prompt_version="f", model="f")
    assert calls == ["T0"]
    assert summary["error_codes"] == {"LLM_UNAVAILABLE": 3}
    assert "401" in summary["aborted"]
    assert [x["error_detail"].startswith("skipped") for x in lines(ev)] == [False, True, True]
