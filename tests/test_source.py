"""C1 input contract: one passing and one failing test per rule."""

import pytest

from garment_hs.errors import ErrorCode, PipelineError
from garment_hs.source import load_items, validate_record


def check(src, raw, seen=None, sent=None):
    return validate_record(raw, src.dir, seen if seen is not None else set(), sent)


def expect(code, src, raw, **kw):
    with pytest.raises(PipelineError) as exc:
        check(src, raw, **kw)
    assert exc.value.code == code, exc.value.detail
    assert exc.value.stage == "input"


def test_valid_minimal(src):
    item = check(src, {"item_id": "15970", "image_paths": [src.img("a.jpg")]})
    assert item.record.declared_material is None
    assert len(item.images) == 1 and len(item.input_sha256) == 64


def test_valid_three_images_all_formats(src):
    raw = {
        "item_id": "SKU-1042",
        "image_paths": [src.img("a.jpg"), src.img("b.png", "PNG"), src.img("c.webp", "WEBP")],
        "declared_material": " Cotton ",
    }
    assert check(src, raw).record.declared_material == "cotton"


@pytest.mark.parametrize("value", [None, "unknown", "UNKNOWN", ""])
def test_material_not_declared(src, value):
    raw = {"item_id": "A1", "image_paths": [src.img("a.jpg")], "declared_material": value}
    assert check(src, raw).record.declared_material is None


def test_not_an_object(src):
    expect(ErrorCode.INVALID_TYPE, src, ["A1"])


def test_missing_item_id(src):
    expect(ErrorCode.MISSING_FIELD, src, {"image_paths": [src.img("a.jpg")]})


def test_missing_image_paths(src):
    expect(ErrorCode.MISSING_FIELD, src, {"item_id": "A1"})


def test_unknown_field(src):
    expect(
        ErrorCode.UNKNOWN_FIELD,
        src,
        {"item_id": "A1", "image_paths": [src.img("a.jpg")], "declared_matrial": "cotton"},
    )


def test_item_id_wrong_type(src):
    expect(ErrorCode.INVALID_TYPE, src, {"item_id": 15970, "image_paths": [src.img("a.jpg")]})


def test_image_paths_wrong_type(src):
    expect(ErrorCode.INVALID_TYPE, src, {"item_id": "A1", "image_paths": "images/a.jpg"})


@pytest.mark.parametrize("bad", ["A 1", "", "x" * 65, "a/b"])
def test_item_id_bad_value(src, bad):
    expect(ErrorCode.INVALID_VALUE, src, {"item_id": bad, "image_paths": [src.img("a.jpg")]})


def test_material_not_allowed(src):
    expect(
        ErrorCode.INVALID_VALUE,
        src,
        {"item_id": "A1", "image_paths": [src.img("a.jpg")], "declared_material": "100% cotton"},
    )


def test_zero_images(src):
    expect(ErrorCode.INVALID_IMAGE_COUNT, src, {"item_id": "A1", "image_paths": []})


def test_more_than_three_images(src):
    paths = [src.img(f"{i}.jpg") for i in range(4)]
    expect(ErrorCode.INVALID_IMAGE_COUNT, src, {"item_id": "A1", "image_paths": paths})


def test_repeated_image(src):
    p = src.img("a.jpg")
    expect(ErrorCode.INVALID_IMAGE_COUNT, src, {"item_id": "A1", "image_paths": [p, p]})


def test_wrong_extension(src):
    (src.dir / "spec.pdf").write_bytes(b"%PDF-1.7 ...")
    expect(ErrorCode.INVALID_FILE_TYPE, src, {"item_id": "A1", "image_paths": ["spec.pdf"]})


def test_pdf_bytes_named_jpg(src):
    (src.dir / "fake.jpg").write_bytes(b"%PDF-1.7 " + b"0" * 200)
    expect(ErrorCode.INVALID_FILE_TYPE, src, {"item_id": "A1", "image_paths": ["fake.jpg"]})


def test_png_bytes_named_jpg(src):
    src.img("real_png.jpg", "PNG")
    expect(
        ErrorCode.INVALID_FILE_TYPE, src, {"item_id": "A1", "image_paths": ["images/real_png.jpg"]}
    )


def test_image_not_found(src):
    expect(ErrorCode.IMAGE_NOT_FOUND, src, {"item_id": "A1", "image_paths": ["images/nope.jpg"]})


def test_path_outside_source_folder(src):
    expect(ErrorCode.INVALID_VALUE, src, {"item_id": "A1", "image_paths": ["../../etc/x.jpg"]})


def test_corrupt_image(src):
    p = src.dir / "broken.jpg"
    p.write_bytes(b"\xff\xd8\xff\xe0" + b"garbage" * 50)
    expect(ErrorCode.INVALID_IMAGE, src, {"item_id": "A1", "image_paths": ["broken.jpg"]})


def test_image_too_small(src):
    path = src.img("tiny.jpg", size=(40, 300))
    expect(ErrorCode.INVALID_IMAGE, src, {"item_id": "A1", "image_paths": [path]})


def test_image_too_large(src):
    p = src.dir / "huge.jpg"
    p.write_bytes(b"\xff\xd8\xff" + b"\0" * (5 * 1024 * 1024))
    expect(ErrorCode.INVALID_IMAGE, src, {"item_id": "A1", "image_paths": ["huge.jpg"]})


def test_duplicate_item_in_file(src):
    seen: set[str] = set()
    raw = {"item_id": "A1", "image_paths": [src.img("a.jpg")]}
    check(src, raw, seen=seen)
    expect(ErrorCode.DUPLICATE_ITEM, src, raw, seen=seen)


def test_duplicate_item_from_earlier_run(src):
    expect(
        ErrorCode.DUPLICATE_ITEM,
        src,
        {"item_id": "A1", "image_paths": [src.img("a.jpg")]},
        sent={"A1"},
    )


def test_load_items_mixed(src):
    good = src.img("a.jpg")
    path = src.write(
        [
            {"item_id": "OK1", "image_paths": [good], "declared_material": "wool"},
            {"image_paths": [good]},
            {"item_id": "OK1", "image_paths": [good]},
            "not a record",
        ]
    )
    res = load_items(path)
    assert [v.record.item_id for v in res.valid] == ["OK1"]
    assert [(r.item_id, r.code) for r in res.rejected] == [
        (None, ErrorCode.MISSING_FIELD),
        ("OK1", ErrorCode.DUPLICATE_ITEM),
        (None, ErrorCode.INVALID_TYPE),
    ]


def test_load_items_not_an_array(src):
    p = src.dir / "items.json"
    p.write_text('{"item_id": "A1"}')
    with pytest.raises(PipelineError) as exc:
        load_items(p)
    assert exc.value.code == ErrorCode.INVALID_TYPE
